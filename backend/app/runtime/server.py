import logging
import socket

import uvicorn

from app.api.application import create_app
from app.core.config import Config
from app.core.errors import StartupError
from app.revisions.catalog import prepare_workspace

from .traefik import origin, register_route

log = logging.getLogger(__name__)


def serve(config: Config, db):
    prepare_workspace(db, config.eda_tools)
    app = create_app(config, db)
    family = socket.AF_INET6 if ":" in config.host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        try:
            if config.port is not None:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((config.host, config.port or 0))
        except OSError as exc:
            raise StartupError(f"無法綁定 {config.host}:{config.port or 0}，{exc}") from None
        port = sock.getsockname()[1]
        config.port = port
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host=config.host,
                port=port,
                log_config=None,
                access_log=False,
                ws="none",
                loop="asyncio",
                http="h11",
                lifespan="on",
                workers=1,
            )
        )
        # The route API probes the previous upstream. A fixed-port restart
        # must reserve the port without answering that probe itself.
        if config.traefik_api.enable:
            register_route(config, port)
        sock.listen(server.config.backlog)
        log.info("Serving on %s%s/", origin(config.host, port), config.base_path)
        server.run(sockets=[sock])
        if not server.started:
            raise StartupError("Uvicorn 啟動失敗")
