"""Discover household members from Home Assistant person entities (add-on only)."""

from __future__ import annotations

import os
import time

import httpx

_CACHE_SECONDS = 60.0
_cache_time = 0.0
_cache_entries: list[tuple[str, str]] = []


def _reset_cache() -> None:
    global _cache_time, _cache_entries
    _cache_time = 0.0
    _cache_entries = []


def _ha_person_entries() -> list[tuple[str, str]]:
    """Return ``(entity_id, friendly_name)`` pairs via the Supervisor Core API proxy."""
    global _cache_time, _cache_entries
    token = os.environ.get("SUPERVISOR_TOKEN", "").strip()
    if not token:
        return []
    now = time.monotonic()
    if now - _cache_time < _CACHE_SECONDS:
        return list(_cache_entries)

    entries: list[tuple[str, str]] = []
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
                if isinstance(name, str) and name.strip():
                    entries.append((entity_id.strip(), name.strip()))
    except (httpx.HTTPError, ValueError):
        entries = []

    _cache_time = now
    _cache_entries = entries
    return list(entries)


def ha_person_entries() -> list[tuple[str, str]]:
    """Return discovered HA person entries as ``(entity_id, friendly_name)`` pairs."""
    return list(_ha_person_entries())


def _ha_person_names() -> list[str]:
    """Return friendly names for discovered HA person entities."""
    return [name for _, name in _ha_person_entries()]


def _clean_casefold(value: str) -> str:
    return " ".join(value.split()).strip().casefold()


def owner_person_matches(
    entity_id: str,
    name: str,
    filter_values: list[str] | None,
    *,
    restrict_if_empty: bool = False,
) -> bool:
    """Return whether an HA person matches entity IDs/friendly names in a filter."""
    allowed = {
        _clean_casefold(value)
        for value in (filter_values or [])
        if isinstance(value, str) and _clean_casefold(value)
    }
    if not allowed:
        return not restrict_if_empty
    return entity_id.strip().casefold() in allowed or _clean_casefold(name) in allowed


def household_member_names(
    configured: list[str] | None,
    owner_persons: list[str] | None = None,
    *,
    owner_persons_restrict: bool = False,
) -> list[str]:
    """HA person names first (optionally filtered), then configured fallback names."""
    ordered: list[str] = []
    for entity_id, name in ha_person_entries():
        if not owner_person_matches(
            entity_id, name, owner_persons, restrict_if_empty=owner_persons_restrict
        ):
            continue
        ordered.append(name)
    ordered.extend(list(configured or []))

    names: list[str] = []
    seen: set[str] = set()
    for name in ordered:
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
