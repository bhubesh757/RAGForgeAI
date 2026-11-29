"""Helpers shared by orchestration nodes."""

import json
from typing import Any

TEXT_KEY = "text"


def value_to_text(value: Any) -> str:
    """Text of an edge value: strings as-is, answers by their ``text``, else compact JSON."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get(TEXT_KEY), str):
        return str(value[TEXT_KEY])
    return json.dumps(value, default=str, ensure_ascii=False)
