"""Startup refuses placeholder JWT secrets and weak seeded admin passwords outside development."""

from types import SimpleNamespace

import pytest

from shared.config.settings import DEFAULT_SECRET_KEY_PLACEHOLDER, SecuritySettings
from shared.core.startup_checks import (
    InsecureConfigurationError,
    check_security_settings,
    resolve_seed_admin_password,
    secret_key_problems,
)

STRONG = "a" * 16 + "0123456789abcdef0123456789"


def _settings(secret, environment):
    return SimpleNamespace(environment=environment, security=SimpleNamespace(secret_key=secret))


@pytest.mark.parametrize("secret", [
    "", "   ", DEFAULT_SECRET_KEY_PLACEHOLDER,
    "change-me-in-production-use-long-random-string", "short-but-custom",
])
def test_weak_secrets_refused_in_production(secret):
    assert secret_key_problems(secret)
    with pytest.raises(InsecureConfigurationError):
        check_security_settings(_settings(secret, "production"))


@pytest.mark.parametrize("environment", ["development", "Dev", "local", "test"])
def test_weak_secret_only_warns_in_development(environment, caplog):
    check_security_settings(_settings(DEFAULT_SECRET_KEY_PLACEHOLDER, environment))
    assert "Insecure configuration" in caplog.text


def test_strong_secret_accepted_in_production():
    assert secret_key_problems(STRONG) == []
    check_security_settings(_settings(STRONG, "production"))


def test_empty_env_value_falls_back_to_placeholder(monkeypatch):
    monkeypatch.setenv("SECURITY_SECRET_KEY", "")
    assert SecuritySettings().secret_key == DEFAULT_SECRET_KEY_PLACEHOLDER


def test_seed_password_generated_when_unset():
    first, generated = resolve_seed_admin_password("", "production")
    second, _ = resolve_seed_admin_password("", "production")
    assert generated and len(first) >= 20 and first != second


@pytest.mark.parametrize("password", ["admin", "Admin", "short1"])
def test_weak_seed_password_refused_in_production(password):
    with pytest.raises(InsecureConfigurationError):
        resolve_seed_admin_password(password, "production")


def test_weak_seed_password_allowed_in_development():
    assert resolve_seed_admin_password("admin", "development") == ("admin", False)


def test_strong_seed_password_used_as_is():
    assert resolve_seed_admin_password("a-long-enough-pass", "production") == ("a-long-enough-pass", False)
