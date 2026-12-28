import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest
import yaml
from app.runtime.traefik import origin

from ..resources import ROOT, TEST_TOKEN


@pytest.fixture(autouse=True)
def isolate_database(settings, engine, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(ROOT / "backend"))
    if engine.dialect.name != "sqlite":
        settings["database"].update(
            name=engine.url.database,
            host=engine.url.host,
            port=engine.url.port,
            username=engine.url.username,
            password=engine.url.password,
        )


def cli(settings, tmp_path):
    path = tmp_path / "config.yml"
    path.touch(mode=0o600)
    path.write_text(yaml.safe_dump(settings))
    if not os.getenv("REVISION_DB_TEST_CONFIG"):
        return [sys.executable, "-m", "tests.browser_server", "--config", str(path)]
    binary = os.getenv("DRM_TEST_BINARY")
    runner = [binary] if binary else [sys.executable, str(ROOT / "backend/run.py")]
    return runner + ["serve", "--config", str(path)]


@contextmanager
def running(cmd, logfile, pattern=r"Serving on (http://\S+)", **options):
    with logfile.open("w") as out, subprocess.Popen(cmd, stdout=out, stderr=out, **options) as proc:
        try:
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline and proc.poll() is None:
                match = re.search(pattern, logfile.read_text())
                if match:
                    yield match[1]
                    return
                time.sleep(0.05)
            pytest.fail(logfile.read_text())
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)


@pytest.fixture
def receiver(settings):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_PUT(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers["Authorization"], body))
            self.send_response(self.server.status)
            self.end_headers()

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.status = 201
        settings["traefik-api"]["url"] = f"http://127.0.0.1:{server.server_port}/manage/"
        thread = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        thread.start()
        try:
            yield requests, server
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("enable", [False, True])
def test_allocated_port(tmp_path, settings, receiver, enable):
    requests, _ = receiver
    settings["traefik-api"]["enable"] = enable
    logfile = tmp_path / "server.log"
    with running(cli(settings, tmp_path), logfile) as url:
        address = urlsplit(url)
        assert address.port and address.path == "/tools/drm/"
        assert httpx.get(url + "api/health", trust_env=False).json()["workspace"] == "revisions"
        catalog = httpx.get(url + "api/v1/nodes", trust_env=False).json()
        assert catalog["nodes"] == []
        assert [t["name"] for t in catalog["tools"]] == [t["name"] for t in settings["eda_tools"]]
        assert httpx.get(url + "api/nodes", trust_env=False).status_code == 404
        expected = {
            "pathPrefix": "/tools/drm",
            "stripPrefix": False,
            "probePath": "/tools/drm/",
            "upstreams": [origin("127.0.0.1", address.port)],
        }
        assert requests == (
            [("/manage/v1/routes/drm-revision", "Bearer " + TEST_TOKEN, expected)] if enable else []
        )
        with socket.socket() as duplicate:
            with pytest.raises(OSError):
                duplicate.bind(("127.0.0.1", address.port))
    assert TEST_TOKEN not in logfile.read_text()
    assert TEST_TOKEN not in (tmp_path / "logs/drm.log").read_text()


def test_fixed_port_busy_never_registers(tmp_path, settings, receiver):
    requests, _ = receiver
    with socket.create_server(("127.0.0.1", 0)) as busy:
        settings["port"] = busy.getsockname()[1]
        result = subprocess.run(cli(settings, tmp_path), capture_output=True, text=True, timeout=8)
    assert result.returncode != 0 and not requests and str(settings["port"]) in result.stderr


def test_conflict_closes_socket_and_hides_token(tmp_path, settings, receiver):
    requests, server = receiver
    server.status = 409
    result = subprocess.run(cli(settings, tmp_path), capture_output=True, text=True, timeout=8)
    assert result.returncode != 0 and "HTTP 409" in result.stderr
    assert "Serving on" not in result.stderr and TEST_TOKEN not in result.stderr
    port = urlsplit(requests[0][2]["upstreams"][0]).port
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))


