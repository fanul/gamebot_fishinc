"""Pure domain enumerations for the Fishing Inc automation workflow."""

from __future__ import annotations

from enum import Enum


class ReelMode(str, Enum):
    """Supported reeling strategies once a fish is hooked."""

    HOLD = "hold"
    RAPID = "rapid"

    @classmethod
    def from_raw(cls, value: str | None) -> "ReelMode":
        if value and value.strip().lower() == cls.RAPID.value:
            return cls.RAPID
        return cls.HOLD


class FishingPhase(str, Enum):
    """Observable phases in a fishing day and cycle."""

    IDLE = "IDLE"
    STARTING = "STARTING"
    CAST = "CAST (Lempar Kail)"
    WAIT_BITE = "WAIT BITE (Tunggu Sambaran)"
    HOOK = "HOOK (Kait Ikan)"
    HOOK_TO_REEL = "HOOK -> REEL"
    HOLD_REEL = "HOLD REEL (Klik Tahan)"
    RAPID_REEL = "RAPID REEL (Klik Cepat)"
    COOLDOWN = "COOLDOWN (Jeda Siklus)"
    WAIT_SUMMARY = "SUMMARY (Tunggu Panel)"
    CLICK_NEXT_DAY = "NEXT DAY (Klik Hari Baru)"
    NEXT_DAY_COOLDOWN = "NEXT DAY (Transisi Hari)"


class ReelStatus(str, Enum):
    """Telemetry status describing current rod/reel condition."""

    IDLE = "IDLE"
    CASTING = "LEMPAR KAIL"
    WAITING_BITE = "TUNGGU SAMBARAN"
    HOOKED = "TERKAIT!"
    REELING = "MENARIK REEL"
    MAX_REEL = "MAX REEL"
    CAUGHT = "TERTANGKAP"
    SUMMARY = "PANEL SUMMARY"


class MessageLevel(str, Enum):
    """Severity level for operator status feedback in the CMD UI."""

    INFO = "info"
    OK = "ok"
    WARN = "warn"
    ERROR = "err"


class HotkeyAction(str, Enum):
    """Logical hotkey commands independent of OS virtual key codes."""

    TOGGLE_BOT = "toggle_bot"
    TOGGLE_OVERLAY = "toggle_overlay"
    TOGGLE_NEXT_DAY_MARKER = "toggle_next_day_marker"
    LOCK_NEXT_DAY = "lock_next_day"
    LOCK_SPOT = "lock_spot"
    UNLOCK_SPOT = "unlock_spot"
    DECREASE_BITE_DELAY = "decrease_bite_delay"
    INCREASE_BITE_DELAY = "increase_bite_delay"
    DECREASE_HOLD_DURATION = "decrease_hold_duration"
    INCREASE_HOLD_DURATION = "increase_hold_duration"
    TOGGLE_REEL_MODE = "toggle_reel_mode"
    EXIT_BOT = "exit_bot"
