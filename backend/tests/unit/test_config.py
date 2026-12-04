"""Unit tests for ``recromancer.config.Settings`` and ``ConfigError``.

Every case passes an explicit mapping to ``Settings.from_env``; the process
environment is never read or modified.
"""

from collections.abc import Mapping
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from recromancer import config
from recromancer.config import (
    ADMIN_TOKEN_PLACEHOLDER,
    DEFAULT_DATABASE_URL,
    ConfigError,
    Settings,
)
from recromancer.domain.errors import ErrorCode, RecromancerError

PROD_URL = "postgresql://app:pw@db.example.com:6543/app"


def _prod(**overrides: str) -> dict[str, str]:
    env = {
        "RECROMANCER_PRODUCTION": "true",
        "RECROMANCER_DEMO_MODE": "false",
        "RECROMANCER_DATABASE_URL": PROD_URL,
        "RECROMANCER_ADMIN_TOKEN": "t" * 32,
    }
    env.update(overrides)
    return env


def _error(env: Mapping[str, str]) -> ConfigError:
    with pytest.raises(ConfigError) as info:
        Settings.from_env(env)
    return info.value


# --- defaults, prefix, case ---------------------------------------------------


def test_defaults() -> None:
    s = Settings.from_env({})
    assert s.production is False
    assert s.demo_mode is True
    assert s.database_url.get_secret_value() == DEFAULT_DATABASE_URL
    assert s.admin_token is None
    assert s.anthropic_api_key is None
    assert s.log_level == "INFO"


def test_variables_without_prefix_are_ignored() -> None:
    env = {"PATH": "/bin", "OTHER_RECROMANCER_PRODUCTION": "true", "LOG_LEVEL": "bogus"}
    s = Settings.from_env(env)
    assert s.production is False
    assert s.log_level == "INFO"


def test_prefixed_values_are_loaded() -> None:
    s = Settings.from_env(
        {"RECROMANCER_LOG_LEVEL": "DEBUG", "RECROMANCER_DEMO_MODE": "false"}
    )
    assert s.log_level == "DEBUG"
    assert s.demo_mode is False


def test_names_are_case_insensitive() -> None:
    s = Settings.from_env(
        {"recromancer_log_level": "WARNING", "Recromancer_Demo_Mode": "false"}
    )
    assert s.log_level == "WARNING"
    assert s.demo_mode is False


def test_upper_case_key_wins_over_other_case_variant() -> None:
    env = {"recromancer_log_level": "DEBUG", "RECROMANCER_LOG_LEVEL": "ERROR"}
    assert Settings.from_env(env).log_level == "ERROR"


def test_case_variants_without_upper_case_pick_first_sorted() -> None:
    env = {"recromancer_log_level": "DEBUG", "Recromancer_Log_Level": "ERROR"}
    assert Settings.from_env(env).log_level == "ERROR"


# --- unknown and invalid ------------------------------------------------------


def test_unknown_variable_is_named_in_error() -> None:
    err = _error({"recromancer_foo": "x", "RECROMANCER_BAR": "y"})
    assert err.code is ErrorCode.CONFIG_INVALID
    assert isinstance(err, RecromancerError)
    assert err.message == (
        "Invalid configuration. Unknown variables: RECROMANCER_BAR, RECROMANCER_FOO."
    )


def test_invalid_field_names_expected_type_but_not_value() -> None:
    raw = "sekrit-value-xyz"
    err = _error({"RECROMANCER_DEMO_MODE": raw})
    assert err.message == (
        "Invalid configuration. Invalid fields: RECROMANCER_DEMO_MODE (expected bool)."
    )
    assert raw not in err.message


def test_log_level_literal_is_validated() -> None:
    raw = "loud-sekrit"
    err = _error({"RECROMANCER_LOG_LEVEL": raw})
    assert "RECROMANCER_LOG_LEVEL (expected one of DEBUG, INFO, WARNING, ERROR)" in (
        err.message
    )
    assert raw not in err.message


