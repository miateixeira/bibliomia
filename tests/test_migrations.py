from collections.abc import Generator
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from alembic import command
from app.core.settings import get_settings
from app.db.base import Base
from app.db.models import Book, Borrower, Copy, Loan, Location

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def alembic_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[tuple[str, Config]]:
    database_url = f"sqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setenv("BIBLIOMIA_DATABASE_URL", database_url)
    get_settings.cache_clear()

    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    try:
        yield database_url, config
    finally:
        get_settings.cache_clear()


def _current_revision(engine) -> str:
    with engine.connect() as connection:
        return connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()


def test_fresh_database_upgrades_to_head_and_matches_metadata(
    alembic_config: tuple[str, Config],
) -> None:
    database_url, config = alembic_config
    command.upgrade(config, "head")

    engine = create_engine(database_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert tables == set(Base.metadata.tables.keys()) | {"alembic_version"}

    for table_name, table in Base.metadata.tables.items():
        db_columns = {column["name"] for column in inspector.get_columns(table_name)}
        model_columns = {column.name for column in table.columns}
        assert db_columns == model_columns, table_name

    head = ScriptDirectory.from_config(config).get_current_head()
    assert _current_revision(engine) == head


def test_existing_database_upgrades_to_head_without_data_loss(
    alembic_config: tuple[str, Config],
) -> None:
    database_url, config = alembic_config
    command.upgrade(config, "20260920_0003")

    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO books (id, title, authors_json, genres_json, metadata_source) "
                "VALUES (1, :title, :authors, :genres, 'manual')"
            ),
            {
                "title": "The Left Hand of Darkness",
                "authors": '["Ursula K. Le Guin"]',
                "genres": '["Science Fiction"]',
            },
        )
        connection.execute(
            text("INSERT INTO locations (id, name, code) VALUES (1, 'Living Room', 'living-room')")
        )
        connection.execute(
            text(
                "INSERT INTO copies (id, book_id, owner_name, location_id, status) "
                "VALUES (1, 1, 'Mia', 1, 'checked_out')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO borrowers (id, display_name, email, active) "
                "VALUES (1, 'Alex', 'alex@example.com', 1)"
            )
        )
        connection.execute(text("INSERT INTO loans (id, copy_id, borrower_id) VALUES (1, 1, 1)"))

    command.upgrade(config, "head")

    head = ScriptDirectory.from_config(config).get_current_head()
    assert _current_revision(engine) == head
    assert "app_settings" in set(inspect(engine).get_table_names())

    with Session(engine) as session:
        book = session.get(Book, 1)
        assert book is not None
        assert book.title == "The Left Hand of Darkness"
        assert book.authors_json == ["Ursula K. Le Guin"]
        assert book.genres_json == ["Science Fiction"]
        assert book.reference_only is False
        assert book.series_name is None
        assert book.series_position is None

        location = session.get(Location, 1)
        assert location is not None
        assert location.name == "Living Room"

        copy = session.get(Copy, 1)
        assert copy is not None
        assert copy.owner_name == "Mia"
        assert copy.status == "checked_out"

        borrower = session.get(Borrower, 1)
        assert borrower is not None
        assert borrower.email == "alex@example.com"

        loan = session.get(Loan, 1)
        assert loan is not None
        assert loan.copy_id == 1
        assert loan.borrower_id == 1
        assert loan.returned_at is None
