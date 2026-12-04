"""Typed settings and the only reader of the process environment.

Imports are limited to ``recromancer.domain``, the standard library, ``pydantic`` and
``pydantic-settings`` (import-linter contract C3).
"""

import os
import types
import typing
from collections.abc import Mapping, MutableMapping
from pathlib import Path
from typing import Any, ClassVar, Literal
from urllib.parse import unquote, urlsplit

from pydantic import SecretStr, ValidationError, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from recromancer.domain.errors import ErrorCode, RecromancerError

ENV_PREFIX = "RECROMANCER_"
DEFAULT_DATABASE_URL = "postgresql://recromancer:recromancer@127.0.0.1:5432/recromancer"
ADMIN_TOKEN_PLACEHOLDER = "change-me-local-only"
MIN_ADMIN_TOKEN_LENGTH = 32
MIN_REDACTED_SECRET_LENGTH = 8
DEFAULT_POSTGRES_PORT = 5432
DEFAULT_EMBEDDING_MODEL_ID = "BAAI/bge-small-en-v1.5"
MAX_EMBEDDING_MODEL_ID_LENGTH = 200
DEFAULT_ANTHROPIC_MODEL_ID = "claude-sonnet-5-5"
DEFAULT_ANTHROPIC_BASE_URL = "https://api.anthropic.com"
MIN_TIMEOUT_SECONDS = 1.0
MAX_TIMEOUT_SECONDS = 120.0
MIN_MAX_TOKENS = 64
MAX_MAX_TOKENS = 4096
MIN_RETRIEVAL_K = 1
MAX_RETRIEVAL_K = 50
MIN_RETRIEVAL_LIST_SIZE = 1
MAX_RETRIEVAL_LIST_SIZE = 200
MIN_TRIGRAM_THRESHOLD = 0.0
MAX_TRIGRAM_THRESHOLD = 1.0

_NON_BLANK_ERROR = "value must not be blank"
_BOOL_INT_ERROR = "value must be an integer, not a boolean"
_RANGE_ERROR = "value is out of range"

_DATABASE_URL_SCHEMES = frozenset({"postgresql", "postgres"})
_DATABASE_URL_ERROR = "database_url must be a postgresql URL with a host"
_EMBEDDING_MODEL_ID_ERROR = (
    "embedding_model_id must be 1 to 200 characters with no whitespace"
)
_CACHE_DIR_ERROR = "embedding_cache_dir must be an absolute path"
_REDACTED = "***"


class ConfigError(RecromancerError):
    """Raised when configuration is invalid. Never contains a configuration value."""

    def __init__(self, message: str) -> None:
        super().__init__(ErrorCode.CONFIG_INVALID, message)


def _describe_type(annotation: Any) -> str:
    """Return a human-readable expected type for a field annotation."""
    origin = typing.get_origin(annotation)
    if origin is Literal:
        return "one of " + ", ".join(str(a) for a in typing.get_args(annotation))
    if origin is typing.Union or origin is types.UnionType:
        parts = [a for a in typing.get_args(annotation) if a is not type(None)]
        return " or ".join(_describe_type(a) for a in parts)
    if annotation is SecretStr:
        return "secret string"
    if isinstance(annotation, type):
        return annotation.__name__
    return str(annotation)


def _env_name(field: str) -> str:
    return ENV_PREFIX + field.upper()


def _truncate(message: str) -> str:
    limit = RecromancerError.MAX_MESSAGE_LENGTH
    return message if len(message) <= limit else message[: limit - 3] + "..."