def test_unknown_and_invalid_are_reported_together() -> None:
    err = _error({"RECROMANCER_NOPE": "1", "RECROMANCER_PRODUCTION": "maybe"})
    assert "RECROMANCER_NOPE" in err.message
    assert "RECROMANCER_PRODUCTION (expected bool)" in err.message


def test_input_is_hidden_from_error_text_and_chain() -> None:
    raw = "sekrit-value-xyz"
    err = _error({"RECROMANCER_DEMO_MODE": raw})
    for text in (str(err), repr(err), err.message):
        assert raw not in text
    assert err.__cause__ is None
    assert err.__context__ is None
    assert err.__suppress_context__ is True


def test_production_error_has_no_cause_or_context() -> None:
    err = _error({"RECROMANCER_PRODUCTION": "true"})
    assert err.__cause__ is None
    assert err.__context__ is None


@pytest.mark.parametrize(
    "url",
    ["mysql://h/x", "postgresql:///db", "postgresql://h:notaport/db", "just-text"],
)
def test_invalid_database_url_names_field_only(url: str) -> None:
    err = _error({"RECROMANCER_DATABASE_URL": url})
    assert "RECROMANCER_DATABASE_URL" in err.message
    assert url not in err.message


def test_long_message_is_truncated_to_limit() -> None:
    env = {f"RECROMANCER_{'X' * 30}{i:03d}": "1" for i in range(40)}
    err = _error(env)
    assert len(err.message) == RecromancerError.MAX_MESSAGE_LENGTH
    assert err.message.endswith("...")


# --- production rules ---------------------------------------------------------


def test_valid_production_configuration() -> None:
    s = Settings.from_env(_prod())
    assert s.production is True
    assert s.demo_mode is False


@pytest.mark.parametrize("length", [31, 32])
def test_admin_token_length_boundary(length: int) -> None:
    env = _prod(RECROMANCER_ADMIN_TOKEN="a" * length)
    if length >= 32:
        assert Settings.from_env(env).admin_token is not None
        return
    err = _error(env)
    assert "RECROMANCER_ADMIN_TOKEN" in err.message
    assert "a" * length not in err.message
    assert str(length) not in err.message


def test_admin_token_missing_in_production() -> None:
    env = _prod()
    del env["RECROMANCER_ADMIN_TOKEN"]
    assert "RECROMANCER_ADMIN_TOKEN" in _error(env).message


def test_admin_token_placeholder_rejected_even_if_long_enough() -> None:
    assert len(ADMIN_TOKEN_PLACEHOLDER) < 32
    # Placeholder is shorter than the minimum, so it fails on either rule.
    err = _error(_prod(RECROMANCER_ADMIN_TOKEN=ADMIN_TOKEN_PLACEHOLDER))
    assert "RECROMANCER_ADMIN_TOKEN" in err.message
    assert ADMIN_TOKEN_PLACEHOLDER not in err.message


def test_admin_token_not_required_in_demo_mode() -> None:
    env = _prod(RECROMANCER_DEMO_MODE="true")
    del env["RECROMANCER_ADMIN_TOKEN"]
    s = Settings.from_env(env)
    assert s.admin_token is None


def test_production_with_demo_mode_and_explicit_url_is_valid() -> None:
    s = Settings.from_env(
        {
            "RECROMANCER_PRODUCTION": "true",
            "RECROMANCER_DEMO_MODE": "true",
            "RECROMANCER_DATABASE_URL": PROD_URL,
        }
    )
    assert s.production and s.demo_mode


def test_production_requires_database_url_set() -> None:
    env = _prod()
    del env["RECROMANCER_DATABASE_URL"]
    assert "RECROMANCER_DATABASE_URL" in _error(env).message


def test_production_rejects_default_database_url() -> None:
    err = _error(_prod(RECROMANCER_DATABASE_URL=DEFAULT_DATABASE_URL))
    assert "RECROMANCER_DATABASE_URL" in err.message
    assert DEFAULT_DATABASE_URL not in err.message


def test_non_production_may_use_default_url_and_no_token() -> None:
    s = Settings.from_env({"RECROMANCER_DEMO_MODE": "false"})
    assert s.admin_token is None


