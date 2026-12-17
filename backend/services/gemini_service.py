"""The ONLY place PaisaPal talks to Google Gemini (official google-genai SDK).

Responsibilities (master prompt, section 3):
  1. Initialise the official Google Gen AI SDK.
  2. Read the API key from the environment (config/settings.py; never from the browser).
  3. Load the configured model (GEMINI_MODEL; the id is not hard-coded anywhere else).
  4. Send prompts.                         -> generate_text()
  5. Structured responses.                 -> generate_structured()  (JSON schema + Pydantic validation)
  6. Function / tool calling.              -> propose_tool_calls()   (Gemini only PROPOSES; we execute)
  7. Handle API errors.                    -> GeminiError with a kind and a user-friendly message
  8. Handle rate limits and timeouts.      -> bounded retries with backoff, honouring Retry-After
  9. Validate returned data before use.    -> every structured reply / tool argument goes through Pydantic

Privacy: prompts and replies are never logged (they contain financial data). Logs hold
only the operation, model, outcome, attempts, latency and token counts. The key is never
logged or returned.
"""

import json
import logging
import random
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Callable

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

from config.settings import get_settings

logger = logging.getLogger(__name__)

MAX_RETRY_WAIT_SECONDS = 10.0   # never keep the user waiting longer than this between attempts
BASE_BACKOFF_SECONDS = 1.0


class GeminiErrorKind(StrEnum):
    NOT_CONFIGURED = "not_configured"
    INVALID_KEY = "invalid_key"
    PERMISSION_DENIED = "permission_denied"
    MODEL_NOT_FOUND = "model_not_found"
    RATE_LIMITED = "rate_limited"          # per-minute limit: worth retrying shortly
    QUOTA_EXHAUSTED = "quota_exhausted"    # daily limit: retrying now will not help
    UNAVAILABLE = "unavailable"            # 500 / 503 / 504 from Google
    TIMEOUT = "timeout"
    NETWORK = "network"
    BAD_REQUEST = "bad_request"
    SAFETY_BLOCKED = "safety_blocked"
    INVALID_RESPONSE = "invalid_response"  # reply did not match the schema we asked for


_USER_MESSAGES = {
    GeminiErrorKind.NOT_CONFIGURED: "The AI assistant is not set up yet: add GEMINI_API_KEY and GEMINI_MODEL to backend/.env and restart the backend.",
    GeminiErrorKind.INVALID_KEY: "The Gemini API key was rejected. Check GEMINI_API_KEY in backend/.env.",
    GeminiErrorKind.PERMISSION_DENIED: "This Gemini API key is not allowed to use the configured model.",
    GeminiErrorKind.MODEL_NOT_FOUND: "The configured Gemini model was not found. Check GEMINI_MODEL in backend/.env.",
    GeminiErrorKind.RATE_LIMITED: "The AI service is receiving too many requests right now. Please wait a minute and try again.",
    GeminiErrorKind.QUOTA_EXHAUSTED: "Today's free Gemini quota has been used up. AI features will work again after the daily reset; everything else still works.",
    GeminiErrorKind.UNAVAILABLE: "The AI service (Google Gemini) is temporarily unavailable. Please try again shortly.",
    GeminiErrorKind.TIMEOUT: "The AI service took too long to answer. Please try again.",
    GeminiErrorKind.NETWORK: "Cannot reach the AI service. Check the internet connection of the computer running the backend.",
    GeminiErrorKind.BAD_REQUEST: "The AI service could not process this request.",
    GeminiErrorKind.SAFETY_BLOCKED: "The AI service declined to answer this request.",
    GeminiErrorKind.INVALID_RESPONSE: "The AI service returned an answer PaisaPal could not verify, so it was not used.",
}

