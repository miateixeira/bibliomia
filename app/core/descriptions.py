"""Description cleaning, review/marketing filtering, and summary selection."""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass

_TAG_RE = re.compile(r"<[^>]+>")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“‘])")
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_FIRST_PERSON_RE = re.compile(r"\b(i|me|my|mine|i've|i'm|i'd|i'll)\b", re.IGNORECASE)
_OPINION_RE = re.compile(
    r"\b(i (?:really )?(?:loved|love|enjoyed|adored|recommend|think|found)|"
    r"i've (?:been )?recommend(?:ed|ing)?|one of my favou?rite|my favou?rite|"
    r"in my opinion|this book is a must|a must[- ]read)\b",
    re.IGNORECASE,
)
_SUMMARY_INDICATOR_RE = re.compile(
    r"\b(follows|tells the story|story of|set in|when|after|before|begins|centers on|"
    r"explores|chronicles|traces|examines|reveals|introduces|protagonist|narrator|"
    r"journey|quest|adventure|encounters|discovers|must|world|life of|novel about|"
    r"book about|account of|investigates|recounts|portrays|depicts|unfolds|struggles|"
    r"searches for|returns|leaves|finds)\b",
    re.IGNORECASE,
)

_CATALOG_SECTION_RE = re.compile(
    r"^\s*(?:also\s+)?(?:contained in|other editions?|also by|more by)\b.*$",
    re.IGNORECASE,
)
_LINK_ONLY_LINE_RE = re.compile(r"^\s*(?:[-*]\s*)?\[[^\]]+\]\([^)]+\)\s*$")
_SEPARATOR_LINE_RE = re.compile(r"^\s*[-–—_=]{3,}\s*$")

_HARD_REJECT_PATTERNS = [
    (re.compile(r"https?://|www\.\S+", re.IGNORECASE), "contains URL"),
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
    (re.compile(r"\b(critic|critics|criticism)\b", re.IGNORECASE), 15, "critic wording"),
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
            r"\blonglisted\b|\bbestsell(?:er|ing)\b",
            re.IGNORECASE,
        ),
        4,
        "award/marketing wording",
    ),
    (re.compile(r"★|⭐"), 18, "star rating"),
]

_MARKETING_PATTERNS = [
    (
        re.compile(
            r"\bnew edition\b|\brepackaged\b|\bnew cover\b|\btrade paperback\b|"
            r"\bfirst printing\b|\bforeword\b|\bintroduction by\b|\bafterword\b|"
            r"\bmotion picture\b|\bsoon to be\b|\bcelebrating\b|\banniversary\b|"
            r"\bavailable from\b|\bfrom the publisher\b",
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


_MOJIBAKE_MARKERS = ("Ã", "Â", "â€", "â€™", "â€œ", "â€\u009d", "Ð", "Ñ")


def normalize_text(value: str) -> str:
    """Normalize Unicode without dropping diacritics, repairing common mojibake."""
    text = value
    if any(marker in text for marker in _MOJIBAKE_MARKERS):
        for encoding in ("latin-1", "cp1252"):
            try:
                repaired = text.encode(encoding).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
            if repaired and repaired.count("\ufffd") <= text.count("\ufffd"):
                text = repaired
                break
    return unicodedata.normalize("NFC", text)


def _description_text(value: object) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        text = value.get("value")
        return text if isinstance(text, str) else None
    return None


def _strip_boilerplate(raw: str) -> str:
    text = normalize_text(raw).replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    cut = len(lines)
    for index, line in enumerate(lines):
        if _CATALOG_SECTION_RE.match(line):
            cut = index
            break
    lines = lines[:cut]
    while lines and (not lines[-1].strip() or _SEPARATOR_LINE_RE.match(lines[-1])):
        lines.pop()
    cleaned = [line for line in lines if not _LINK_ONLY_LINE_RE.match(line)]
    return "\n".join(cleaned).strip()


def score_description(value: object) -> DescriptionScore:
    raw = _description_text(value)
    if raw is None:
        return DescriptionScore(score=-100.0, accepted=False, reasons=("empty",))
    prepared = _strip_boilerplate(raw)
    text = re.sub(r"\s+", " ", prepared).strip()
    if not text:
        return DescriptionScore(score=-100.0, accepted=False, reasons=("empty",))

    reasons: list[str] = []
    hard_reject = False
    for pattern, reason in _HARD_REJECT_PATTERNS:
        if pattern.search(prepared):
            hard_reject = True
            reasons.append(reason)

    score = 10.0
    lower = text.casefold()

    if _OPINION_RE.search(text):
        score -= 28
        reasons.append("first-person/opinion")
    first_person = _FIRST_PERSON_RE.findall(lower)
    if first_person:
        score -= min(20, len(first_person) * 6)
        if "first-person/opinion" not in reasons:
            reasons.append("first-person pronoun")

    for pattern, penalty, reason in _REVIEW_PATTERNS:
        if pattern.search(text):
            score -= penalty
            reasons.append(reason)

    for pattern, penalty, reason in _MARKETING_PATTERNS:
        if pattern.search(text):
            score -= penalty
            reasons.append(reason)

    if re.search(r"(?:—|--)\s*[A-Z][a-z]+", text):
        score -= 8
        reasons.append("attribution")
    quote_count = text.count('"') + text.count("“") + text.count("”")
    if quote_count:
        score -= min(12, quote_count * 3)
        reasons.append("quoted text")

    sentences = [s for s in _SENTENCE_BOUNDARY_RE.split(text) if s.strip()]
    if 1 <= len(sentences) <= 5:
        score += 8
    elif len(sentences) > 5:
        score -= 4
        reasons.append("many sentences")

    if 40 <= len(text) <= 1500:
        score += 5
    elif len(text) > 3000:
        score -= 10
        reasons.append("very long")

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


def shorten_description(
    value: object,
    max_sentences: int | None = None,
    max_chars: int | None = None,
) -> str | None:
    """Clean provider descriptions; truncate only when explicit limits are given."""
    raw = _description_text(value)
    if not raw:
        return None
    text = _strip_boilerplate(raw)
    text = html.unescape(text)
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = _MD_LINK_RE.sub(r"\1", text)
    text = _TAG_RE.sub("", text)
    text = _URL_RE.sub("", text)
    text = re.sub(r"\s*(?:--|—|–|-)?\s*\(?back cover\)?\s*", " ", text, flags=re.IGNORECASE)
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

    result = text.strip()
    if max_sentences:
        sentences = [s.strip() for s in _SENTENCE_BOUNDARY_RE.split(result) if s.strip()]
        result = " ".join(sentences[:max_sentences]).strip()
    if max_chars:
        result = _truncate_at_word(result, max_chars)
        if result and result[-1] not in ".!?\"'”’":
            result = result.rstrip(" ,;:-") + "..."
    return result or None


def choose_summary(
    candidates: list[DescriptionCandidate] | None,
    max_sentences: int | None = None,
    max_chars: int | None = None,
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
