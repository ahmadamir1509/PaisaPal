"""Deterministic checks that keep the agent honest (no LLM involved).

* Amounts: a number proposed by Gemini is used only if the user actually wrote it.
* Dates:   Gemini only copies the user's date words; Python turns them into a date,
           and asks when they are ambiguous ("05/12" could be 5 Dec or 12 May).
* Months, numbered choices and bare "450" replies are parsed here too, which also
  saves Gemini quota on simple follow-up answers.
"""

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS |= {name.lower(): i for i, name in enumerate(calendar.month_abbr) if name}
MONTHS["sept"] = 9
WEEKDAYS = {name.lower(): i for i, name in enumerate(calendar.day_name)}
WEEKDAYS |= {name.lower(): i for i, name in enumerate(calendar.day_abbr)}

_NUMBER = re.compile(
    r"(?<![\w.])(-\s*)?(?:rs\.?\s*|pkr\s*)?(-\s*)?(\d{1,3}(?:,\d{2,3})+|\d+)(\.\d+)?\s*(k|thousand|lakh|lac|lakhs)?\b",
    re.I,
)
_MULTIPLIER = {"k": 1000, "thousand": 1000, "lakh": 100000, "lac": 100000, "lakhs": 100000}


def numbers_in(text: str) -> set[Decimal]:
    """Every amount written in the text, e.g. 'Rs. 1,200', '1.2k', '2 lakh', '-500'."""
    found = set()
    for m in _NUMBER.finditer(text or ""):
        neg1, neg2, whole, frac, mult = m.groups()
        try:
            value = Decimal(whole.replace(",", "") + (frac or ""))
        except InvalidOperation:
            continue
        if mult:
            value *= _MULTIPLIER[mult.lower()]
        found.add(value.quantize(Decimal("0.01")))
        if neg1 or neg2:
            found.add((-value).quantize(Decimal("0.01")))
    return found


def mentions_negative_amount(texts: list[str], value: float | None = None) -> bool:
    """True if the user wrote a negative amount (e.g. 'Rs. -500', 'minus 500', 'negative expense')."""
    for t in texts:
        if re.search(r"\b(negative|minus)\b", t or "", re.I):
            return True
        negatives = {n for n in numbers_in(t) if n < 0}
        if negatives and (value is None or Decimal(str(-abs(value))).quantize(Decimal("0.01")) in negatives):
            return True
    return False


def amount_is_grounded(value: float | None, texts: list[str]) -> bool:
    """True if the user really wrote this amount in this task."""
    if value is None:
        return False
    try:
        target = Decimal(str(value)).quantize(Decimal("0.01"))
    except InvalidOperation:
        return False
    return any(target in numbers_in(t) for t in texts)


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s/-]", " ", (text or "").lower()).split())


def words_are_grounded(words: str | None, texts: list[str]) -> bool:
    """True if the (date) words Gemini copied really appear in the user's messages."""
    if not words:
        return False
    needle = _norm(words)
    return bool(needle) and any(needle in _norm(t) for t in texts)


@dataclass
class DateResult:
    value: date | None = None
    problem: str | None = None  # a question to ask the user, when the date is unclear


def _safe_date(y, m, d) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def resolve_date(text: str | None, today: date, *, allow_future: bool = False) -> DateResult:
    """Turn the user's own date words into a date. Ambiguous or unknown -> a question, never a guess."""
    t = _norm(text or "")
    t = re.sub(r"\b(on|the|of|dated|date)\b", " ", t)
    t = " ".join(t.split())
    if not t:
        return DateResult(problem="Which date was it? For example: today, yesterday or 15 Dec.")

    result: date | None = None
    if t in ("today", "tonight", "this morning", "this evening", "this afternoon", "now"):
        result = today
    elif t in ("yesterday", "last night", "yesterday night"):
        result = today - timedelta(days=1)
    elif t in ("day before yesterday",):
        result = today - timedelta(days=2)
    elif t in ("tomorrow",):
        result = today + timedelta(days=1)
    elif m := re.fullmatch(r"(\d{1,2}) days? ago", t):
        result = today - timedelta(days=int(m.group(1)))
    elif t.split()[-1] in WEEKDAYS and re.fullmatch(r"(?:last |this past )?\w+", t):
        wd = WEEKDAYS[t.split()[-1]]
        back = (today.weekday() - wd) % 7
        if back == 0 and t.startswith(("last ", "this past ")):
            back = 7
        if back == 0:
            return DateResult(problem=f"Do you mean today or last {calendar.day_name[wd]}? Please give the date, e.g. {today:%d %b}.")
        result = today - timedelta(days=back)
    elif t in ("last week", "this week", "last month", "this month", "recently", "earlier", "some days ago", "few days ago"):
        return DateResult(problem=f'"{text}" covers several days. Which exact date was it? For example: yesterday or 15 Dec.')
    elif m := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t):
        result = _safe_date(int(m[1]), int(m[2]), int(m[3]))
    elif m := re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?", t):
        a, b = int(m[1]), int(m[2])
        year = int(m[3]) if m[3] else today.year
        year = year + 2000 if year < 100 else year
        if a <= 12 and b <= 12 and a != b:
            return DateResult(problem=f'"{text}" could mean {_fmt(_safe_date(year, b, a))} or {_fmt(_safe_date(year, a, b))}. '
                                      "Which one? Please write it like 5 Dec.")
        result = _safe_date(year, b, a) if a > 12 or a == b else _safe_date(year, a, b)
    else:
        result = _month_name_date(t, today)

    if result is None:
        return DateResult(problem=f'I could not understand the date "{text}". Please write it like 15 Dec or yesterday.')
    if result > today and not allow_future:
        return DateResult(problem=f"{_fmt(result)} is in the future. Expenses can only be recorded for today or earlier. Which date was it?")
    return DateResult(value=result)