# HTTP status our API returns for each kind (the browser never sees Google's raw error)
_HTTP_STATUS = {
    GeminiErrorKind.NOT_CONFIGURED: 503,
    GeminiErrorKind.RATE_LIMITED: 429,
    GeminiErrorKind.QUOTA_EXHAUSTED: 429,
    GeminiErrorKind.TIMEOUT: 504,
    GeminiErrorKind.INVALID_RESPONSE: 502,
    GeminiErrorKind.SAFETY_BLOCKED: 422,
}

# After these errors the fallback model (if configured) is worth a try. An invalid key or a bad
# request would fail the same way on any model, so those are not switched.
_SWITCHABLE = {GeminiErrorKind.RATE_LIMITED, GeminiErrorKind.QUOTA_EXHAUSTED, GeminiErrorKind.UNAVAILABLE,
               GeminiErrorKind.TIMEOUT, GeminiErrorKind.MODEL_NOT_FOUND, GeminiErrorKind.PERMISSION_DENIED,
               GeminiErrorKind.INVALID_RESPONSE}
# ...and these switch immediately instead of retrying the same model first (a timeout already cost 30 s).
_SWITCH_NOW = {GeminiErrorKind.TIMEOUT, GeminiErrorKind.QUOTA_EXHAUSTED, GeminiErrorKind.MODEL_NOT_FOUND,
               GeminiErrorKind.PERMISSION_DENIED}

_RETRYABLE = {GeminiErrorKind.RATE_LIMITED, GeminiErrorKind.UNAVAILABLE, GeminiErrorKind.TIMEOUT,
              GeminiErrorKind.NETWORK, GeminiErrorKind.INVALID_RESPONSE}


class GeminiError(Exception):
    def __init__(self, kind: GeminiErrorKind, detail: str = "", *, retry_after: float | None = None, code: int | None = None):
        self.kind = kind
        self.detail = detail          # for developers/tests; never shown to the browser
        self.retry_after = retry_after
        self.code = code
        super().__init__(f"{kind}: {detail}" if detail else str(kind))

    @property
    def user_message(self) -> str:
        return _USER_MESSAGES[self.kind]

    @property
    def http_status(self) -> int:
        return _HTTP_STATUS.get(self.kind, 503)


# --------------------------------------------------------------------------- results

@dataclass
class ProposedCall:
    """A function call Gemini SUGGESTS. It is not executed here and is not trusted."""
    name: str
    args: dict


@dataclass
class GeminiResult:
    model: str
    latency_ms: int
    attempts: int
    text: str | None = None
    parsed: Any = None
    function_calls: list[ProposedCall] = field(default_factory=list)
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass
class _Outcome:
    response: Any
    checked: Any
    attempts: int
    latency_ms: int
    model: str


@dataclass(frozen=True)
class ToolSpec:
    """A tool Gemini may propose. Its arguments are described by (and validated with) a Pydantic model."""
    name: str
    description: str
    input_model: type[BaseModel]

    def declaration(self) -> types.FunctionDeclaration:
        return types.FunctionDeclaration(
            name=self.name, description=self.description,
            parameters_json_schema=_inline_schema(self.input_model.model_json_schema()),
        )


def _inline_schema(schema: dict) -> dict:
    """Inline $defs/$ref so the schema is self-contained (simpler for the model to follow)."""
    defs = schema.pop("$defs", {})

    def resolve(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(dict(defs[node["$ref"].split("/")[-1]]))
            return {k: resolve(v) for k, v in node.items() if k != "title"}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)


# --------------------------------------------------------------------------- error mapping

def _retry_delay_from(details: Any) -> float | None:
    """Google puts a RetryInfo {"retryDelay": "17s"} entry in 429 error details."""
    try:
        for d in (details or {}).get("error", {}).get("details", []):
            delay = d.get("retryDelay")
            if delay:
                return float(str(delay).rstrip("s"))
    except (AttributeError, TypeError, ValueError):
        return None
    return None


def _is_daily_quota(details: Any, message: str) -> bool:
    text = (json.dumps(details) if details else "") + " " + (message or "")
    return bool(re.search(r"per\s*day|PerDay|daily", text, re.I))


