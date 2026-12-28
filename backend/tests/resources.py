from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIFF = ROOT / "samples/DRM.Diff.CPreport"
TEST_TOKEN = "isolated-test-token"


def populate_test_workspace(engine, config):
    """Synthetic UI fixtures for isolated tests only."""
    from app.revisions.catalog import configure, prepare_workspace
    from sqlalchemy.orm import Session

    prepare_workspace(engine, config.eda_tools)
    with Session(engine) as db, db.begin():
        for order, (code, choices) in enumerate(
            [
                ("Alpha", {"1": True, "2": True}),
                ("Beta", {"1": False, "2": False}),
                ("Gamma", {"1": True}),
                ("Delta", {"1": False}),
            ],
            1,
        ):
            configure(db, None, code, order, choices, None)
