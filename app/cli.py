import argparse

from sqlalchemy import select

from app.db.session import SessionLocal
from app.db.models import Location


def seed_dev() -> None:
    with SessionLocal() as session:
        existing = session.scalar(select(Location).where(Location.code == "test-location"))
        if existing is not None:
            print("Test Location already exists.")
            return

        session.add(Location(name="Test Location", code="test-location", sort_order=0, active=True))
        session.commit()
        print("Created Test Location.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="bibliomia")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("seed-dev", help="Create development seed data.")
    args = parser.parse_args()

    if args.command == "seed-dev":
        seed_dev()
