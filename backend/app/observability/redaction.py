"""Secret redaction for traces and logs.

A key is treated as secret when it is listed explicitly (e.g. a node's
``secret_config_fields``) or when one of its ``_``-separated segments is a secret word
(``api_key``/``apikey``, ``secret``, ``token``, ``password``). Segment matching keeps
benign keys such as ``max_tokens`` or ``prompt_tokens`` visible while redacting
``access_token``, ``client_secret`` or ``api_key``.
"""

import re
from collections.abc import Collection
from typing import Any

REDACTED = "***"

_SECRET_KEY_PATTERN = re.compile(r"(?:^|_)(?:api_?key|secret|token|password)(?:$|_)", re.IGNORECASE)


CREDENTIAL_REFERENCE_KEYS = frozenset({"credential"})
"""Config keys holding a secret *name* (a reference), which is not itself secret."""


def is_secret_key(key: str) -> bool:
    """Return True when ``key`` names a secret value (credential references are not secret)."""
    if key in CREDENTIAL_REFERENCE_KEYS:
        return False
    return bool(_SECRET_KEY_PATTERN.search(key))


def redact(value: Any, extra_secret_keys: Collection[str] = ()) -> Any:
    """Return a deep copy of ``value`` with secret-keyed entries replaced by ``***``."""
    if isinstance(value, dict):
        return {
            key: (
                REDACTED
                if isinstance(key, str) and (key in extra_secret_keys or is_secret_key(key))
                else redact(item, extra_secret_keys)
            )
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(item, extra_secret_keys) for item in value]
    return value
