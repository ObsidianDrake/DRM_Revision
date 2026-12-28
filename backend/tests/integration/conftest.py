import os

import pytest
from app.api.application import create_app
from app.core.config import load
from fastapi.testclient import TestClient

from ..resources import ROOT, populate_test_workspace
from ..scratch import scratch_database


@pytest.fixture
def engine(tmp_path):
    with scratch_database(tmp_path, os.getenv("REVISION_DB_TEST_CONFIG")) as db:
        yield db


@pytest.fixture
def api(engine):
    config = load(ROOT / "config.example.yml")
    populate_test_workspace(engine, config)
    config.base_path = "/drm"
    with TestClient(
        create_app(config, engine),
        base_url="http://testserver/drm/api/v1/",
        raise_server_exceptions=False,
    ) as client:
        yield client
