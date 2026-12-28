import http.client
import json
import logging
from urllib.parse import urlsplit

from app.core.config import Config
from app.core.errors import StartupError

log = logging.getLogger(__name__)


def origin(host: str, port: int) -> str:
    address = f"[{host}]" if ":" in host else host
    return f"http://{address}:{port}"


def register_route(config: Config, port: int):
    api = config.traefik_api
    endpoint = urlsplit(api.url)
    upstream = origin(api.upstream_host or config.host, port)
    body = {
        "pathPrefix": config.base_path or "/",
        "stripPrefix": False,
        "upstreams": [upstream],
        "probePath": config.base_path + "/",
    }
    client = (
        http.client.HTTPSConnection if endpoint.scheme == "https" else http.client.HTTPConnection
    )
    connection = client(endpoint.hostname, endpoint.port, timeout=30)
    try:
        connection.request(
            "PUT",
            f"{endpoint.path}/v1/routes/{api.name}",
            body=json.dumps(body),
            headers={
                "Authorization": "Bearer " + api.token.get_secret_value(),
                "Content-Type": "application/json",
            },
        )
        with connection.getresponse() as response:
            if not 200 <= response.status < 300:
                raise StartupError(f"Traefik-API 路由註冊失敗，HTTP {response.status}")
    except (OSError, http.client.HTTPException) as exc:
        raise StartupError(f"Traefik-API 路由註冊失敗，{type(exc).__name__}") from None
    finally:
        connection.close()
    log.info("Registered Traefik route %s (%s) to %s", api.name, body["pathPrefix"], upstream)
