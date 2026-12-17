"""AI endpoints. Every Gemini request goes through the backend; the browser never sees the key."""

from fastapi import APIRouter, HTTPException

from api.deps import CurrentUser
from schemas.ai import AiCheckResponse, AiStatus, CategorizeRequest, CategorizeResponse
from services import categorizer
from services.gemini_service import GeminiError, get_gemini_service

router = APIRouter(prefix="/ai", tags=["AI (Gemini)"])


def _fail(err: GeminiError):
    raise HTTPException(err.http_status, err.user_message, headers={"X-AI-Error": str(err.kind)}) from None


@router.get("/status", response_model=AiStatus, summary="Is Gemini configured, and how did recent calls go? (no API call)")
def status(user: CurrentUser):
    return get_gemini_service().status()


@router.post("/check", response_model=AiCheckResponse, summary="Make one tiny real Gemini call to test the connection")
def check(user: CurrentUser):
    service = get_gemini_service()
    try:
        result = service.generate_text("Reply with the single word: ready", max_output_tokens=64, temperature=0)
    except GeminiError as err:
        _fail(err)
    return {"ok": True, "model": result.model, "latency_ms": result.latency_ms,
            "message": f"Gemini ({result.model}) answered in {result.latency_ms / 1000:.1f} s."}


@router.post("/categorize", response_model=CategorizeResponse, summary="Suggest a category for an expense description")
def categorize(body: CategorizeRequest, user: CurrentUser):
    try:
        return categorizer.suggest_category(user["id"], body.description)
    except GeminiError as err:
        _fail(err)
