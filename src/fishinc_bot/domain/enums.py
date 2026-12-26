"""Pure domain enumerations for the Fishing Inc adaptive automation workflow."""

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


class TimingMode(str, Enum):
    """Timing strategy: adaptive vision+OCR sensing vs fixed timer fallback."""

    ADAPTIVE = "adaptive"
    FIXED = "fixed"

    @classmethod
    def from_raw(cls, value: str | None) -> "TimingMode":
        if value and value.strip().lower() == cls.FIXED.value:
            return cls.FIXED
        return cls.ADAPTIVE


class ScreenState(str, Enum):
    """High-level game screen state inferred from Fast OCR and vision."""

    UNKNOWN = "UNKNOWN"
    IDLE_POND = "IDLE POND"
    WAITING_BITE = "WAIT BITE"
    BITE_ALERT = "BITE ALERT!"
    REELING = "REELING"
    CATCH_POPUP = "CATCH POPUP"
    SUMMARY_DASHBOARD = "SUMMARY"


class FishingPhase(str, Enum):
    """Observable phases in the 6-step Fishing Inc gameplay loop."""

    IDLE = "1. IDLE (Siap Cast)"
    STARTING = "STARTING"
    CAST = "2. CAST (Lempar Kail)"
    WAIT_BITE = "2. WAIT BITE (Deteksi)"
    HOOK = "3. BITE CLICK (Hook!)"
    HOOK_TO_REEL = "3. HOOK -> REEL"
    HOLD_REEL = "4. REEL HOLD (Dinamis)"
    RAPID_REEL = "4. RAPID REEL (Dinamis)"
    COOLDOWN = "1. IDLE (Jeda Cast)"
    WAIT_SUMMARY = "5. SUMMARY WAIT (OCR)"
    CLICK_NEXT_DAY = "6. NEXT DAY CLICK"
    NEXT_DAY_COOLDOWN = "6. NEXT DAY VERIFY"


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
    TOGGLE_TIMING_MODE = "toggle_timing_mode"
    LOCK_NEXT_DAY = "lock_next_day"
    LOCK_SPOT = "lock_spot"
    UNLOCK_SPOT = "unlock_spot"
    DECREASE_BITE_DELAY = "decrease_bite_delay"
    INCREASE_BITE_DELAY = "increase_bite_delay"
    DECREASE_HOLD_DURATION = "decrease_hold_duration"
    INCREASE_HOLD_DURATION = "increase_hold_duration"
    TOGGLE_REEL_MODE = "toggle_reel_mode"
    EXIT_BOT = "exit_bot"