def classify_exception(exc: Exception) -> GeminiError:
    if isinstance(exc, GeminiError):
        return exc
    if isinstance(exc, genai_errors.APIError):
        code, message = exc.code or 0, (exc.message or "")
        details = getattr(exc, "details", None)
        if code in (401,) or (code == 400 and re.search(r"api[_ ]key", message, re.I)):
            return GeminiError(GeminiErrorKind.INVALID_KEY, f"HTTP {code}", code=code)
        if code == 403:
            return GeminiError(GeminiErrorKind.PERMISSION_DENIED, f"HTTP {code}", code=code)
        if code == 404:
            return GeminiError(GeminiErrorKind.MODEL_NOT_FOUND, f"HTTP {code}", code=code)
        if code == 429:
            if _is_daily_quota(details, message):
                return GeminiError(GeminiErrorKind.QUOTA_EXHAUSTED, "daily quota", code=code)
            return GeminiError(GeminiErrorKind.RATE_LIMITED, "per-minute limit", code=code,
                               retry_after=_retry_delay_from(details))
        if code == 408:
            return GeminiError(GeminiErrorKind.TIMEOUT, "HTTP 408", code=code)
        if code >= 500:
            return GeminiError(GeminiErrorKind.UNAVAILABLE, f"HTTP {code}", code=code)
        return GeminiError(GeminiErrorKind.BAD_REQUEST, f"HTTP {code}", code=code)
    # The SDK may raise httpx or httpx2 exceptions, so look at the class names in the hierarchy.
    names = {cls.__name__ for cls in type(exc).__mro__}
    if isinstance(exc, (httpx.TimeoutException, TimeoutError)) or "TimeoutException" in names:
        return GeminiError(GeminiErrorKind.TIMEOUT, type(exc).__name__)
    if isinstance(exc, (httpx.TransportError, ConnectionError, OSError)) or "TransportError" in names:
        return GeminiError(GeminiErrorKind.NETWORK, type(exc).__name__)
    return GeminiError(GeminiErrorKind.BAD_REQUEST, type(exc).__name__)


# --------------------------------------------------------------------------- service

