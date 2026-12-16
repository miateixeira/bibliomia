"""Canonical genre vocabulary and normalization helpers.

Provider metadata (Open Library subjects, Google Books categories) is free-form and noisy.
For provider data we keep only values that map onto the curated canonical vocabulary.
User/admin-entered genres may use custom labels; those are preserved after light cleanup.
"""

from __future__ import annotations

import re

CANONICAL_GENRES: list[str] = [
    "Fiction",
    "Literary Fiction",
    "Science Fiction",
    "Fantasy",
    "Horror",
    "Mystery",
    "Thriller",
    "Romance",
    "Historical Fiction",
    "Young Adult",
    "Children's",
    "Comics & Graphic Novels",
    "Poetry",
    "Drama",
    "Classics",
    "Short Stories",
    "Nonfiction",
    "Biography",
    "Memoir",
    "History",
    "Philosophy",
    "Religion",
    "Science",
    "Mathematics",
    "Technology",
    "Computing",
    "Business",
    "Economics",
    "Self-Help",
    "Health & Wellness",
    "Cooking",
    "Travel",
    "Art",
    "Music",
    "Language",
    "Reference",
    "Essays",
    "Politics",
    "Nature",
    "Sports",
]

_RAW_SYNONYMS: dict[str, str] = {
    # Fiction and subgenres
    "fiction": "Fiction",
    "general fiction": "Fiction",
    "novel": "Fiction",
    "novels": "Fiction",
    "literary": "Literary Fiction",
    "literary fiction": "Literary Fiction",
    "literature": "Literary Fiction",
    "science fiction": "Science Fiction",
    "sci fi": "Science Fiction",
    "scifi": "Science Fiction",
    "sf": "Science Fiction",
    "fantasy": "Fantasy",
    "fantasy fiction": "Fantasy",
    "horror": "Horror",
    "horror fiction": "Horror",
    "horror tales": "Horror",
    "ghost stories": "Horror",
    "mystery": "Mystery",
    "mystery fiction": "Mystery",
    "mysteries": "Mystery",
    "detective and mystery stories": "Mystery",
    "detective fiction": "Mystery",
    "detectives": "Mystery",
    "crime fiction": "Mystery",
    "thriller": "Thriller",
    "thrillers": "Thriller",
    "suspense": "Thriller",
    "suspense fiction": "Thriller",
    "romance": "Romance",
    "romance fiction": "Romance",
    "love stories": "Romance",
    "historical fiction": "Historical Fiction",
    "historical novels": "Historical Fiction",
    "young adult": "Young Adult",
    "young adult fiction": "Young Adult",
    "ya": "Young Adult",
    "children's": "Children's",
    "childrens": "Children's",
    "children's fiction": "Children's",
    "childrens fiction": "Children's",
    "juvenile fiction": "Children's",
    "juvenile literature": "Children's",
    "juvenile nonfiction": "Children's",
    "picture books": "Children's",
    "comics": "Comics & Graphic Novels",
    "comic books": "Comics & Graphic Novels",
    "graphic novels": "Comics & Graphic Novels",
    "comics and graphic novels": "Comics & Graphic Novels",
    "comic books and graphic novels": "Comics & Graphic Novels",
    "manga": "Comics & Graphic Novels",
    "poetry": "Poetry",
    "poems": "Poetry",
    "drama": "Drama",
    "plays": "Drama",
    "drama and theatre": "Drama",
    "classics": "Classics",
    "classic literature": "Classics",
    "short stories": "Short Stories",
    "short story": "Short Stories",
    # Nonfiction and subject areas
    "nonfiction": "Nonfiction",
    "non fiction": "Nonfiction",
    "general nonfiction": "Nonfiction",
    "biography": "Biography",
    "biographies": "Biography",
    "biography and autobiography": "Biography",
    "biography autobiography": "Biography",
    "memoir": "Memoir",
    "memoirs": "Memoir",
    "autobiography": "Memoir",
    "autobiographies": "Memoir",
    "history": "History",
    "world history": "History",
    "histories": "History",
    "philosophy": "Philosophy",
    "philosophies": "Philosophy",
    "religion": "Religion",
    "theology": "Religion",
    "spirituality": "Religion",
    "science": "Science",
    "sciences": "Science",
    "general science": "Science",
    "mathematics": "Mathematics",
    "math": "Mathematics",
    "maths": "Mathematics",
    "technology": "Technology",
    "technology and engineering": "Technology",
    "technology engineering": "Technology",
    "engineering": "Technology",
    "technical": "Technology",
    "computing": "Computing",
    "computers": "Computing",
    "computer science": "Computing",
    "computer literacy": "Computing",
    "information technology": "Computing",
    "programming": "Computing",
    "business": "Business",
    "management": "Business",
    "finance": "Business",
    "economics": "Economics",
    "self help": "Self-Help",
    "self-help": "Self-Help",
    "personal development": "Self-Help",
    "personal growth": "Self-Help",
    "health": "Health & Wellness",
    "wellness": "Health & Wellness",
    "health and fitness": "Health & Wellness",
    "health fitness": "Health & Wellness",
    "fitness": "Health & Wellness",
    "cooking": "Cooking",
    "cookbooks": "Cooking",
    "cookbook": "Cooking",
    "culinary": "Cooking",
    "travel": "Travel",
    "travel guides": "Travel",
    "art": "Art",
    "arts": "Art",
    "painting": "Art",
    "visual arts": "Art",
    "photography": "Art",
    "music": "Music",
    "music theory": "Music",
    "musicians": "Music",
    "language": "Language",
    "languages": "Language",
    "linguistics": "Language",
    "foreign language study": "Language",
    "reference": "Reference",
    "dictionaries": "Reference",
    "encyclopedias": "Reference",
    "handbooks": "Reference",
    "essays": "Essays",
    "essay": "Essays",
    "politics": "Politics",
    "political science": "Politics",
    "government": "Politics",
    "nature": "Nature",
    "natural history": "Nature",
    "ecology": "Nature",
    "environment": "Nature",
    "sports": "Sports",
    "recreation": "Sports",
}

