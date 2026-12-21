"""Application configuration.

Loads defaults from data/config/app.example.yaml and overlays
data/config/app.local.yaml when present. Config files live under data/ together
with the database so the whole data/ folder is the single swappable unit of
user state (backup / restore / migrate = copy one folder). All paths are
resolved relative to the project root, independent of the code.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)


# ---------------------------------------------------------------------------
# Project root discovery
# ---------------------------------------------------------------------------
def find_project_root() -> Path:
    """Locate the project root (the directory containing backend/ and data/).

    Walk upwards from this file; fall back to the current working directory.
    """
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "data").is_dir() or (parent / "backend" / "app").is_dir():
            return parent
    return Path.cwd()


PROJECT_ROOT = find_project_root()
DATA_DIR = PROJECT_ROOT / "data"
# Config lives inside data/ so DB + config can be swapped as one folder.
CONFIG_DIR = DATA_DIR / "config"
DEFAULTS_FILE = CONFIG_DIR / "app.example.yaml"
LOCAL_FILE = CONFIG_DIR / "app.local.yaml"

# Ensure the swappable config directory exists on fresh installs. Creating it
# here (rather than only in app.main) also covers CLI tools such as Alembic.
CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        loaded = yaml.safe_load(fh) or {}
    if not isinstance(loaded, dict):
        raise ValueError(f"配置文件格式错误（顶层必须是对象）: {path}")
    return loaded


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


# ---------------------------------------------------------------------------
# Typed config sections
# ---------------------------------------------------------------------------
class AppConfig(BaseModel):
    name: str = "NavNext"
    debug: bool = False
    secret_key: str = "CHANGE_ME_TO_A_LONG_RANDOM_STRING"


class DatabaseConfig(BaseModel):
    path: str = "data/navnext.db"

    @property
    def resolved_path(self) -> Path:
        p = Path(self.path)
        return p if p.is_absolute() else PROJECT_ROOT / p


class AuthConfig(BaseModel):
    session_cookie_name: str = "navnext_session"
    session_max_age: int = 604800
    cookie_secure: bool = False


class SecurityConfig(BaseModel):
    password_hash_scheme: str = Field(default="argon2", pattern="^(argon2|bcrypt)$")


class ThemeConfig(BaseModel):
    active: str = "default"


class ServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000


DEFAULT_AI_PROMPT = (
    "你是一个网址导航站的编辑。请根据提供的网页信息，用简体中文写一句简介，"
    "客观介绍该网站的主要用途和内容。"
    "严格限制在 20 个汉字以内（1~20 字），只输出一句话，不要解释、不要编号、不要结尾标点，"
    "不要包含 HTML 标签、代码、网址或营销套话，直接输出简介正文。"
)

DEFAULT_AUTO_TAG_PROMPT = (
    "你是一个网址导航站的标签整理助手。请根据提供的网页信息，为该网站生成 2~5 个简短的中文标签，"
    "每个标签 2~6 个字，优先使用概括网站主题、用途或类型的通用词。"
    "只输出标签名称，用中文逗号分隔，不要编号、不要解释、不要 # 号。"
)


class AIConfig(BaseModel):
    enabled: bool = False
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4o-mini"
    prompt: str = DEFAULT_AI_PROMPT
    timeout: float = 20.0


class YamlSettingsSource(PydanticBaseSettingsSource):
    """Settings source reading merged defaults + local YAML files.

    Registered at the lowest priority so that environment variables override
    YAML values (init kwargs are intentionally NOT used, as they take highest
    priority in pydantic-settings).
    """

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        return _deep_merge(_load_yaml(DEFAULTS_FILE), _load_yaml(LOCAL_FILE))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NAVNEXT_", env_nested_delimiter="__")

    app: AppConfig = AppConfig()
    database: DatabaseConfig = DatabaseConfig()
    auth: AuthConfig = AuthConfig()
    security: SecurityConfig = SecurityConfig()
    theme: ThemeConfig = ThemeConfig()
    server: ServerConfig = ServerConfig()
    ai: AIConfig = AIConfig()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Priority (high -> low): init > env > dotenv > secrets > YAML.
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
            YamlSettingsSource(settings_cls),
        )

    @property
    def database_path(self) -> Path:
        return self.database.resolved_path

    @property
    def fts_db_path(self) -> Path:
        return self.database_path


@lru_cache
def get_settings() -> Settings:
    """Build settings from defaults + local YAML + environment variables.

    Precedence: env vars (NAVNEXT_*) > data/config/app.local.yaml > app.example.yaml.
    """
    return Settings()


settings = get_settings()