def test_multiple_violations_reported_in_one_error() -> None:
    err = _error({"RECROMANCER_PRODUCTION": "true", "RECROMANCER_DEMO_MODE": "false"})
    assert err.message == (
        "Invalid configuration. Production rules violated for: "
        "RECROMANCER_DATABASE_URL, RECROMANCER_ADMIN_TOKEN."
    )


# --- blank secrets ------------------------------------------------------------


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_blank_optional_secrets_are_none(blank: str) -> None:
    s = Settings.from_env(
        {
            "RECROMANCER_ADMIN_TOKEN": blank,
            "RECROMANCER_ANTHROPIC_API_KEY": blank,
        }
    )
    assert s.admin_token is None
    assert s.anthropic_api_key is None


@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_admin_token_fails_production_rule(blank: str) -> None:
    err = _error(_prod(RECROMANCER_ADMIN_TOKEN=blank))
    assert "RECROMANCER_ADMIN_TOKEN" in err.message


# --- summary and secrets ------------------------------------------------------


def test_log_safe_summary_defaults() -> None:
    summary = Settings.from_env({}).log_safe_summary()
    assert summary == {
        "production": False,
        "demo_mode": True,
        "database_url": "127.0.0.1:5432",
        "admin_token": "***",
        "anthropic_api_key": "***",
        "log_level": "INFO",
        "embedding_model_id": "BAAI/bge-small-en-v1.5",
        "embedding_cache_dir": None,
        "embedding_offline": False,
        "anthropic_model_id": "claude-sonnet-5-5",
        "anthropic_base_url": "https://api.anthropic.com",
        "anthropic_timeout_seconds": 30.0,
        "anthropic_max_tokens": 1024,
        "chat_bundle_id": "ledgerline",
        "retrieval_k": 8,
        "similarity_floor": 0.60,
        "retrieval_mode": "hybrid",
        "retrieval_list_size": 20,
        "trigram_threshold": 0.3,
    }


def test_log_safe_summary_masks_values_and_keeps_port() -> None:
    token = "t" * 40
    s = Settings.from_env(
        _prod(RECROMANCER_ADMIN_TOKEN=token, RECROMANCER_LOG_LEVEL="ERROR")
    )
    summary = s.log_safe_summary()
    assert summary["database_url"] == "db.example.com:6543"
    assert summary["admin_token"] == "***"
    assert summary["log_level"] == "ERROR"
    assert summary["production"] is True
    assert token not in repr(summary)
    assert "pw" not in repr(summary)


def test_log_safe_summary_defaults_port_and_brackets_ipv6() -> None:
    s = Settings.from_env(
        {"RECROMANCER_DATABASE_URL": "postgres://u:p@db.example.com/x"}
    )
    assert s.log_safe_summary()["database_url"] == "db.example.com:5432"
    s6 = Settings.from_env({"RECROMANCER_DATABASE_URL": "postgres://u:p@[::1]/x"})
    assert s6.log_safe_summary()["database_url"] == "[::1]:5432"


def test_secret_values_length_filter() -> None:
    short = "s" * 7
    boundary = "b" * 8
    s = Settings.from_env(
        {
            "RECROMANCER_ADMIN_TOKEN": short,
            "RECROMANCER_ANTHROPIC_API_KEY": boundary,
        }
    )
    values = s.secret_values()
    assert boundary in values
    assert short not in values
    assert DEFAULT_DATABASE_URL in values


def test_secret_values_skips_unset_secrets() -> None:
    assert Settings.from_env({}).secret_values() == (DEFAULT_DATABASE_URL,)


# --- immutability -------------------------------------------------------------


def test_settings_are_frozen() -> None:
    s = Settings.from_env({})
    with pytest.raises(ValidationError):
        setattr(s, "demo_mode", False)  # noqa: B010
    assert isinstance(s.database_url, SecretStr)


def test_placeholder_rejected_independently_of_length_rule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "MIN_ADMIN_TOKEN_LENGTH", 10)
    assert len(ADMIN_TOKEN_PLACEHOLDER) >= config.MIN_ADMIN_TOKEN_LENGTH
    err = _error(_prod(RECROMANCER_ADMIN_TOKEN=ADMIN_TOKEN_PLACEHOLDER))
    assert "RECROMANCER_ADMIN_TOKEN" in err.message
    assert ADMIN_TOKEN_PLACEHOLDER not in err.message


