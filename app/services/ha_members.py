"""Discover household members from Home Assistant person entities (add-on only)."""

from __future__ import annotations

import os
import time

import httpx

_CACHE_SECONDS = 60.0
_cache_time = 0.0
_cache_names: list[str] = []


def _reset_cache() -> None:
    global _cache_time, _cache_names
    _cache_time = 0.0
    _cache_names = []


def _ha_person_names() -> list[str]:
    """Return ``person.*`` friendly names via the Supervisor Core API proxy."""
    global _cache_time, _cache_names
    token = os.environ.get("SUPERVISOR_TOKEN", "").strip()
    if not token:
        return []
    now = time.monotonic()
    if now - _cache_time < _CACHE_SECONDS:
        return list(_cache_names)

    names: list[str] = []
    try:
        response = httpx.get(
            "http://supervisor/core/api/states",
            headers={"Authorization": f"Bearer {token}"},
            timeout=3.0,
        )
        if not response.is_error:
            for state in response.json():
                if not isinstance(state, dict):
                    continue
                entity_id = state.get("entity_id")
                if not isinstance(entity_id, str) or not entity_id.startswith("person."):
                    continue
                attributes = state.get("attributes") or {}
                name = attributes.get("friendly_name") if isinstance(attributes, dict) else None
                if isinstance(name, str) and name.strip() and name.strip() not in names:
                    names.append(name.strip())
    except (httpx.HTTPError, ValueError):
        names = []

    _cache_time = now
    _cache_names = names
    return list(names)


def household_member_names(configured: list[str] | None) -> list[str]:
    """HA person names first, then configured fallback/additional names, de-duplicated."""
    names: list[str] = []
    seen: set[str] = set()
    for name in list(_ha_person_names()) + list(configured or []):
        if not isinstance(name, str):
            continue
        cleaned = " ".join(name.split()).strip()
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        names.append(cleaned)
    return names


def resolve_default_owner_name(members: list[str], configured_default: str | None) -> str:
    """Return the matching owner option, or an empty string when unmatched/blank."""
    requested = " ".join((configured_default or "").split()).strip()
    if not requested:
        return ""
    requested_key = requested.casefold()
    for member in members:
        if member.casefold() == requested_key:
            return member
    return ""
