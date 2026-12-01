import argparse
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models import Title


def catalog_has_titles(session: Session) -> bool:
    return bool(session.scalar(select(func.count()).select_from(Title)))


def main(argv: Sequence[str] | None = None) -> int:
    argparse.ArgumentParser(
        prog="python -m app.tools.demo_status",
        description="Exit with 0 if the catalog already has data (demo seed can be skipped), 1 if it is empty.",
    ).parse_args(argv)

    with SessionLocal() as session:
        loaded = catalog_has_titles(session)
    print("Catalog already has data" if loaded else "Catalog is empty")
    return 0 if loaded else 1


if __name__ == "__main__":
    raise SystemExit(main())
