"""Domain value objects, adaptive configuration models, and runtime snapshots."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from fishinc_bot.domain.enums import (
    FishingPhase,
    MessageLevel,
    ReelMode,
    ReelStatus,
    ScreenState,
    TimingMode,
)


@dataclass(frozen=True)
class Point:
    """2D screen or window-relative pixel coordinate."""

    x: int
    y: int

    def to_list(self) -> list[int]:
        return [self.x, self.y]

    @classmethod
    def from_raw(cls, raw: Any) -> Optional["Point"]:
        if isinstance(raw, (list, tuple)) and len(raw) == 2:
            try:
                return cls(int(raw[0]), int(raw[1]))
            except (TypeError, ValueError):
                return None
        return None


@dataclass(frozen=True)
class WindowRect:
    """Screen-space bounding rectangle of a native window."""

    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def area(self) -> int:
        return max(0, self.width) * max(0, self.height)

    def contains(self, point: Point) -> bool:
        return self.left <= point.x <= self.right and self.top <= point.y <= self.bottom

    def to_relative(self, point: Point) -> Point:
        return Point(point.x - self.left, point.y - self.top)

    def to_absolute(self, relative: Point) -> Point:
        return Point(self.left + relative.x, self.top + relative.y)

    def proportional_point(self, x_ratio: float, y_ratio: float) -> Point:
        return Point(
            self.left + int(self.width * x_ratio),
            self.top + int(self.height * y_ratio),
        )


@dataclass(frozen=True)
class GameWindowInfo:
    """Snapshot of the detected FishingInc.exe window."""

    hwnd: int
    pid: int
    title: str
    rect: WindowRect


@dataclass(frozen=True)
class OcrLine:
    """Single OCR line detected within the FishingInc window area."""

    text: str
    x: int
    y: int
    width: int
    height: int

    @property
    def center(self) -> Point:
        return Point(self.x + self.width // 2, self.y + self.height // 2)


@dataclass(frozen=True)
class TelemetrySnapshot:
    """Immutable live telemetry shown in both the HUD overlay and CMD dashboard."""

    money_text: str = "--"
    money_value: Optional[float] = None
    money_delta: float = 0.0
    day_number: int = 1
    quota_done: int = 0
    quota_total: int = 4
    reel_status: ReelStatus = ReelStatus.IDLE
    reel_elapsed: float = 0.0
    reel_target: float = 3.0
    max_reel_recorded: float = 0.0
    reel_fill_pct: float = 0.0
    last_catch_status: str = "STANDBY"
    total_caught: int = 0
    days_completed: int = 0
    summary_visible: bool = False
    next_day_source: str = "DEFAULT"
    ocr_active: bool = False
    ocr_latency_ms: float = 0.0
    screen_state: ScreenState = ScreenState.UNKNOWN
    last_bite_sec: float = 0.0
    bite_trigger_source: str = "--"
    last_reel_sec: float = 0.0
    reel_stop_source: str = "--"


@dataclass
class BotConfig:
    """Persistent user-tunable adaptive vision, timing, quota, and coordinate config."""

    timing_mode: TimingMode = TimingMode.ADAPTIVE
    bite_delay: float = 1.0
    bite_min_delay: float = 0.35
    bite_max_wait: float = 4.5
    bite_sensitivity: float = 2.6
    hook_to_hold_delay: float = 0.08
    hold_duration: float = 3.0
    hold_min_duration: float = 0.70
    hold_max_duration: float = 7.0
    cycle_delay: float = 0.35
    day_quota: int = 4
    summary_delay: float = 0.8
    summary_max_wait: float = 4.0
    next_day_delay: float = 0.65
    auto_next_day: bool = True
    reel_mode: ReelMode = ReelMode.HOLD
    rapid_interval: float = 0.055
    jitter: int = 0
    locked: bool = False
    abs_pos: Optional[Point] = None
    rel_pos: Optional[Point] = None
    next_day_locked: bool = False
    next_day_abs_pos: Optional[Point] = None
    next_day_rel_pos: Optional[Point] = None

    def normalize(self) -> "BotConfig":
        """Clamp numeric fields into safe operating bounds."""
        self.bite_delay = round(max(0.1, min(10.0, float(self.bite_delay))), 2)
        self.bite_min_delay = round(max(0.15, min(3.0, float(self.bite_min_delay))), 2)
        self.bite_max_wait = round(max(self.bite_min_delay + 0.3, min(12.0, float(self.bite_max_wait))), 2)
        self.bite_sensitivity = round(max(1.3, min(8.0, float(self.bite_sensitivity))), 2)
        self.hook_to_hold_delay = round(max(0.03, min(2.0, float(self.hook_to_hold_delay))), 2)
        self.hold_duration = round(max(0.25, min(15.0, float(self.hold_duration))), 2)
        self.hold_min_duration = round(max(0.25, min(5.0, float(self.hold_min_duration))), 2)
        self.hold_max_duration = round(max(self.hold_min_duration + 0.5, min(18.0, float(self.hold_max_duration))), 2)
        self.cycle_delay = round(max(0.1, min(10.0, float(self.cycle_delay))), 2)
        self.day_quota = max(1, min(25, int(self.day_quota)))
        self.summary_delay = round(max(0.2, min(10.0, float(self.summary_delay))), 2)
        self.summary_max_wait = round(max(0.8, min(12.0, float(self.summary_max_wait))), 2)
        self.next_day_delay = round(max(0.2, min(10.0, float(self.next_day_delay))), 2)
        self.rapid_interval = round(max(0.03, min(0.5, float(self.rapid_interval))), 3)
        self.jitter = max(0, min(50, int(self.jitter)))
        if not isinstance(self.reel_mode, ReelMode):
            self.reel_mode = ReelMode.from_raw(str(self.reel_mode))
        if not isinstance(self.timing_mode, TimingMode):
            self.timing_mode = TimingMode.from_raw(str(self.timing_mode))
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "timing_mode": self.timing_mode.value,
            "bite_delay": self.bite_delay,
            "bite_min_delay": self.bite_min_delay,
            "bite_max_wait": self.bite_max_wait,
            "bite_sensitivity": self.bite_sensitivity,
            "hook_to_hold_delay": self.hook_to_hold_delay,
            "hold_duration": self.hold_duration,
            "hold_min_duration": self.hold_min_duration,
            "hold_max_duration": self.hold_max_duration,
            "cycle_delay": self.cycle_delay,
            "day_quota": self.day_quota,
            "summary_delay": self.summary_delay,
            "summary_max_wait": self.summary_max_wait,
            "next_day_delay": self.next_day_delay,
            "auto_next_day": self.auto_next_day,
            "reel_mode": self.reel_mode.value,
            "rapid_interval": self.rapid_interval,
            "jitter": self.jitter,
            "locked": self.locked,
            "abs_pos": self.abs_pos.to_list() if self.abs_pos else None,
            "rel_pos": self.rel_pos.to_list() if self.rel_pos else None,
            "next_day_locked": self.next_day_locked,
            "next_day_abs_pos": self.next_day_abs_pos.to_list() if self.next_day_abs_pos else None,
            "next_day_rel_pos": self.next_day_rel_pos.to_list() if self.next_day_rel_pos else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BotConfig":
        cfg = cls(
            timing_mode=TimingMode.from_raw(data.get("timing_mode")),
            bite_delay=data.get("bite_delay", 1.0),
            bite_min_delay=data.get("bite_min_delay", 0.35),
            bite_max_wait=data.get("bite_max_wait", 4.5),
            bite_sensitivity=data.get("bite_sensitivity", 2.6),
            hook_to_hold_delay=data.get("hook_to_hold_delay", 0.08),
            hold_duration=data.get("hold_duration", 3.0),
            hold_min_duration=data.get("hold_min_duration", 0.70),
            hold_max_duration=data.get("hold_max_duration", 7.0),
            cycle_delay=data.get("cycle_delay", 0.35),
            day_quota=data.get("day_quota", 4),
            summary_delay=data.get("summary_delay", 0.8),
            summary_max_wait=data.get("summary_max_wait", 4.0),
            next_day_delay=data.get("next_day_delay", 0.65),
            auto_next_day=bool(data.get("auto_next_day", True)),
            reel_mode=ReelMode.from_raw(data.get("reel_mode")),
            rapid_interval=data.get("rapid_interval", 0.055),
            jitter=data.get("jitter", 0),
            locked=bool(data.get("locked", False)),
            abs_pos=Point.from_raw(data.get("abs_pos")),
            rel_pos=Point.from_raw(data.get("rel_pos")),
            next_day_locked=bool(data.get("next_day_locked", False)),
            next_day_abs_pos=Point.from_raw(data.get("next_day_abs_pos")),
            next_day_rel_pos=Point.from_raw(data.get("next_day_rel_pos")),
        )
        return cfg.normalize()

    def copy(self) -> "BotConfig":
        return BotConfig.from_dict(self.to_dict())


@dataclass(frozen=True)
class RuntimeOptions:
    """Non-persisted execution options provided from CLI flags."""

    focus_check: bool = True
    global_space: bool = False
    overlay_enabled: bool = True
    ocr_enabled: bool = True
    show_next_day_marker: bool = False


@dataclass(frozen=True)
class BotSnapshot:
    """Immutable point-in-time snapshot consumed by CMD dashboard and HUD overlay."""

    active: bool
    game: Optional[GameWindowInfo]
    target_pos: Optional[Point]
    next_day_pos: Optional[Point]
    cursor_pos: Point
    phase: FishingPhase
    phase_progress: float
    phase_remaining: float
    cycles: int
    active_seconds: float
    config: BotConfig
    telemetry: TelemetrySnapshot
    focus_check: bool
    overlay_visible: bool
    show_next_day_marker: bool
    message: str
    message_level: MessageLevel = field(default=MessageLevel.INFO)
