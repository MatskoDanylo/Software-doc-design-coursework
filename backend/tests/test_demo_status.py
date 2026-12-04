import pytest

from app.core.db import SessionLocal
from app.seed import seed_demo_catalog
from app.tools.demo_status import main


def test_empty_catalog_asks_for_demo_seed(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 1
    assert "empty" in capsys.readouterr().out


def test_loaded_catalog_skips_demo_seed(capsys: pytest.CaptureFixture[str]) -> None:
    with SessionLocal() as session, session.begin():
        seed_demo_catalog(session)

    assert main([]) == 0
    assert "already has data" in capsys.readouterr().out
