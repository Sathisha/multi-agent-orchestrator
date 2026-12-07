"""
Checks that run before the API starts.

Outside development the backend refuses to start with a JWT secret that is
empty, short, or one of the placeholders shipped in this repository. Anyone who
knows such a secret can sign a token for any user, including an admin.

Development (ENVIRONMENT=development, dev, local, test or testing) only logs a
warning, so a laptop setup keeps working with no .env.
"""

import logging
from typing import Iterable, List

logger = logging.getLogger(__name__)

DEVELOPMENT_ENVIRONMENTS = frozenset({"development", "dev", "local", "test", "testing"})

# Placeholders that appear in this repository's settings, compose files and
# .env examples. They are public, so they are never acceptable secrets.
KNOWN_PLACEHOLDER_SECRETS = frozenset({
    "your-secret-key-change-in-production",
    "change-me-in-production-use-long-random-string",
    "your-secret-key-here",
    "secret",
    "changeme",
    "change-me",
})

MIN_SECRET_LENGTH = 32


class InsecureConfigurationError(RuntimeError):
    """Raised when the backend would start with a known or weak secret."""


def is_development(environment: str) -> bool:
    return (environment or "").strip().lower() in DEVELOPMENT_ENVIRONMENTS


def secret_key_problems(secret_key: str) -> List[str]:
    """Return why a JWT secret is unsafe, or an empty list if it is fine."""
    secret = secret_key or ""
    if not secret.strip():
        return ["SECURITY_SECRET_KEY is empty"]
    problems = []
    if secret.strip().lower() in KNOWN_PLACEHOLDER_SECRETS:
        problems.append("SECURITY_SECRET_KEY is a placeholder from the repository")
    if len(secret) < MIN_SECRET_LENGTH:
        problems.append(
            f"SECURITY_SECRET_KEY is shorter than {MIN_SECRET_LENGTH} characters"
        )
    return problems


def _report(problems: Iterable[str], environment: str) -> None:
    problems = list(problems)
    if not problems:
        return
    hint = "Generate one with `openssl rand -hex 32` and set it in .env."
    message = "; ".join(problems) + ". " + hint
    if is_development(environment):
        logger.warning("Insecure configuration (allowed in development): %s", message)
        return
    raise InsecureConfigurationError(
        f"Refusing to start with ENVIRONMENT={environment}: {message}"
    )


def check_security_settings(settings) -> None:
    """Raise InsecureConfigurationError for unsafe secrets outside development."""
    _report(secret_key_problems(settings.security.secret_key), settings.environment)


# --- Seeded admin account -------------------------------------------------

DEFAULT_SEED_ADMIN_EMAIL = "admin@example.com"
MIN_SEED_ADMIN_PASSWORD_LENGTH = 12
WEAK_SEED_ADMIN_PASSWORDS = frozenset({"admin", "password", "changeme", "admin123"})


def resolve_seed_admin_password(configured: str, environment: str):
    """Return (password, generated) for the admin account the seed script creates.

    With SEED_ADMIN_PASSWORD unset a random password is generated, so no
    install starts with a known login. A weak configured password is refused
    outside development.
    """
    import secrets

    if not configured:
        return secrets.token_urlsafe(18), True
    weak = (
        configured.lower() in WEAK_SEED_ADMIN_PASSWORDS
        or len(configured) < MIN_SEED_ADMIN_PASSWORD_LENGTH
    )
    if weak and not is_development(environment):
        raise InsecureConfigurationError(
            f"SEED_ADMIN_PASSWORD must be at least {MIN_SEED_ADMIN_PASSWORD_LENGTH} "
            f"characters and not a common password when ENVIRONMENT={environment}. "
            "Leave it unset to have a random password generated."
        )
    return configured, False
