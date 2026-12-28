from app.services import ha_members


def test_household_member_names_prefers_ha_and_includes_configured(monkeypatch) -> None:
    monkeypatch.setattr(ha_members, "_ha_person_names", lambda: ["Alex", "Mia", "Zoe"])

    assert ha_members.household_member_names(["Mia", "Sam"]) == [
        "Alex",
        "Mia",
        "Zoe",
        "Sam",
    ]


def test_household_member_names_deduplicates_case_insensitively(monkeypatch) -> None:
    monkeypatch.setattr(ha_members, "_ha_person_names", lambda: ["ALEX", "Mia"])

    assert ha_members.household_member_names(["mia", "Sam"]) == ["ALEX", "Mia", "Sam"]


def test_household_member_names_without_ha_returns_configured(monkeypatch) -> None:
    monkeypatch.setattr(ha_members, "_ha_person_names", lambda: [])

    assert ha_members.household_member_names(["Alex", "Sam"]) == ["Alex", "Sam"]


def test_resolve_default_owner_name_matches_available_owner_case_insensitively() -> None:
    assert ha_members.resolve_default_owner_name(["Alex", "Mia"], " mia ") == "Mia"


def test_resolve_default_owner_name_returns_blank_when_unmatched_or_empty() -> None:
    assert ha_members.resolve_default_owner_name(["Alex", "Mia"], "Sam") == ""
    assert ha_members.resolve_default_owner_name(["Alex", "Mia"], "") == ""
    assert ha_members.resolve_default_owner_name(["Alex", "Mia"], None) == ""
    assert ha_members.resolve_default_owner_name([], "Alex") == ""
