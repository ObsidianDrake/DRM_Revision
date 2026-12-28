from unittest.mock import Mock

import pytest
from app.runtime import cli

from ..resources import ROOT


@pytest.mark.parametrize("target", [None, "other_workspace"])
def test_serve_uses_configured_database_and_workspace(monkeypatch, target):
    connect = Mock()
    serve = Mock()
    monkeypatch.setattr(cli, "connect", connect)
    monkeypatch.setattr(cli, "setup_logging", Mock())
    monkeypatch.setattr(cli, "serve", serve)
    args = ["serve", "--config", str(ROOT / "config.example.yml")]
    if target:
        args.extend(["--target-db", target])
    cli.main(args)
    assert connect.call_args.args[0].name == (target or "drm_revision_workspace")
    serve.assert_called_once()
    assert serve.call_args.args[1] is connect.return_value
    connect.return_value.dispose.assert_called_once()


@pytest.mark.parametrize("command", ["legacy-import", "legacy-verify"])
def test_rehearsal_must_use_a_separate_database(monkeypatch, command):
    monkeypatch.setattr(cli, "connect", lambda db: pytest.fail("Unexpected DB access"))
    with pytest.raises(SystemExit) as result:
        cli.main(
            [
                command,
                "--config",
                str(ROOT / "config.example.yml"),
                "--target-db",
                "DRM_REVISION_WORKSPACE",
                "--source",
                "snapshot.sqlite",
            ]
        )
    assert result.value.code == 2
