import json
from typing import Any


def parse_fb_graphql_response(raw_text: str) -> list[dict[str, Any]]:
    cleaned = raw_text.replace("for (;;);", "", 1).strip()
    if not cleaned:
        return []

    payloads: list[dict[str, Any]] = []

    if "\n" in cleaned:
        for line in cleaned.splitlines():
            line = line.strip()
            if not line or line in ("{}", "[]"):
                continue
            obj = _try_load(line)
            if obj is not None:
                payloads.append(obj)
        if payloads:
            return payloads

    decoder = json.JSONDecoder()
    idx = 0
    length = len(cleaned)
    while idx < length:
        remaining = cleaned[idx:].lstrip()
        if not remaining:
            break
        try:
            obj, end = decoder.raw_decode(remaining)
            if isinstance(obj, dict):
                payloads.append(obj)
            idx += len(cleaned[idx:]) - len(remaining) + end
        except json.JSONDecodeError:
            break

    if payloads:
        return payloads

    obj = _try_load(cleaned)
    return [obj] if obj is not None else []


def _try_load(text: str) -> dict[str, Any] | None:
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None
