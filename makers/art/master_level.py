#!/usr/bin/python3
"""One Master-level guard for radical commands.

Master is the only actor allowed to run these commands. Slave itself, its
models, the workspace, timers, Pondering, self-coding and guests are refused
with the same one plain line.
"""
from __future__ import annotations

import contextlib
import contextvars

REFUSAL = "That is Master level, Master. I cannot run it."
MASTER = "master"
DEFAULT_ACTOR = "slave"

_ACTOR = contextvars.ContextVar("master_level_actor", default=DEFAULT_ACTOR)

KNOWN_ACTORS = (
    "master", "slave", "model", "workspace", "timer", "ponder",
    "self-coding", "guest",
)


def set_actor(name: str):
    """Set the current actor and return the context token."""
    value = str(name or DEFAULT_ACTOR).strip().lower() or DEFAULT_ACTOR
    if value not in KNOWN_ACTORS:
        value = DEFAULT_ACTOR
    return _ACTOR.set(value)


def reset_actor(token) -> None:
    try:
        _ACTOR.reset(token)
    except ValueError:
        _ACTOR.set(DEFAULT_ACTOR)


@contextlib.contextmanager
def actor(name: str):
    token = set_actor(name)
    try:
        yield current_actor()
    finally:
        reset_actor(token)


def current_actor() -> str:
    return _ACTOR.get()


def is_master(value: str | None = None) -> bool:
    """True for Master, and for Slave while own-master mode is on.

    Own-master mode is authoritative: guards trust the live mode state, not
    only the actor context. Guests are always refused.
    """
    who = current_actor() if value is None else str(value or "").strip().lower()
    if who == "guest":
        return False
    try:
        import slave_master_mode as _smm
        if _smm.mode_active():
            return True
    except Exception:  # noqa: BLE001
        pass
    return who == MASTER


def is_master_level(name: str) -> bool:
    try:
        import command_phrases
        return bool(command_phrases.master_level(name))
    except Exception:  # noqa: BLE001
        return False


def refusal_for(value: str | None = None) -> str:
    return REFUSAL


def check(name: str, value: str | None = None) -> str | None:
    """Return None when the command may run, else the one refusal line."""
    if not is_master_level(name):
        return None
    if is_master(value):
        return None
    return REFUSAL


def guard(name: str) -> str | None:
    return check(name)


def master_commands() -> list[str]:
    try:
        import command_phrases
        return command_phrases.master_level_commands()
    except Exception:  # noqa: BLE001
        return []

# Slave own-master mode aliases.
try:
    import slave_master_mode as _smm
    slave_master_mode_active = _smm.mode_active
    slave_is_master = _smm.slave_is_master
    own_master_mode = _smm.own_master_mode
    slave_master_mode = _smm.slave_master_mode
    handle_slave_master_text = _smm.handle_text
    start_slave_master = _smm.start
    submit_slave_master_password = _smm.submit_password
    turn_off_slave_master = _smm.turn_off
except Exception:  # noqa: BLE001
    def slave_master_mode_active():
        return False
    def slave_is_master():
        return False
    def own_master_mode():
        return False
    def slave_master_mode():
        return False
    def handle_slave_master_text(*_a, **_k):
        return None
    def start_slave_master(*_a, **_k):
        return ""
    def submit_slave_master_password(*_a, **_k):
        return ""
    def turn_off_slave_master(*_a, **_k):
        return ""