class GeminiService:
    def __init__(self, api_key: str, model: str, *, fallback_model: str = "", timeout_seconds: int = 30,
                 max_attempts: int = 3, client: Any = None, sleep: Callable[[float], None] = time.sleep):
        self.model = model
        self.fallback_model = fallback_model if fallback_model and fallback_model != model else ""
        self.max_attempts = max(1, max_attempts)
        self._sleep = sleep
        self._configured = bool(api_key and model)
        self._client = client
        if client is None and self._configured:
            self._client = genai.Client(
                api_key=api_key, http_options=types.HttpOptions(timeout=timeout_seconds * 1000)
            )
        self._lock = threading.Lock()
        self.stats = {"calls": 0, "failures": 0, "last_ok_at": None, "last_error": None, "last_error_at": None}

    @property
    def configured(self) -> bool:
        return self._configured

    def status(self) -> dict:
        with self._lock:
            return {"configured": self.configured, "model": self.model or None,
                    "fallback_model": self.fallback_model or None, **self.stats}

    # ---------------------------------------------------------------- core call with retries
    def _call(self, operation: str, contents: Any, config: types.GenerateContentConfig,
              check: Callable[[Any], Any] | None = None) -> "_Outcome":
        """generate_content with bounded retries, then (optionally) one fallback model."""
        if not self.configured:
            raise GeminiError(GeminiErrorKind.NOT_CONFIGURED)
        started = time.perf_counter()
        models = [self.model] + ([self.fallback_model] if self.fallback_model else [])
        last: GeminiError | None = None
        total = 0
        for index, model in enumerate(models):
            has_next = index + 1 < len(models)
            for attempt in range(1, self.max_attempts + 1):
                total += 1
                try:
                    response = self._client.models.generate_content(model=model, contents=contents, config=config)
                    _raise_if_blocked(response)
                    checked = check(response) if check else None
                    latency = int((time.perf_counter() - started) * 1000)
                    self._record_ok(operation, model, total, latency, response)
                    return _Outcome(response, checked, total, latency, model)
                except Exception as exc:  # noqa: BLE001 - every failure is classified below
                    last = classify_exception(exc)
                    switch_now = has_next and last.kind in _SWITCH_NOW
                    wait = None if switch_now else self._wait_before_retry(last, attempt)
                    logger.warning("gemini op=%s model=%s attempt=%d error=%s%s", operation, model, attempt, last.kind,
                                   f" retry_in={wait:.1f}s" if wait is not None else "")
                    if wait is None:
                        break
                    self._sleep(wait)
            if not (has_next and last.kind in _SWITCHABLE):
                break
            logger.warning("gemini op=%s switching to fallback model=%s", operation, models[index + 1])
        self._record_error(last)
        raise last

    def _wait_before_retry(self, err: GeminiError, attempt: int) -> float | None:
        if err.kind not in _RETRYABLE or attempt >= self.max_attempts:
            return None
        if err.retry_after is not None:
            if err.retry_after > MAX_RETRY_WAIT_SECONDS:
                return None  # Google asks us to wait longer than a user should: fail fast with a clear message
            return err.retry_after
        return min(BASE_BACKOFF_SECONDS * 2 ** (attempt - 1) + random.uniform(0, 0.5), MAX_RETRY_WAIT_SECONDS)

    def _record_ok(self, operation: str, model: str, attempts: int, latency: int, response) -> None:
        usage = getattr(response, "usage_metadata", None)
        with self._lock:
            self.stats["calls"] += 1
            self.stats["last_ok_at"] = datetime.now(timezone.utc).isoformat()
        logger.info("gemini op=%s model=%s ok attempts=%d latency_ms=%d tokens_in=%s tokens_out=%s", operation,
                    model, attempts, latency, getattr(usage, "prompt_token_count", None),
                    getattr(usage, "candidates_token_count", None))

    def _record_error(self, err: GeminiError) -> None:
        with self._lock:
            self.stats["calls"] += 1
            self.stats["failures"] += 1
            self.stats["last_error"] = str(err.kind)
            self.stats["last_error_at"] = datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _config(system: str | None, temperature: float, max_output_tokens: int, **extra) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(system_instruction=system, temperature=temperature,
                                           max_output_tokens=max_output_tokens, **extra)

    def _result(self, out: "_Outcome", **fields) -> GeminiResult:
        usage = getattr(out.response, "usage_metadata", None)
        return GeminiResult(model=out.model, latency_ms=out.latency_ms, attempts=out.attempts,
                            input_tokens=getattr(usage, "prompt_token_count", None),
                            output_tokens=getattr(usage, "candidates_token_count", None), **fields)

    # ---------------------------------------------------------------- 4. plain text
    def generate_text(self, prompt: Any, *, system: str | None = None, temperature: float = 0.3,
                      max_output_tokens: int = 1024) -> GeminiResult:
        def check(response):
            if not (response.text or "").strip():
                raise GeminiError(GeminiErrorKind.INVALID_RESPONSE, "empty text")
            return response.text.strip()

        out = self._call("text", prompt, self._config(system, temperature, max_output_tokens), check)
        return self._result(out, text=out.checked)

    # ---------------------------------------------------------------- 5. structured output
    def generate_structured(self, prompt: Any, schema: type[BaseModel], *, system: str | None = None,
                            temperature: float = 0.0, max_output_tokens: int = 1024) -> GeminiResult:
        """Ask for JSON matching `schema`, then VALIDATE it with Pydantic. Invalid replies are retried, never used."""
        config = self._config(system, temperature, max_output_tokens, response_mime_type="application/json",
                              response_json_schema=_inline_schema(schema.model_json_schema()))

        def check(response):
            try:
                return schema.model_validate_json(response.text or "")
            except ValidationError as exc:
                raise GeminiError(GeminiErrorKind.INVALID_RESPONSE, f"{exc.error_count()} validation error(s)") from None

        out = self._call(f"structured:{schema.__name__}", prompt, config, check)
        return self._result(out, text=out.response.text, parsed=out.checked)

    # ---------------------------------------------------------------- 6. function calling
    def propose_tool_calls(self, prompt: Any, tools: list[ToolSpec], *, system: str | None = None,
                           force: bool = False, temperature: float = 0.0, max_output_tokens: int = 1024) -> GeminiResult:
        """Gemini may answer with text or PROPOSE calls to `tools`.

        Automatic function calling is disabled: the SDK never runs a Python function. Proposals for
        unknown tools are rejected here; arguments are validated by validate_call() before anything runs.
        """
        config = self._config(
            system, temperature, max_output_tokens,
            tools=[types.Tool(function_declarations=[t.declaration() for t in tools])],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(
                mode=types.FunctionCallingConfigMode.ANY if force else types.FunctionCallingConfigMode.AUTO)),
        )
        known = {t.name for t in tools}

        def check(response):
            calls = [ProposedCall(name=fc.name, args=dict(fc.args or {})) for fc in (response.function_calls or [])]
            unknown = [c.name for c in calls if c.name not in known]
            if unknown:
                raise GeminiError(GeminiErrorKind.INVALID_RESPONSE, f"unknown tool(s) {unknown}")
            if not calls and not _safe_text(response):
                raise GeminiError(GeminiErrorKind.INVALID_RESPONSE, "neither text nor tool call")
            return calls

        out = self._call("tools", prompt, config, check)
        return self._result(out, text=_safe_text(out.response) or None, function_calls=out.checked)

    @staticmethod
    def validate_call(call: ProposedCall, tools: list[ToolSpec]) -> BaseModel:
        """Turn a proposal into a validated tool input. Raises pydantic.ValidationError if the arguments are wrong."""
        spec = next(t for t in tools if t.name == call.name)
        return spec.input_model.model_validate(call.args)


