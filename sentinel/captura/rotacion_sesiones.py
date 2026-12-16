from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sentinel.configuracion.ajustes import Settings

logger = logging.getLogger(__name__)


def _parse_pool(settings: Settings) -> list[Path]:
    raw = (getattr(settings, "fb_session_pool", "") or "").strip()
    if not raw:
        return []
    return [Path(p.strip()) for p in raw.split(",") if p.strip()]


def _state_path(settings: Settings) -> Path:
    return Path(settings.fb_state_path).parent / "rotation_state.json"


def _read_state(state_path: Path) -> dict:
    if not state_path.is_file():
        return {}
    try:
        return json.loads(state_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _write_state(state_path: Path, state: dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def resolve_active_session(settings: Settings) -> Path:
    existing = [p for p in _parse_pool(settings) if p.exists()]
    if len(existing) < 2:
        return existing[0] if existing else Path(settings.fb_state_path)

    state_path = _state_path(settings)
    state = _read_state(state_path)
    now = datetime.now(UTC)
    blocked_until: dict = state.get("blocked_until", {})

    def is_free(p: Path) -> bool:
        until = blocked_until.get(str(p))
        if not until:
            return True
        try:
            return datetime.fromisoformat(until) <= now
        except ValueError:
            return True

    active_str = state.get("active")
    active = Path(active_str) if active_str else None

    if active is not None and active in existing and is_free(active):
        chosen = active
    else:
        candidates = [p for p in existing if is_free(p) and p != active]
        if candidates:
            chosen = candidates[0]
        else:
            chosen = min(existing, key=lambda p: blocked_until.get(str(p), ""))

    if str(chosen) != active_str:
        logger.info("Rotacion de sesion FB: %s -> %s", active_str or "(ninguna)", chosen)

    state["active"] = str(chosen)
    _write_state(state_path, state)
    return chosen


def mark_current_blocked(settings: Settings, cooldown_sec: float) -> None:
    existing = [p for p in _parse_pool(settings) if p.exists()]
    if len(existing) < 2:
        return

    state_path = _state_path(settings)
    state = _read_state(state_path)
    active = state.get("active")
    if not active:
        return

    until = (datetime.now(UTC) + timedelta(seconds=cooldown_sec)).isoformat()
    state.setdefault("blocked_until", {})[active] = until
    _write_state(state_path, state)
    logger.warning("Sesion FB '%s' marcada bloqueada hasta %s", active, until)
