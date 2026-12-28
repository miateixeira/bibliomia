"""Resolve and persist owner options chosen in the admin UI."""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from app.core.settings import Settings
from app.db.models import AppSetting
from app.services.ha_members import (
    ha_person_entries,
    household_member_names,
    owner_person_matches,
)

OWNER_SELECTION_KEY = "owner_person_entities"


def get_saved_owner_person_ids(db: Session) -> list[str] | None:
    """Return the saved HA person entity selection, or None when never saved."""
    setting = db.get(AppSetting, OWNER_SELECTION_KEY)
    if setting is None:
        return None
    try:
        parsed = json.loads(setting.value)
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, list):
        return None
    return [item for item in parsed if isinstance(item, str)]


def set_saved_owner_person_ids(db: Session, entity_ids: list[str]) -> None:
    """Persist an explicit HA person selection (empty list means no HA persons)."""
    setting = db.get(AppSetting, OWNER_SELECTION_KEY)
    if setting is None:
        setting = AppSetting(key=OWNER_SELECTION_KEY, value="[]")
    setting.value = json.dumps(entity_ids)
    db.add(setting)
    db.commit()


def clear_saved_owner_person_ids(db: Session) -> None:
    """Remove the saved selection so configuration defaults apply again."""
    setting = db.get(AppSetting, OWNER_SELECTION_KEY)
    if setting is not None:
        db.delete(setting)
        db.commit()


def resolved_owner_names(db: Session, settings: Settings) -> list[str]:
    """Resolve owner options using saved selection, else config, else all HA persons."""
    saved = get_saved_owner_person_ids(db)
    if saved is not None:
        return household_member_names(
            settings.household_members,
            saved,
            owner_persons_restrict=True,
        )
    return household_member_names(settings.household_members, settings.owner_persons)


def owner_settings_payload(db: Session, settings: Settings) -> dict[str, object]:
    """Build the Owner settings response with current discovered persons."""
    saved = get_saved_owner_person_ids(db)
    if saved is not None:
        filter_values = saved
        restrict_if_empty = True
        selection_source = "app"
    else:
        filter_values = list(settings.owner_persons or [])
        restrict_if_empty = False
        selection_source = "config" if filter_values else "all"

    persons = [
        {
            "entity_id": entity_id,
            "name": name,
            "selected": owner_person_matches(
                entity_id,
                name,
                filter_values,
                restrict_if_empty=restrict_if_empty,
            ),
        }
        for entity_id, name in ha_person_entries()
    ]
    fallback_members: list[str] = []
    seen: set[str] = set()
    for name in settings.household_members or []:
        cleaned = " ".join(str(name).split()).strip()
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        fallback_members.append(cleaned)
    return {
        "persons": persons,
        "has_saved_selection": saved is not None,
        "selection_source": selection_source,
        "fallback_members": fallback_members,
    }
