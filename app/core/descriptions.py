"""Description cleaning, review/marketing filtering, and summary selection."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

_TAG_RE = re.compile(r"<[^>]+>")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“‘])")
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_FIRST_PERSON_RE = re.compile(r"\b(i|me|my|mine|we|our|us|i've|i'm|i'd|i'll)\b", re.IGNORECASE)
_SUMMARY_INDICATOR_RE = re.compile(
    r"\b(follows|tells the story|story of|set in|when|after|before|begins|centers on|"
    r"explores|chronicles|traces|examines|reveals|introduces|protagonist|narrator|"
    r"journey|quest|adventure|encounters|discovers|must|world|life of|novel about|"
    r"book about|account of|investigates|recounts|portrays|depicts|unfolds|struggles|"
    r"searches for|returns|leaves|finds)\b",
    re.IGNORECASE,
)

_HARD_REJECT_PATTERNS = [
    (re.compile(r"https?://|www\.", re.IGNORECASE), "contains URL"),
    (re.compile(r"\[[^\]]+\]\([^)]+\)"), "contains Markdown link"),
    (re.compile(r"(?m)^\s*>"), "contains blockquote"),
    (re.compile(r"\bcomment by\b", re.IGNORECASE), "commentary/review"),
    (re.compile(r"\bpraise for\b", re.IGNORECASE), "praise/review"),
]

# (pattern, penalty, reason)
_REVIEW_PATTERNS = [
    (re.compile(r"\breview(?:s|ed|er)?\b", re.IGNORECASE), 24, "review wording"),
    (re.compile(r"\brecommend(?:s|ed|ing|ation)?\b", re.IGNORECASE), 24, "review/recommendation"),
    (re.compile(r"\bfavou?rite\b", re.IGNORECASE), 28, "review/opinion"),
    (re.compile(r"\bcritic(?:s|al|ism)?\b", re.IGNORECASE), 15, "critic wording"),
    (
        re.compile(
            r"\b(the guardian|guardian|kirkus|publishers weekly|new york times|nyt|"
            r"washington post|booklist|library journal)\b",
            re.IGNORECASE,
        ),
        26,
        "review publication",
    ),
    (re.compile(r"\bbest book\b|\bbook of the year\b|\bmust[- ]read\b", re.IGNORECASE), 18, "review praise"),
    (
        re.compile(
            r"\b(tour de force|riveting|triumph|masterpiece|page[- ]turner|gripping|"
            r"compelling|unforgettable|stunning|brilliant|exquisite|revelatory|"
            r"mesmerizing)\b",
            re.IGNORECASE,
        ),
        10,
        "review adjectives",
    ),
    (
        re.compile(
            r"\baward[- ]winning\b|\bwinner of\b|\bfinalist\b|\bshortlisted\b|"
            r"\blonglisted\b|\bacclaim(?:ed)?\b|\bbestsell(?:er|ing)\b",
            re.IGNORECASE,
        ),
        12,
        "award/marketing wording",
    ),
    (re.compile(r"★|⭐"), 18, "star rating"),
]

_MARKETING_PATTERNS = [
    (
        re.compile(
            r"\bnew edition\b|\brepackaged\b|\bnew cover\b|\btrade paperback\b|"
            r"\bfirst printing\b|\b(?:million|\d[\d,]*)\s+cop(?:y|ies)\b|"
            r"\bforeword\b|\bintroduction by\b|\bafterword\b|\bmotion picture\b|"
            r"\bsoon to be\b|\bcelebrating\b|\banniversary\b|\bavailable from\b|"
            r"\bfrom the publisher\b",
            re.IGNORECASE,
        ),
        20,
        "edition/marketing copy",
    ),
    (
        re.compile(r"\bpaperback\b|\bhardcover\b|\baudiobook\b|\bebook\b", re.IGNORECASE),
        8,
        "edition wording",
    ),
]


@dataclass(frozen=True)
class DescriptionCandidate:
    text: str
    source: str
    label: str = ""


@dataclass(frozen=True)
class DescriptionScore:
    score: float
    accepted: bool
    reasons: tuple[str, ...] = ()


def _description_text(value: object) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        text = value.get("value")
        return text if isinstance(text, str) else None
    return None


def score_description(value: object) -> DescriptionScore:
    raw = _description_text(value)
    if raw is None:
        return DescriptionScore(score=-100.0, accepted=False, reasons=("empty",))
    text = re.sub(r"\s+", " ", raw).strip()
    if not text:
        return DescriptionScore(score=-100.0, accepted=False, reasons=("empty",))

    reasons: list[str] = []
    hard_reject = False
    for pattern, reason in _HARD_REJECT_PATTERNS:
        if pattern.search(raw):
            hard_reject = True
            reasons.append(reason)

    score = 10.0
    lower = text.casefold()

    first_person = _FIRST_PERSON_RE.findall(lower)
    if first_person:
        score -= min(36, len(first_person) * 12)
        reasons.append("first-person/opinion")

    for pattern, penalty, reason in _REVIEW_PATTERNS:
        if pattern.search(text):
            score -= penalty
            reasons.append(reason)

    for pattern, penalty, reason in _MARKETING_PATTERNS:
        if pattern.search(text):
            score -= penalty
            reasons.append(reason)

    # Attribution/quoted-review formatting.
    if re.search(r"(?:—|--)\s*[A-Z][a-z]+", text):
        score -= 12
        reasons.append("attribution")
    quote_count = text.count('"') + text.count("“") + text.count("”")
    if quote_count:
        score -= min(12, quote_count * 3)
        reasons.append("quoted text")
    if len([p for p in re.split(r"\n\s*\n", raw.strip()) if p.strip()]) > 2:
        score -= 8
        reasons.append("multi-paragraph")

    sentences = [s for s in _SENTENCE_BOUNDARY_RE.split(text) if s.strip()]
    if 1 <= len(sentences) <= 4:
        score += 8
    elif len(sentences) > 4:
        score -= 5
        reasons.append("too many sentences")

    if 40 <= len(text) <= 900:
        score += 5
    elif len(text) > 1500:
        score -= 10
        reasons.append("too long")

    indicators = {m.group(1).casefold() for m in _SUMMARY_INDICATOR_RE.finditer(text)}
    if indicators:
        score += min(len(indicators), 4) * 5
    else:
        reasons.append("few summary indicators")

    return DescriptionScore(
        score=score,
        accepted=not hard_reject and score >= 5,
        reasons=tuple(reasons),
    )


def _truncate_at_word(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:.-")
    return (cut or text[:max_chars]) + "..."


def shorten_description(value: object, max_sentences: int = 3, max_chars: int = 480) -> str | None:
    """Clean provider descriptions and keep a short 2-3 sentence summary."""
    raw = _description_text(value)
    if not raw:
        return None
    text = html.unescape(raw)
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = _MD_LINK_RE.sub(r"\1", text)
    text = _TAG_RE.sub("", text)
    text = _URL_RE.sub("", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")

    lines: list[str] = []
    for line in text.split("\n"):
        line = re.sub(r"^\s*(?:>+|[-*]+)\s*", "", line).strip()
        if not line:
            continue
        if re.fullmatch(
            r"[\-–—]*\s*\(?(back cover|front cover|first edition jacket|jacket)\)?\s*[\-–—]*",
            line,
            flags=re.IGNORECASE,
        ):
            continue
        lines.append(line)
    text = " ".join(lines)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None

    sentences = [s.strip() for s in _SENTENCE_BOUNDARY_RE.split(text) if s.strip()]
    if not sentences:
        sentences = [text]
    picked = sentences[:max_sentences]
    result = " ".join(picked).strip()
    result = _truncate_at_word(result, max_chars)
    if result and result[-1] not in ".!?\"'”’":
        result = result.rstrip(" ,;:-") + "..."
    return result or None


def choose_summary(
    candidates: list[DescriptionCandidate] | None,
    max_sentences: int = 3,
    max_chars: int = 480,
) -> tuple[str | None, DescriptionCandidate | None]:
    """Pick the best accepted summary-like candidate; stable tie-break preserves input order."""
    scored: list[tuple[float, int, DescriptionCandidate]] = []
    for index, candidate in enumerate(candidates or []):
        result = score_description(candidate.text)
        if result.accepted:
            scored.append((result.score, index, candidate))
    scored.sort(key=lambda item: (-item[0], item[1]))
    for _, _, candidate in scored:
        summary = shorten_description(candidate.text, max_sentences=max_sentences, max_chars=max_chars)
        if summary:
            return summary, candidate
    return None, None