class Settings(BaseSettings):
    """Application settings. Load with :meth:`from_env`, not by direct construction."""

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        case_sensitive=False,
        extra="forbid",
        hide_input_in_errors=True,
        frozen=True,
    )

    production: bool = False
    demo_mode: bool = True
    database_url: SecretStr = SecretStr(DEFAULT_DATABASE_URL)
    admin_token: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    embedding_model_id: str = DEFAULT_EMBEDDING_MODEL_ID
    embedding_cache_dir: Path | None = None
    embedding_offline: bool = False
    anthropic_model_id: str = DEFAULT_ANTHROPIC_MODEL_ID
    anthropic_base_url: str = DEFAULT_ANTHROPIC_BASE_URL
    anthropic_timeout_seconds: float = 30.0
    anthropic_max_tokens: int = 1024
    chat_bundle_id: str = "ledgerline"
    retrieval_k: int = 8
    similarity_floor: float = 0.60
    retrieval_mode: Literal["vector", "hybrid"] = "hybrid"
    retrieval_list_size: int = 20
    trigram_threshold: float = 0.3

    _SECRET_FIELDS: ClassVar[tuple[str, ...]] = (
        "database_url",
        "admin_token",
        "anthropic_api_key",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Only explicit init values: the process environment is read in from_env.
        return (init_settings,)

    @field_validator("admin_token", "anthropic_api_key", mode="before")
    @classmethod
    def _blank_secret_is_unset(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("embedding_model_id", mode="after")
    @classmethod
    def _check_embedding_model_id(cls, value: str) -> str:
        if not 1 <= len(value) <= MAX_EMBEDDING_MODEL_ID_LENGTH or any(
            ch.isspace() for ch in value
        ):
            raise ValueError(_EMBEDDING_MODEL_ID_ERROR)
        return value

    @field_validator(
        "anthropic_model_id",
        "anthropic_base_url",
        "chat_bundle_id",
        mode="after",
    )
    @classmethod
    def _check_non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError(_NON_BLANK_ERROR)
        return value

    @field_validator(
        "anthropic_max_tokens", "retrieval_k", "retrieval_list_size", mode="before"
    )
    @classmethod
    def _reject_bool_int(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError(_BOOL_INT_ERROR)
        return value

    @field_validator("anthropic_max_tokens", mode="after")
    @classmethod
    def _check_max_tokens(cls, value: int) -> int:
        if not MIN_MAX_TOKENS <= value <= MAX_MAX_TOKENS:
            raise ValueError(_RANGE_ERROR)
        return value

    @field_validator("retrieval_k", mode="after")
    @classmethod
    def _check_retrieval_k(cls, value: int) -> int:
        if not MIN_RETRIEVAL_K <= value <= MAX_RETRIEVAL_K:
            raise ValueError(_RANGE_ERROR)
        return value

    @field_validator("retrieval_list_size", mode="after")
    @classmethod
    def _check_retrieval_list_size(cls, value: int) -> int:
        if not MIN_RETRIEVAL_LIST_SIZE <= value <= MAX_RETRIEVAL_LIST_SIZE:
            raise ValueError(_RANGE_ERROR)
        return value

    @field_validator("trigram_threshold", mode="after")
    @classmethod
    def _check_trigram_threshold(cls, value: float) -> float:
        # Chained comparison is False for NaN, so non-finite values are rejected.
        if not MIN_TRIGRAM_THRESHOLD <= value <= MAX_TRIGRAM_THRESHOLD:
            raise ValueError(_RANGE_ERROR)
        return value

    @field_validator("anthropic_timeout_seconds", mode="after")
    @classmethod
    def _check_timeout(cls, value: float) -> float:
        # Chained comparison is False for NaN, so non-finite values are rejected.
        if not MIN_TIMEOUT_SECONDS <= value <= MAX_TIMEOUT_SECONDS:
            raise ValueError(_RANGE_ERROR)
        return value

    @field_validator("similarity_floor", mode="after")
    @classmethod
    def _check_similarity_floor(cls, value: float) -> float:
        if not -1.0 <= value <= 1.0:
            raise ValueError(_RANGE_ERROR)
        return value

    @field_validator("embedding_cache_dir", mode="before")
    @classmethod
    def _blank_cache_dir_is_unset(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("embedding_cache_dir", mode="after")
    @classmethod
    def _check_cache_dir_absolute(cls, value: Path | None) -> Path | None:
        if value is not None and not value.is_absolute():
            raise ValueError(_CACHE_DIR_ERROR)
        return value

    @field_validator("database_url", mode="after")
    @classmethod
    def _check_database_url(cls, value: SecretStr) -> SecretStr:
        try:
            parts = urlsplit(value.get_secret_value())
            _ = parts.port
            valid = parts.scheme in _DATABASE_URL_SCHEMES and bool(parts.hostname)
        except ValueError:
            valid = False
        if not valid:
            raise ValueError(_DATABASE_URL_ERROR)
        return value

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        """Load settings from ``environ`` (default: a copy of the process environment).

        Variable names are matched case-insensitively by upper-casing them. If two
        names differ only by case, the one that is already upper-case wins; otherwise
        the first in sorted order wins.
        """
        source: Mapping[str, str] = (
            read_environment() if environ is None else dict(environ)
        )
        upper_to_value: dict[str, str] = {}
        for key in sorted(source):
            upper = key.upper()
            if not upper.startswith(ENV_PREFIX):
                continue
            if upper not in upper_to_value or key == upper:
                upper_to_value[upper] = source[key]

        known = {_env_name(name): name for name in cls.model_fields}
        unknown = sorted(name for name in upper_to_value if name not in known)
        kwargs: dict[str, Any] = {
            known[name]: value
            for name, value in upper_to_value.items()
            if name in known
        }

        invalid: list[str] = []
        settings: Settings | None = None
        try:
            settings = cls(**kwargs)
        except ValidationError as exc:
            seen: set[str] = set()
            for error in exc.errors(
                include_input=False, include_url=False, include_context=False
            ):
                loc = error["loc"]
                field = loc[0] if loc else None
                if not isinstance(field, str) or field in seen:
                    continue
                if field not in cls.model_fields:
                    continue
                seen.add(field)
                expected = _describe_type(cls.model_fields[field].annotation)
                invalid.append(f"{_env_name(field)} (expected {expected})")

        if unknown or invalid or settings is None:
            raise ConfigError(_format_error(unknown, invalid)) from None

        violations = settings._production_violations()
        if violations:
            raise ConfigError(
                _truncate(
                    "Invalid configuration. Production rules violated for: "
                    + ", ".join(_env_name(f) for f in violations)
                    + "."
                )
            ) from None
        return settings

    def _production_violations(self) -> list[str]:
        violations: list[str] = []
        if not self.production:
            return violations
        if (
            "database_url" not in self.model_fields_set
            or self.database_url.get_secret_value() == DEFAULT_DATABASE_URL
        ):
            violations.append("database_url")
        if not self.demo_mode:
            token = self.admin_token
            if (
                token is None
                or len(token.get_secret_value()) < MIN_ADMIN_TOKEN_LENGTH
                or token.get_secret_value() == ADMIN_TOKEN_PLACEHOLDER
            ):
                violations.append("admin_token")
        return violations

    def log_safe_summary(self) -> dict[str, Any]:
        """Every field, with secrets masked and ``database_url`` as ``host:port``."""
        summary: dict[str, Any] = {}
        for name in type(self).model_fields:
            value = getattr(self, name)
            if name == "database_url":
                summary[name] = self._host_port()
            elif isinstance(value, SecretStr) or name in self._SECRET_FIELDS:
                summary[name] = _REDACTED
            else:
                summary[name] = value
        return summary

    def _host_port(self) -> str:
        parts = urlsplit(self.database_url.get_secret_value())
        host = parts.hostname or ""
        if ":" in host:
            host = f"[{host}]"
        return f"{host}:{parts.port or DEFAULT_POSTGRES_PORT}"

    def secret_values(self) -> tuple[str, ...]:
        """Raw secret strings of at least 8 characters, to seed the log redactor."""
        values: list[str] = []
        for name in self._SECRET_FIELDS:
            secret = getattr(self, name)
            if secret is not None:
                raw = secret.get_secret_value()
                if len(raw) >= MIN_REDACTED_SECRET_LENGTH:
                    values.append(raw)
        return tuple(values)

    def redaction_values(self) -> tuple[str, ...]:
        """``secret_values()`` plus the database password, raw and percent-decoded.

        Driver messages often quote the password without the rest of the URL.
        """
        seed = list(self.secret_values())
        password = urlsplit(self.database_url.get_secret_value()).password
        if password:
            for form in (password, unquote(password)):
                if len(form) >= MIN_REDACTED_SECRET_LENGTH:
                    seed.append(form)
        return tuple(seed)


def _format_error(unknown: list[str], invalid: list[str]) -> str:
    parts = ["Invalid configuration."]
    if unknown:
        parts.append("Unknown variables: " + ", ".join(unknown) + ".")
    if invalid:
        parts.append("Invalid fields: " + ", ".join(invalid) + ".")
    return _truncate(" ".join(parts))


_PRODUCTION_VAR = ENV_PREFIX + "PRODUCTION"
_NOT_PRODUCTION = frozenset({"", "0", "false", "no", "off"})
_DOTENV_MARKER = ".env.example"
_DOTENV_NAME = ".env"
DOTENV_ENCODING_ERROR = (
    ".env must be UTF-8 text. Re-save it as UTF-8 (PowerShell `>` writes UTF-16)."
)


def read_environment() -> dict[str, str]:
    """Return a copy of the process environment."""
    return dict(os.environ)


def _find_repo_root(start: Path) -> Path | None:
    """First directory from ``start`` upward that contains ``.env.example``."""
    for directory in (start, *start.parents):
        if (directory / _DOTENV_MARKER).is_file():
            return directory
    return None


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _parse_dotenv(text: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for raw in text.split("\n"):
        line = raw.removesuffix("\r").strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key:
            pairs.append((key, _unquote(value.strip())))
    return pairs


def load_dotenv(
    *,
    environ: MutableMapping[str, str] | None = None,
    start: Path | None = None,
) -> Path | None:
    """Load the repo-root ``.env`` into ``environ`` (default: the process environment).

    Returns the path of the file that was read, or ``None`` when nothing was loaded:
    production mode (no file is opened), no ``.env.example`` in ``start`` or any parent,
    or no ``.env`` file next to it. These cases are not errors.

    Existing variables always win. Names are compared case-insensitively (Windows
    semantics) against a lower-cased snapshot of the target's names, so an existing
    ``recromancer_log_level`` blocks ``RECROMANCER_LOG_LEVEL`` from the file. The
    production flag is read only from the target and is ignored if present in the file.
    """
    target: MutableMapping[str, str] = os.environ if environ is None else environ
    existing = {name.lower() for name in target}

    flag = next(
        (target[name] for name in target if name.lower() == _PRODUCTION_VAR.lower()),
        "",
    )
    if flag.strip().lower() not in _NOT_PRODUCTION:
        return None

    root = _find_repo_root((start if start is not None else Path.cwd()).resolve())
    if root is None:
        return None
    env_file = root / _DOTENV_NAME
    if not env_file.is_file():
        return None

    try:
        text = env_file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise ConfigError(DOTENV_ENCODING_ERROR) from None

    for key, value in _parse_dotenv(text):
        folded = key.lower()
        if folded == _PRODUCTION_VAR.lower() or folded in existing:
            continue
        target.setdefault(key, value)
        existing.add(folded)
    return env_file