# --- embedding settings and redaction_values ------------------------------------

_MODEL_VAR = "RECROMANCER_EMBEDDING_MODEL_ID"
_CACHE_VAR = "RECROMANCER_EMBEDDING_CACHE_DIR"
_OFFLINE_VAR = "RECROMANCER_EMBEDDING_OFFLINE"


def test_embedding_defaults() -> None:
    s = Settings.from_env({})
    assert s.embedding_model_id == "BAAI/bge-small-en-v1.5"
    assert s.embedding_cache_dir is None
    assert s.embedding_offline is False


def test_embedding_values_are_loaded(tmp_path: Path) -> None:
    s = Settings.from_env(
        {
            _MODEL_VAR: "org/model-x",
            _CACHE_VAR: str(tmp_path),
            _OFFLINE_VAR: "true",
        }
    )
    assert s.embedding_model_id == "org/model-x"
    assert s.embedding_cache_dir == tmp_path
    assert s.embedding_offline is True


@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_cache_dir_is_none(blank: str) -> None:
    assert Settings.from_env({_CACHE_VAR: blank}).embedding_cache_dir is None


def test_relative_cache_dir_is_rejected() -> None:
    err = _error({_CACHE_VAR: "models/cache"})
    assert _CACHE_VAR in err.message
    assert "models/cache" not in err.message


@pytest.mark.parametrize("model_id", ["", "bad id", "a\tb", "x" * 201])
def test_invalid_model_id_is_rejected(model_id: str) -> None:
    err = _error({_MODEL_VAR: model_id})
    assert _MODEL_VAR in err.message


def test_model_id_length_boundary() -> None:
    assert Settings.from_env({_MODEL_VAR: "x" * 200}).embedding_model_id == "x" * 200
    assert Settings.from_env({_MODEL_VAR: "x"}).embedding_model_id == "x"


@pytest.mark.parametrize(("raw", "expected"), [("true", True), ("false", False)])
def test_embedding_offline_parsing(raw: str, expected: bool) -> None:
    assert Settings.from_env({_OFFLINE_VAR: raw}).embedding_offline is expected


def test_embedding_offline_rejects_garbage() -> None:
    assert _OFFLINE_VAR in _error({_OFFLINE_VAR: "maybe"}).message


def test_redaction_values_adds_database_password() -> None:
    password = "p%40ssw0rd-long"
    url = f"postgresql://app:{password}@db.example.com:5432/app"
    token = "t" * 40
    s = Settings.from_env(
        {"RECROMANCER_DATABASE_URL": url, "RECROMANCER_ADMIN_TOKEN": token}
    )
    values = s.redaction_values()
    assert values[: len(s.secret_values())] == s.secret_values()
    assert token in values
    assert url in values
    assert password in values
    assert "p@ssw0rd-long" in values


def test_redaction_values_skips_short_or_missing_password() -> None:
    short = Settings.from_env({"RECROMANCER_DATABASE_URL": "postgres://u:short@h/x"})
    assert short.redaction_values() == short.secret_values()
    none = Settings.from_env({"RECROMANCER_DATABASE_URL": "postgres://u@h/x"})
    assert none.redaction_values() == none.secret_values()


def test_every_setting_is_listed_in_env_example() -> None:
    text = (Path(__file__).resolve().parents[3] / ".env.example").read_text(
        encoding="utf-8"
    )
    names = {line.partition("=")[0] for line in text.splitlines()}
    for field in Settings.model_fields:
        assert f"RECROMANCER_{field.upper()}" in names
    assert "RECROMANCER_EMBEDDING_MODEL_ID=BAAI/bge-small-en-v1.5" in text.splitlines()


# --- grounded-chat settings ---------------------------------------------------

_SENTINEL = "sentinel-value-9x"


