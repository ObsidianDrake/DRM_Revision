import pytest
from app.core.config import Config, load
from app.runtime.traefik import origin
from pydantic import ValidationError

from ..resources import ROOT


def test_settings(tmp_path):
    path = tmp_path / "config.yml"
    path.write_text(
        (ROOT / "config.example.yml").read_text().replace('base_path: ""', 'base_path: "/a/b"')
    )
    cfg = load(path)
    assert (
        cfg.database.port == 3306 and cfg.log_dir == tmp_path / "logs" and cfg.base_path == "/a/b"
    )
    path.write_text(path.read_text().replace("/a/b", "/a/../b"))
    with pytest.raises(ValidationError):
        load(path)


@pytest.mark.parametrize(
    "invalid",
    [
        {"enable": "false"},
        {"token": " "},
        {"token": "a\nb"},
        {"url": "ftp://proxy"},
        {"url": "https://user:password@proxy"},
        {"name": "BAD_NAME"},
        {"upstream_host": "::"},
    ],
)
def test_route_validation(settings, invalid):
    settings["traefik-api"].update(invalid)
    with pytest.raises(ValidationError):
        Config.model_validate(settings)


def test_optional_traefik_and_auto_port(settings):
    del settings["traefik-api"]
    settings["port"] = None
    cfg = Config.model_validate(settings)
    assert not cfg.traefik_api.enable and cfg.port is None
    assert origin("::1", 1234) == "http://[::1]:1234"
    for port in (True, 0, 65536):
        with pytest.raises(ValidationError):
            Config.model_validate(dict(settings, port=port))


@pytest.mark.parametrize(
    "tools",
    [
        [],
        [{"code": "a", "name": "  "}],
        [{"code": "invalid code", "name": "Example"}],
        [{"code": "sample", "name": "One"}, {"code": "SAMPLE", "name": "Other"}],
        [{"code": "one", "name": "Same"}, {"code": "two", "name": " same "}],
    ],
)
def test_invalid_eda_tools(settings, tools):
    settings.pop("legacy_tool_code")
    with pytest.raises(ValidationError):
        Config.model_validate(dict(settings, eda_tools=tools))


def test_eda_tools_require_explicit_configuration(settings):
    settings.pop("eda_tools")
    with pytest.raises(ValidationError):
        Config.model_validate(settings)
    settings["eda_tools"] = [{"code": "example", "name": "  測試工具  "}]
    settings.pop("legacy_tool_code")
    assert Config.model_validate(settings).eda_tools[0].name == "測試工具"