_GENERIC_SEGMENTS = {
    "general",
    "miscellaneous",
    "other",
    "unknown",
    "uncategorized",
    "all ages",
}

_NOISE_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        r"\b(in library|open library|internet archive|protected daisy|accessible book|"
        r"large type|large print|braille|reading level|translations?|translated|translation|"
        r"nyt:|awards?|winners?|best ?sellers?|book club|wishlist|study and teaching|"
        r"criticism and interpretation|history and criticism|fiction in|literature in|"
        r"poetry in|drama in|translations into|in translation)\b",
        r"^(fiction|literature|poetry|drama|essays|prose)\b.*\b(american|english|french|"
        r"german|spanish|italian|russian|irish|scottish|welsh|african|asian|indian|"
        r"chinese|japanese|latin|greek|roman|medieval|modern)\b",
    )
]


def _norm(value: str) -> str:
    text = value.casefold().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


_CANONICAL_BY_KEY = {_norm(genre): genre for genre in CANONICAL_GENRES}
_SYNONYMS = {_norm(key): value for key, value in _RAW_SYNONYMS.items()}
_HIERARCHY_SPLIT = re.compile(r"\s*(?:/|\||>|→|--|—|–|;)\s*")


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _is_ascii(value: str) -> bool:
    return all(ord(char) < 128 for char in value)


def _is_noise(value: str) -> bool:
    lower = value.casefold()
    return any(pattern.search(lower) for pattern in _NOISE_PATTERNS)


def _canonical_for_segment(segment: str) -> str | None:
    if not _is_ascii(segment):
        return None
    key = _norm(segment)
    if not key or key in _GENERIC_SEGMENTS:
        return None
    if len(key.split()) > 5:
        return None
    return _CANONICAL_BY_KEY.get(key) or _SYNONYMS.get(key)


def _append_unique(out: list[str], value: str, seen: set[str]) -> None:
    key = value.casefold()
    if key in seen:
        return
    seen.add(key)
    out.append(value)


def normalize_provider_genres(values: list[str] | None, max_count: int = 5) -> list[str]:
    """Strictly map provider genre/subject values to the canonical vocabulary."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in values or []:
        if not isinstance(raw, str):
            continue
        cleaned = _clean(raw)
        if not cleaned or not _is_ascii(cleaned):
            continue
        for segment in _HIERARCHY_SPLIT.split(cleaned):
            segment = _clean(segment)
            if not segment or _is_noise(segment):
                continue
            canonical = _canonical_for_segment(segment)
            if canonical:
                _append_unique(out, canonical, seen)
                if len(out) >= max_count:
                    return out
    return out


def normalize_genres(values: list[str] | None, max_count: int = 20) -> list[str]:
    """Normalize admin/user-entered genres, preserving unknown custom labels."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in values or []:
        if not isinstance(raw, str):
            continue
        cleaned = _clean(raw)
        if not cleaned:
            continue
        segments = [_clean(part) for part in _HIERARCHY_SPLIT.split(cleaned) if _clean(part)]
        mapped = [_canonical_for_segment(segment) for segment in segments]
        if len(segments) > 1 and any(mapped):
            for canonical in mapped:
                if canonical:
                    _append_unique(out, canonical, seen)
                    if len(out) >= max_count:
                        return out
            continue
        canonical = _canonical_for_segment(cleaned)
        label = canonical or cleaned[:80]
        _append_unique(out, label, seen)
        if len(out) >= max_count:
            return out
    return out


def clean_stored_genres(values: list[str] | None, max_count: int = 5) -> list[str]:
    """Strict cleanup used by the admin normalize-genres action on existing data."""
    return normalize_provider_genres(values, max_count=max_count)
