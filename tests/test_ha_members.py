from app.services import ha_members


def test_household_member_names_prefers_ha_and_includes_configured(monkeypatch) -> None:
    monkeypatch.setattr(
        ha_members,
        "_ha_person_entries",
        lambda: [
            ("person.alex", "Alex"),
            ("person.mia", "Mia"),
            ("person.zoe", "Zoe"),
        ],
    )

    assert ha_members.household_member_names(["Mia", "Sam"]) == [
        "Alex",
        "Mia",
        "Zoe",
        "Sam",
    ]


def test_household_member_names_deduplicates_case_insensitively(monkeypatch) -> None:
    monkeypatch.setattr(
        ha_members,
        "_ha_person_entries",
        lambda: [("person.alex", "ALEX"), ("person.mia", "Mia")],
    )

    assert ha_members.household_member_names(["mia", "Sam"]) == ["ALEX", "Mia", "Sam"]


def test_household_member_names_without_ha_returns_configured(monkeypatch) -> None:
    monkeypatch.setattr(ha_members, "_ha_person_entries", lambda: [])

    assert ha_members.household_member_names(["Alex", "Sam"]) == ["Alex", "Sam"]


def test_resolve_default_owner_name_matches_available_owner_case_insensitively() -> None:
    assert ha_members.resolve_default_owner_name(["Alex", "Mia"], " mia ") == "Mia"


def test_resolve_default_owner_name_returns_blank_when_unmatched_or_empty() -> None:
    assert ha_members.resolve_default_owner_name(["Alex", "Mia"], "Sam") == ""
    assert ha_members.resolve_default_owner_name(["Alex", "Mia"], "") == ""
    assert ha_members.resolve_default_owner_name(["Alex", "Mia"], None) == ""
    assert ha_members.resolve_default_owner_name([], "Alex") == ""


def test_owner_persons_filters_ha_persons_by_entity_id_or_name(monkeypatch) -> None:
    monkeypatch.setattr(
        ha_members,
        "_ha_person_entries",
        lambda: [
            ("person.alex", "Alex"),
            ("person.test", "Test"),
            ("person.sam", "Sam"),
        ],
    )

    assert ha_members.household_member_names([], ["person.alex", "sam"]) == ["Alex", "Sam"]
    assert ha_members.household_member_names([], ["alex", "person.sam"]) == ["Alex", "Sam"]


def test_owner_persons_filter_preserves_configured_fallbacks(monkeypatch) -> None:
    monkeypatch.setattr(
        ha_members,
        "_ha_person_entries",
        lambda: [
            ("person.alex", "Alex"),
            ("person.test", "Test"),
        ],
    )

    assert ha_members.household_member_names(["Alex", "Grandma"], ["person.alex"]) == [
        "Alex",
        "Grandma",
    ]


def test_empty_owner_persons_includes_all_discovered_ha_persons(monkeypatch) -> None:
    monkeypatch.setattr(
        ha_members,
        "_ha_person_entries",
        lambda: [("person.alex", "Alex"), ("person.test", "Test")],
    )

    assert ha_members.household_member_names([], []) == ["Alex", "Test"]


def test_empty_saved_owner_selection_excludes_ha_persons(monkeypatch) -> None:
    monkeypatch.setattr(
        ha_members,
        "_ha_person_entries",
        lambda: [("person.alex", "Alex"), ("person.test", "Test")],
    )

    assert ha_members.household_member_names(
        ["Fallback"], [], owner_persons_restrict=True
    ) == ["Fallback"]
