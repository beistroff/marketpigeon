"""AWS access: shared boto3 clients, and API keys from the environment or SSM.

Clients use short timeouts and boto3's standard retry mode. A key comes from its own
environment variable (``CMC_API_KEY``) or, when the ``keys`` setting is an SSM path, from a
SecureString parameter under it. Each is read on first use, cached for the life of the
process and registered with ``log.redact``. Never pass a key as a CLI argument, print it or
put it in a URL; send it in a request header (``marketpigeon.net.KEY_HEADERS``).
"""

from __future__ import annotations

import os
from functools import cache

import boto3
from botocore.client import BaseClient
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    CredentialRetrievalError,
    HTTPClientError,
    NoCredentialsError,
)
from botocore.exceptions import ConnectionError as BotoConnectionError

from marketpigeon import log
from marketpigeon.config import get_settings

# The parameters that may be read. The commands use the first two; the model keys are for code
# that imports this package.
NAMES = frozenset(
    {
        "cmc_api_key",
        "newsapi_key",
        "gemini_api_key",
        "anthropic_api_key",
        "deepseek_api_key",
    }
)

# Standard mode retries throttling, 5xx and connection errors with backoff.
_CONFIG = Config(
    connect_timeout=5, read_timeout=10, retries={"mode": "standard", "max_attempts": 4}
)

# Errors still worth retrying after boto3's own attempts: throttling and server errors
# (by code or HTTP status), lost connections, and credentials not there yet at boot.
# Anything else (access denied, missing resource, bad config) waiting will not fix.
_THROTTLING_CODES = frozenset(
    {
        "Throttling",
        "ThrottlingException",
        "ThrottledException",
        "RequestThrottled",
        "RequestLimitExceeded",
        "ProvisionedThroughputExceededException",
        "TooManyRequestsException",
        "SlowDown",
    }
)
_TRANSIENT_BOTO_ERRORS = (
    BotoConnectionError,
    HTTPClientError,
    NoCredentialsError,
    CredentialRetrievalError,
)

_cache: dict[str, str] = {}


def is_transient(exc: Exception) -> bool:
    """True for AWS errors that may pass on a later try (see ``_THROTTLING_CODES``)."""
    if isinstance(exc, ClientError):
        code = exc.response.get("Error", {}).get("Code", "")
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
        return code in _THROTTLING_CODES or status >= 500
    return isinstance(exc, _TRANSIENT_BOTO_ERRORS)


class SecretError(RuntimeError):
    """A key could not be read. The message names the parameter, never a value.

    ``transient`` follows ``is_transient``: True when a later try may pass (throttling,
    no connection, credentials not there yet at boot), False when AWS said no.
    """

    def __init__(self, message: str, *, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


class NoKey(SecretError):
    """The key was never set, so an optional source is off."""


@cache
def client(service: str) -> BaseClient:
    """Shared client for ``service``, created on first use."""
    # Own session per client: creating clients from boto3's default session is not
    # thread-safe.
    session = boto3.session.Session(region_name=get_settings().region)
    if session.get_credentials() is None:
        # Raised before caching: an instance role can lag at boot, and a client
        # without credentials would fail for the rest of the process.
        raise NoCredentialsError()
    return session.client(service, config=_CONFIG)


def get_secret(name: str) -> str:
    """``CMC_API_KEY`` for "cmc_api_key", or that parameter under the ``keys`` path in SSM."""
    if name not in NAMES:
        raise ValueError(f"unknown secret {name!r}, expected one of: {', '.join(sorted(NAMES))}")
    value = _cache.get(name)
    if value is None:
        path = get_settings().keys
        value = _fetch(path + name) if path else _from_env(name.upper())
        log.redact(value)
        _cache[name] = value
    return value


def error_code(exc: Exception) -> str:
    """AWS error code, or the exception type: never the message (account ids, ARNs)."""
    if isinstance(exc, ClientError):
        return exc.response.get("Error", {}).get("Code") or "ClientError"
    return type(exc).__name__


def clear_cache() -> None:
    """Forget cached keys and clients (tests, or a key rotation in a long-running process)."""
    _cache.clear()
    client.cache_clear()


def _from_env(var: str) -> str:
    # strip: a pasted line break would make requests raise an error that shows the key.
    value = os.environ.get(var, "").strip()
    if not value:
        raise NoKey(f"no key: set {var}, or SENTINEL_KEYS to an AWS path such as /my/keys/")
    return value


def _fetch(path: str) -> str:
    # Messages carry error codes only: AWS messages can hold account ids and role ARNs.
    try:
        parameter = client("ssm").get_parameter(Name=path, WithDecryption=True)["Parameter"]
    except (ClientError, BotoCoreError) as exc:
        reason = error_code(exc)
        message = f"cannot read SSM parameter {path}: {reason}"
        if reason == "ParameterNotFound":
            raise NoKey(message) from None
        raise SecretError(message, transient=is_transient(exc)) from None
    if parameter["Type"] != "SecureString":
        raise SecretError(f"SSM parameter {path} must be a SecureString, not {parameter['Type']}")
    return parameter["Value"]