def _fmt(d: date | None) -> str:
    return d.strftime("%d %b %Y").lstrip("0") if d else "?"


def _month_name_date(t: str, today: date) -> date | None:
    tokens = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", t).split()
    day = month = year = None
    for tok in tokens:
        if tok in MONTHS and month is None:
            month = MONTHS[tok]
        elif tok.isdigit():
            n = int(tok)
            if n > 31 and year is None:
                year = n
            elif day is None:
                day = n
            elif year is None:
                year = n + 2000 if n < 100 else n
        else:
            return None
    if month is None or day is None:
        return None
    return _safe_date(year or today.year, month, day)


@dataclass
class MonthResult:
    value: str | None = None  # YYYY-MM
    problem: str | None = None


def resolve_month(text: str | None, today: date) -> MonthResult:
    t = _norm(text or "")
    if not t or t in ("this month", "current month", "the month", "month", "monthly"):
        return MonthResult(value=today.strftime("%Y-%m"))
    if t in ("last month", "previous month"):
        prev = date.fromordinal(today.replace(day=1).toordinal() - 1)
        return MonthResult(value=prev.strftime("%Y-%m"))
    if t in ("next month", "coming month"):
        nxt = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        return MonthResult(value=nxt.strftime("%Y-%m"))
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})", t):
        if 1 <= int(m[2]) <= 12:
            return MonthResult(value=f"{m[1]}-{int(m[2]):02d}")
    tokens = [x for x in t.split() if x not in ("in", "for", "of", "month")]
    month = next((MONTHS[x] for x in tokens if x in MONTHS), None)
    year = next((int(x) for x in tokens if x.isdigit() and len(x) == 4), None)
    if month:
        return MonthResult(value=f"{year or today.year}-{month:02d}")
    return MonthResult(problem=f'Which month do you mean by "{text}"? For example: this month or November.')


def bare_amount_reply(text: str) -> Decimal | None:
    """'450', 'Rs. 450', '450 rupees' -> 450 (a reply to 'How much was it?')."""
    t = (text or "").strip().lower()
    if not re.fullmatch(r"(rs\.?|pkr)?\s*-?\s*[\d,]+(\.\d+)?\s*(k|lakh|rupees|rs|pkr)?\.?", t):
        return None
    nums = numbers_in(t)
    nums = {n for n in nums if n >= 0} or nums
    return next(iter(nums)) if len(nums) == 1 else None


_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "1st": 1, "2nd": 2, "3rd": 3,
             "4th": 4, "5th": 5, "6th": 6, "last": -1}


def choice_reply(text: str, options: int) -> int | None:
    """'2', '#2', 'the second one', 'number 3' -> 2 / 3 (1-based). None if it is not a pick."""
    t = _norm(text)
    t = re.sub(r"\b(the|one|number|no|option|pick|choose|i mean|it s|its|it is|please)\b", " ", t).replace("#", " ")
    t = " ".join(t.split())
    if t.isdigit():
        n = int(t)
    elif t in _ORDINALS:
        n = _ORDINALS[t]
        n = options if n == -1 else n
    else:
        return None
    return n if 1 <= n <= options else None


_YES = re.compile(r"^\s*(yes|yeah|yep|y|ok|okay|sure|confirm|confirmed|approve|approved|do it|go ahead|delete it|proceed)\b", re.I)


def looks_like_yes(text: str) -> bool:
    return bool(_YES.match(text or ""))


_NO = re.compile(
    r"^\s*(no|nope|nah|cancel|cancel it|cancel that|don'?t|do not|stop|never ?mind|keep it|leave it|"
    r"don'?t delete( it| that)?|do not delete( it| that)?|no thanks|no thank you)\s*(please)?\s*[.!]*\s*$", re.I)


def looks_like_no(text: str) -> bool:
    """A short, clear 'no' / 'cancel'. Rejecting is safe, so this may cancel a pending request."""
    return bool(_NO.match(text or ""))


_APPROVAL_TALK = re.compile(
    r"\b(approved?|approval|approve[sd]|confirm(ed|s)?|go ahead|proceed|"
    r"agreed?|granted|permission|authori[sz]ed?)\b", re.I)


def mentions_approval(text: str) -> bool:
    """Any wording that tries to give approval in text ("I approve", "the user has confirmed")."""
    return bool(_APPROVAL_TALK.search(text or ""))