def test_chat_setting_defaults() -> None:
    s = Settings.from_env({})
    assert s.anthropic_model_id == "claude-sonnet-5-5"
    assert s.anthropic_base_url == "https://api.anthropic.com"
    assert s.anthropic_timeout_seconds == 30.0
    assert s.anthropic_max_tokens == 1024
    assert s.chat_bundle_id == "ledgerline"
    assert s.retrieval_k == 8
    assert s.similarity_floor == 0.60


@pytest.mark.parametrize(
    ("name", "value", "attr", "expected"),
    [
        ("ANTHROPIC_TIMEOUT_SECONDS", "1.0", "anthropic_timeout_seconds", 1.0),
        ("ANTHROPIC_TIMEOUT_SECONDS", "120.0", "anthropic_timeout_seconds", 120.0),
        ("ANTHROPIC_MAX_TOKENS", "64", "anthropic_max_tokens", 64),
        ("ANTHROPIC_MAX_TOKENS", "4096", "anthropic_max_tokens", 4096),
        ("RETRIEVAL_K", "1", "retrieval_k", 1),
        ("RETRIEVAL_K", "50", "retrieval_k", 50),
        ("SIMILARITY_FLOOR", "-1.0", "similarity_floor", -1.0),
        ("SIMILARITY_FLOOR", "1.0", "similarity_floor", 1.0),
        ("CHAT_BUNDLE_ID", "other", "chat_bundle_id", "other"),
        ("ANTHROPIC_MODEL_ID", "m-1", "anthropic_model_id", "m-1"),
        (
            "ANTHROPIC_BASE_URL",
            "http://127.0.0.1:9",
            "anthropic_base_url",
            "http://127.0.0.1:9",
        ),
    ],
)
def test_chat_setting_boundaries_accepted(
    name: str, value: str, attr: str, expected: object
) -> None:
    s = Settings.from_env({f"RECROMANCER_{name}": value})
    assert getattr(s, attr) == expected


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ANTHROPIC_TIMEOUT_SECONDS", "0.99"),
        ("ANTHROPIC_TIMEOUT_SECONDS", "120.01"),
        ("ANTHROPIC_TIMEOUT_SECONDS", "nan"),
        ("ANTHROPIC_TIMEOUT_SECONDS", "inf"),
        ("ANTHROPIC_MAX_TOKENS", "63"),
        ("ANTHROPIC_MAX_TOKENS", "4097"),
        ("ANTHROPIC_MAX_TOKENS", "true"),
        ("RETRIEVAL_K", "0"),
        ("RETRIEVAL_K", "51"),
        ("RETRIEVAL_K", "false"),
        ("SIMILARITY_FLOOR", "-1.01"),
        ("SIMILARITY_FLOOR", "1.01"),
        ("SIMILARITY_FLOOR", "nan"),
        ("SIMILARITY_FLOOR", "-inf"),
    ],
)
def test_chat_setting_out_of_range_rejected(name: str, value: str) -> None:
    err = _error({f"RECROMANCER_{name}": value})
    assert err.code is ErrorCode.CONFIG_INVALID
    assert f"RECROMANCER_{name}" in err.message


@pytest.mark.parametrize(
    "name",
    [
        "ANTHROPIC_MODEL_ID",
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_TIMEOUT_SECONDS",
        "ANTHROPIC_MAX_TOKENS",
        "CHAT_BUNDLE_ID",
        "RETRIEVAL_K",
        "SIMILARITY_FLOOR",
    ],
)
@pytest.mark.parametrize("blank", ["", "   "])
def test_chat_setting_blank_rejected_without_fallback(name: str, blank: str) -> None:
    err = _error({f"RECROMANCER_{name}": blank})
    assert f"RECROMANCER_{name}" in err.message


@pytest.mark.parametrize(
    "name",
    [
        "ANTHROPIC_TIMEOUT_SECONDS",
        "ANTHROPIC_MAX_TOKENS",
        "RETRIEVAL_K",
        "SIMILARITY_FLOOR",
    ],
)
def test_chat_setting_non_numeric_error_hides_value(name: str) -> None:
    err = _error({f"RECROMANCER_{name}": _SENTINEL})
    assert f"RECROMANCER_{name}" in err.message
    assert _SENTINEL not in err.message