def test_fixed_port_override_and_root(tmp_path, settings, receiver):
    requests, server = receiver
    server.status = 200
    settings.update(host="0.0.0.0", base_path="")
    settings["traefik-api"].update(name="drm-qa", upstream_host="127.0.0.1")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        settings["port"] = sock.getsockname()[1]
    with running(cli(settings, tmp_path), tmp_path / "server.log") as url:
        assert url == origin("0.0.0.0", settings["port"]) + "/"
        path, _, body = requests[0]
        assert path == "/manage/v1/routes/drm-qa"
        assert body == dict(
            pathPrefix="/",
            stripPrefix=False,
            probePath="/",
            upstreams=[origin("127.0.0.1", settings["port"])],
        )


def test_reference_route_api(tmp_path, settings):
    directory = os.getenv("DRM_TEST_ROUTE_API")
    if not directory:
        pytest.skip("Set DRM_TEST_ROUTE_API to the Traefik-API checkout")
    root = Path(directory).resolve()
    routes = tmp_path / "routes"
    env = dict(
        os.environ,
        PYTHONPATH=str(root),
        PYTHONDONTWRITEBYTECODE="1",
        API_TOKEN=TEST_TOKEN,
        TRAEFIK_CONFIG_DIR=str(routes),
        TRAEFIK_CONFIG_FORMAT="yaml",
        ALLOWED_UPSTREAM_HOSTS="127.0.0.1",
        PROBE_ATTEMPTS="1",
    )
    cmd = [
        str(root / "venv/bin/python"),
        "-m",
        "uvicorn",
        "route_api.main:create_app",
        "--factory",
        "--host",
        "127.0.0.1",
        "--port",
        "0",
    ]
    with running(
        cmd, tmp_path / "api.log", r"Uvicorn running on (http://\S+)", env=env, cwd=tmp_path
    ) as api:
        settings["traefik-api"]["url"] = api

        def upstream():
            doc = yaml.safe_load((routes / "drm-revision.yml").read_text())
            return doc["http"]["services"]["drm-revision"]["loadBalancer"]["servers"][0]["url"]

        with running(cli(settings, tmp_path), tmp_path / "first.log") as url:
            assert upstream() + "/tools/drm/" == url
            conflict = subprocess.run(
                cli(settings, tmp_path), capture_output=True, text=True, timeout=10
            )
            assert conflict.returncode != 0 and "HTTP 409" in conflict.stderr
            assert upstream() + "/tools/drm/" == url
        settings["port"] = urlsplit(url).port
        with running(cli(settings, tmp_path), tmp_path / "restart.log") as restarted:
            assert restarted == url
        del settings["port"]
        with running(cli(settings, tmp_path), tmp_path / "new.log") as changed:
            assert upstream() + "/tools/drm/" == changed


def test_cli_streams_json_into_one_revision(tmp_path, settings):
    settings["traefik-api"]["enable"] = False
    report = tmp_path / "Large.json"
    with report.open("wb") as handle:
        handle.write(b'{"schema_version":1,"report":"A_vs_B.CPreport","rules":[')
        same = b'{"name":"Skip","rule_type":"SAME","description":{"old":"' + b"x" * 2000 + b'"}},'
        for _ in range(8500):
            handle.write(same)
        handle.write(b'{"name":"N","rule_type":"New","description":{"new":"new"}}]}')
    assert report.stat().st_size > 16 * 1024 * 1024
    with running(cli(settings, tmp_path), tmp_path / "server.log") as url:
        httpx.post(
            url + "api/v1/nodes",
            json={"code": "Alpha", "order": 1, "tools": {"1": True, "2": False}},
            trust_env=False,
        ).raise_for_status()
        command = [
            sys.executable,
            str(ROOT / "scripts/import_revision.py"),
            str(report),
            "--base",
            url,
            "--node",
            "Alpha",
            "--new",
            "Large",
            "--due",
            "Tool One=2026-12-25",
            "--due",
            "Tool Two=2026-12-28",
        ]
        result = json.loads(subprocess.check_output(command, timeout=45))
        assert not result["duplicate"]
        revision = url + "api/v1/revisions/" + result["revision_id"]
        with httpx.Client(trust_env=False, timeout=15) as client:
            info = client.get(revision).json()
            assert info["counts"] == {"new": 1}
            file_id = info["files"][0]["id"]
            assert client.get(revision + "/files/" + file_id).content == report.read_bytes()
