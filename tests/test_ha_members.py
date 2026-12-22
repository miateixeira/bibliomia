from app.services import ha_members


def test_household_member_names_merges_configured_and_ha(monkeypatch) -> None:
    monkeypatch.setattr(ha_members, "_ha_person_names", lambda: ["Mia", "Alex", "Zoe"])

    assert ha_members.household_member_names(["Mia", "Sam"]) == [
        "Mia",
        "Sam",
        "Alex",
        "Zoe",
    ]


def test_household_member_names_deduplicates_case_insensitively(monkeypatch) -> None:
    monkeypatch.setattr(ha_members, "_ha_person_names", lambda: ["mia", "ALEX"])

    assert ha_members.household_member_names(["Mia"]) == ["Mia", "ALEX"]


def test_household_member_names_without_ha_returns_configured(monkeypatch) -> None:
    monkeypatch.setattr(ha_members, "_ha_person_names", lambda: [])

    assert ha_members.household_member_names(["Mia", "Alex"]) == ["Mia", "Alex"]