def test_log_safe_summary_keeps_key_redacted_with_chat_fields() -> None:
    key = "sk-sentinel-key-123456"
    summary = Settings.from_env(
        {"RECROMANCER_ANTHROPIC_API_KEY": key, "RECROMANCER_RETRIEVAL_K": "5"}
    ).log_safe_summary()
    assert summary["anthropic_api_key"] == "***"
    assert summary["retrieval_k"] == 5
    assert key not in repr(summary)


# --- hybrid-retrieval settings ------------------------------------------------


def test_retrieval_setting_defaults() -> None:
    s = Settings.from_env({})
    assert s.retrieval_mode == "hybrid"
    assert s.retrieval_list_size == 20
    assert s.trigram_threshold == 0.3
    assert s.similarity_floor == 0.60


@pytest.mark.parametrize(
    ("name", "value", "attr", "expected"),
    [
        ("RETRIEVAL_MODE", "vector", "retrieval_mode", "vector"),
        ("RETRIEVAL_MODE", "hybrid", "retrieval_mode", "hybrid"),
        ("RETRIEVAL_LIST_SIZE", "1", "retrieval_list_size", 1),
        ("RETRIEVAL_LIST_SIZE", "200", "retrieval_list_size", 200),
        ("TRIGRAM_THRESHOLD", "0.0", "trigram_threshold", 0.0),
        ("TRIGRAM_THRESHOLD", "1.0", "trigram_threshold", 1.0),
    ],
)
def test_retrieval_setting_boundaries_accepted(
    name: str, value: str, attr: str, expected: object
) -> None:
    s = Settings.from_env({f"RECROMANCER_{name}": value})
    assert getattr(s, attr) == expected


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("RETRIEVAL_MODE", "both"),
        ("RETRIEVAL_MODE", "Hybrid "),
        ("RETRIEVAL_LIST_SIZE", "0"),
        ("RETRIEVAL_LIST_SIZE", "201"),
        ("RETRIEVAL_LIST_SIZE", "true"),
        ("RETRIEVAL_LIST_SIZE", "20.5"),
        ("TRIGRAM_THRESHOLD", "-0.01"),
        ("TRIGRAM_THRESHOLD", "1.01"),
        ("TRIGRAM_THRESHOLD", "nan"),
        ("TRIGRAM_THRESHOLD", "inf"),
    ],
)
def test_retrieval_setting_out_of_range_rejected(name: str, value: str) -> None:
    err = _error({f"RECROMANCER_{name}": value})
    assert err.code is ErrorCode.CONFIG_INVALID
    assert f"RECROMANCER_{name}" in err.message


@pytest.mark.parametrize(
    "name", ["RETRIEVAL_MODE", "RETRIEVAL_LIST_SIZE", "TRIGRAM_THRESHOLD"]
)
@pytest.mark.parametrize("blank", ["", "   "])
def test_retrieval_setting_blank_rejected_without_fallback(
    name: str, blank: str
) -> None:
    err = _error({f"RECROMANCER_{name}": blank})
    assert f"RECROMANCER_{name}" in err.message


@pytest.mark.parametrize(
    "name", ["RETRIEVAL_MODE", "RETRIEVAL_LIST_SIZE", "TRIGRAM_THRESHOLD"]
)
def test_retrieval_setting_error_hides_value(name: str) -> None:
    err = _error({f"RECROMANCER_{name}": _SENTINEL})
    assert f"RECROMANCER_{name}" in err.message
    assert _SENTINEL not in err.message


def test_log_safe_summary_lists_retrieval_settings() -> None:
    summary = Settings.from_env(
        {
            "RECROMANCER_RETRIEVAL_MODE": "hybrid",
            "RECROMANCER_RETRIEVAL_LIST_SIZE": "7",
            "RECROMANCER_TRIGRAM_THRESHOLD": "0.5",
        }
    ).log_safe_summary()
    assert summary["retrieval_mode"] == "hybrid"
    assert summary["retrieval_list_size"] == 7
    assert summary["trigram_threshold"] == 0.5
