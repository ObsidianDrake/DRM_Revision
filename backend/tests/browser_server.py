"""Isolated service for Playwright and local routing tests."""

import argparse
import os
import signal
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core.config import EDATool, load
from app.core.logging import setup_logging
from app.runtime.server import serve

from .resources import ROOT, populate_test_workspace
from .scratch import scratch_database


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    config = load(args.config or ROOT / "config.example.yml")
    local = None
    with TemporaryDirectory() as folder:
        if args.config is None:
            # Exercise multi-tool layouts only in the isolated browser test catalog.
            config.eda_tools.append(EDATool(code="tool_three", name="Tool Three"))
            local = os.getenv("REVISION_DB_TEST_CONFIG")
            if local:
                local = str(ROOT / local)
            config.log_dir = Path(folder)
            config.storage_dir = Path(folder)
            config.host = "127.0.0.1"
            config.base_path = "/qa/drm"
            config.port = 18927
            config.traefik_api.enable = False
        setup_logging(config)
        # Uvicorn re-raises its shutdown signal. Unwind the context manager
        # before exiting so Playwright can release its scratch database.
        signal.signal(signal.SIGINT, signal.default_int_handler)
        with scratch_database(Path(folder), local) as engine:
            if args.config is None:
                populate_test_workspace(engine, config)
            serve(config, engine)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
