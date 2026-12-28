import pytest
import yaml

from .resources import ROOT, TEST_TOKEN


@pytest.fixture
def settings():
    data = yaml.safe_load((ROOT / "config.example.yml").read_text())
    del data["port"]
    data["base_path"] = "/tools/drm"
    data["traefik-api"].update(enable=True, token=TEST_TOKEN)
    return data
