import re
from ipaddress import ip_address
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, model_validator


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Database(Settings):
    host: str
    port: int = Field(ge=1, le=65535)
    name: str = Field(pattern=r"^[A-Za-z0-9_]{1,64}$")
    username: str
    password: SecretStr
    pool_size: int = Field(gt=0)
    max_overflow: int = Field(ge=0)
    pool_timeout: int = Field(gt=0)
    pool_recycle: int = Field(gt=0)


class TraefikAPI(Settings):
    enable: StrictBool = False
    url: str = ""
    token: SecretStr = SecretStr("")
    name: str = Field(default="drm-revision", pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")
    upstream_host: str = ""

    @model_validator(mode="after")
    def validate_endpoint(self):
        if not self.enable:
            return self
        self.url = self.url.strip().rstrip("/")
        endpoint = urlsplit(self.url)
        if (
            endpoint.scheme not in ("http", "https")
            or not endpoint.hostname
            or endpoint.username is not None
            or endpoint.port == 0
            or any(c in self.url for c in ("?", "#", "\\"))
            or not self.url.isascii()
            or not self.url.isprintable()
            or " " in self.url
        ):
            raise ValueError("traefik-api.url 必須是 HTTP(S) 管理 API 的基底網址")
        token = self.token.get_secret_value().strip()
        if not token or not token.isascii() or not token.isprintable():
            raise ValueError("啟用 Traefik 時須設定有效的 traefik-api.token")
        self.token = SecretStr(token)
        return self


class EDATool(Settings):
    model_config = ConfigDict(str_strip_whitespace=True)
    code: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    name: str = Field(min_length=1, max_length=128, pattern=r"^[^\x00-\x1f\x7f]+$")


class Config(Settings):
    host: str = Field(min_length=1)
    port: Optional[int] = Field(default=None, strict=True, ge=1, le=65535)
    traefik_api: TraefikAPI = Field(default_factory=TraefikAPI, alias="traefik-api")
    base_path: str = Field(pattern=r"^(/[A-Za-z0-9_-]+)*$")
    upload_limit_bytes: Optional[int] = Field(default=None, ge=0, strict=True)
    storage_dir: Path
    log_dir: Path
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"]
    database: Database
    eda_tools: list[EDATool] = Field(min_length=1)
    legacy_tool_code: Optional[str] = None
    legacy_node_aliases: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_tools(self):
        for attr in ("code", "name"):
            values = {getattr(tool, attr).casefold() for tool in self.eda_tools}
            if len(values) != len(self.eda_tools):
                raise ValueError(f"eda_tools 的 {attr} 不可重複")
        if self.legacy_tool_code is not None and self.legacy_tool_code not in {
            tool.code for tool in self.eda_tools
        }:
            raise ValueError("legacy_tool_code 必須對應已設定的 EDA 工具代碼")
        for alias, code in self.legacy_node_aliases.items():
            if code in self.legacy_node_aliases or any(
                not value or len(value) > 128 or value != value.strip() for value in (alias, code)
            ):
                raise ValueError("legacy_node_aliases 需直接對應有效的正式名稱")
        return self

    @model_validator(mode="after")
    def validate_upstream(self):
        if self.traefik_api.enable:
            address = self.traefik_api.upstream_host or self.host
            try:
                valid = not ip_address(address).is_unspecified
            except ValueError:
                valid = bool(re.fullmatch(r"[a-zA-Z0-9.-]+", address))
            if not valid:
                raise ValueError(
                    "請以 traefik-api.upstream_host 指定 Traefik 可連線的 IP 或主機名稱"
                )
        return self


def load(path: Path) -> Config:
    config = Config.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    config.log_dir = path.resolve().parent / config.log_dir
    config.storage_dir = path.resolve().parent / config.storage_dir
    return config
