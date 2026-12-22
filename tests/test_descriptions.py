from app.core.descriptions import DescriptionCandidate, choose_summary, score_description


def test_review_description_is_rejected() -> None:
    review = (
        "[Comment by Kim Stanley Robinson](https://www.theguardian.com/books): "
        "One of my favorite novels is The Left Hand of Darkness. For more than 40 years "
        "I've been recommending this book to people who want to try science fiction."
    )
    result = score_description(review)

    assert result.accepted is False
    assert "contains URL" in result.reasons
    assert "first-person/opinion" in result.reasons


def test_marketing_copy_is_rejected() -> None:
    marketing = (
        "Celebrating 75 years of one of the world's most treasured classics with an all new "
        "trade paperback edition. Repackaged with new cover art. 500,000 first printing."
    )
    result = score_description(marketing)

    assert result.accepted is False
    assert "edition/marketing copy" in result.reasons


def test_summary_description_is_accepted() -> None:
    summary = (
        "Bilbo Baggins is a hobbit who enjoys a comfortable, unambitious life. "
        "But his contentment is disturbed when the wizard Gandalf and a company of dwarves "
        "arrive on his doorstep to whisk him away on an adventure."
    )
    result = score_description(summary)

    assert result.accepted is True


def test_choose_summary_prefers_clean_summary_over_review_and_marketing() -> None:
    candidates = [
        DescriptionCandidate(text="I loved this book! See https://example.com/review", source="google_books"),
        DescriptionCandidate(
            text=(
                "Celebrating 75 years with an all new trade paperback edition. "
                "Repackaged with new cover art."
            ),
            source="open_library",
        ),
        DescriptionCandidate(
            text=(
                "A young hobbit is swept into a quest to reclaim a treasure guarded by a dragon. "
                "He encounters trolls, goblins, and a strange creature named Gollum along the way."
            ),
            source="open_library",
            label="Open Library edition",
        ),
    ]

    summary, chosen = choose_summary(candidates)

    assert summary is not None
    assert "young hobbit" in summary
    assert chosen is not None
    assert chosen.label == "Open Library edition"


def test_choose_summary_returns_none_when_only_reviews_available() -> None:
    candidates = [
        DescriptionCandidate(
            text="I really enjoyed this book and recommend it to anyone who loves a good story.",
            source="google_books",
        )
    ]

    summary, chosen = choose_summary(candidates)

    assert summary is None
    assert chosen is None

def test_things_fall_apart_edition_description_is_accepted() -> None:
    edition = (
        "Things Fall Apart is the first of three novels in Chinua Achebe’s critically acclaimed "
        "African Trilogy. It is a classic narrative about Africa’s cataclysmic encounter with "
        "Europe as it establishes a colonial presence on the continent. Told through the "
        "fictional experiences of Okonkwo, a wealthy and fearless Igbo warrior of Umuofia in "
        "the late 1800s, Things Fall Apart explores one man’s futile resistance to the devaluing "
        "of his Igbo traditions by British political andreligious forces and his despair as his "
        "community capitulates to the powerful new order.\r\n\r\n"
        "With more than 20 million copies sold and translated into fifty-seven languages, "
        "Things Fall Apart provides one of the most illuminating and permanent monuments to "
        "African experience. Achebe does not only capture life in a pre-colonial African "
        "village, he conveys the tragedy of the loss of that world while broadening our "
        "understanding of our contemporary realities. --back cover"
    )
    result = score_description(edition)

    assert result.accepted is True
    assert result.reasons == ()


def test_contained_in_catalog_section_is_stripped_before_scoring() -> None:
    work = (
        "Things Fall Apart is the debut novel by Nigerian author Chinua Achebe, first published "
        "in 1958. It depicts pre-colonial life in the southeastern part of Nigeria and the "
        "arrival of Europeans during the late 19th century. The novel follows the life of "
        "Okonkwo, an Igbo man and local wrestling champion in Umuofia.\n\n"
        "----------\n"
        "Contained in:\n"
        "[African Trilogy](https://openlibrary.org/works/OL891766W)"
    )
    result = score_description(work)

    assert result.accepted is True
    assert "contains URL" not in result.reasons
    summary, _ = choose_summary([DescriptionCandidate(text=work, source="open_library")])
    assert summary is not None
    assert "Contained in" not in summary
    assert "openlibrary.org" not in summary


def test_critically_acclaimed_and_copies_sold_do_not_cause_rejection() -> None:
    summary = (
        "This critically acclaimed novel follows a young warrior in a changing village. "
        "It has sold more than 20 million copies and is widely studied in schools."
    )
    result = score_description(summary)

    assert result.accepted is True


def test_summary_keeps_full_length_by_default() -> None:
    text = "First sentence. Second sentence. Third sentence. Fourth sentence. Fifth sentence. Sixth sentence."
    summary, _ = choose_summary([DescriptionCandidate(text=text, source="manual")])

    assert summary == text


def test_summary_truncates_only_with_explicit_limit() -> None:
    text = "First sentence. Second sentence. Third sentence. Fourth sentence. Fifth sentence. Sixth sentence."
    summary, _ = choose_summary([DescriptionCandidate(text=text, source="manual")], max_sentences=5)

    assert summary == "First sentence. Second sentence. Third sentence. Fourth sentence. Fifth sentence."


def test_diacritics_are_preserved_and_normalized() -> None:
    import unicodedata

    decomposed = unicodedata.normalize("NFD", "Zélie Adebola remembers the night the magic disappeared. She must fight to restore it.")
    summary, _ = choose_summary([DescriptionCandidate(text=decomposed, source="google_books")])

    assert summary is not None
    assert "Zélie" in summary
    assert summary == unicodedata.normalize("NFC", summary)
    assert "Zl'ie" not in summary


def test_mojibake_diacritics_are_repaired() -> None:
    mojibake = "ZÃ©lie Adebola remembers the night the magic disappeared. She must fight to restore it."
    summary, _ = choose_summary([DescriptionCandidate(text=mojibake, source="open_library")])

    assert summary is not None
    assert summary.startswith("Zélie Adebola")
