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