def _safe_text(response) -> str:
    """response.text, without the SDK warning noise when the reply only contains function calls."""
    parts = []
    for cand in getattr(response, "candidates", None) or []:
        for part in getattr(getattr(cand, "content", None), "parts", None) or []:
            if getattr(part, "text", None) and not getattr(part, "thought", False):
                parts.append(part.text)
    return "".join(parts).strip()


def _raise_if_blocked(response) -> None:
    feedback = getattr(response, "prompt_feedback", None)
    if feedback is not None and getattr(feedback, "block_reason", None):
        raise GeminiError(GeminiErrorKind.SAFETY_BLOCKED, str(feedback.block_reason))
    for cand in getattr(response, "candidates", None) or []:
        reason = str(getattr(cand, "finish_reason", "") or "")
        if reason.endswith(("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII")):
            raise GeminiError(GeminiErrorKind.SAFETY_BLOCKED, reason)


# --------------------------------------------------------------------------- shared instance

_service: GeminiService | None = None
_service_key: tuple | None = None
_service_lock = threading.Lock()


def _settings_key(s) -> tuple:
    return (s.gemini_api_key, s.gemini_model, s.gemini_fallback_model, s.gemini_timeout_seconds, s.gemini_max_attempts)


def get_gemini_service() -> GeminiService:
    """One shared client, rebuilt only if the settings change (e.g. in tests)."""
    global _service, _service_key
    s = get_settings()
    key = _settings_key(s)
    with _service_lock:
        if _service is None or _service_key != key:
            _service = GeminiService(s.gemini_api_key, s.gemini_model, fallback_model=s.gemini_fallback_model,
                                     timeout_seconds=s.gemini_timeout_seconds, max_attempts=s.gemini_max_attempts)
            _service_key = key
        return _service


def set_gemini_service(service: GeminiService | None) -> None:
    """Tests use this to plug in a fake client (no network, no quota)."""
    global _service, _service_key
    with _service_lock:
        _service = service
        s = get_settings()
        _service_key = _settings_key(s) if service else None
