"""Domain value objects, configuration models, and runtime snapshots."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from fishinc_bot.domain.enums import FishingPhase, MessageLevel, ReelMode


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


@dataclass(frozen=True)
class GameWindowInfo:
    """Snapshot of the detected FishingInc.exe window."""

    hwnd: int
    pid: int
    title: str
    rect: WindowRect


@dataclass
class BotConfig:
    """Persistent user-tunable timing and coordinate configuration."""

    bite_delay: float = 1.0
    hook_to_hold_delay: float = 0.10
    hold_duration: float = 3.0
    cycle_delay: float = 0.5
    reel_mode: ReelMode = ReelMode.HOLD
    rapid_interval: float = 0.06
    jitter: int = 0
    locked: bool = False
    abs_pos: Optional[Point] = None
    rel_pos: Optional[Point] = None

    def normalize(self) -> "BotConfig":
        """Clamp numeric fields into safe operating bounds."""
        self.bite_delay = round(max(0.1, min(10.0, float(self.bite_delay))), 2)
        self.hook_to_hold_delay = round(max(0.03, min(2.0, float(self.hook_to_hold_delay))), 2)
        self.hold_duration = round(max(0.25, min(15.0, float(self.hold_duration))), 2)
        self.cycle_delay = round(max(0.1, min(10.0, float(self.cycle_delay))), 2)
        self.rapid_interval = round(max(0.03, min(0.5, float(self.rapid_interval))), 3)
        self.jitter = max(0, min(50, int(self.jitter)))
        if not isinstance(self.reel_mode, ReelMode):
            self.reel_mode = ReelMode.from_raw(str(self.reel_mode))
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "bite_delay": self.bite_delay,
            "hook_to_hold_delay": self.hook_to_hold_delay,
            "hold_duration": self.hold_duration,
            "cycle_delay": self.cycle_delay,
            "reel_mode": self.reel_mode.value,
            "rapid_interval": self.rapid_interval,
            "jitter": self.jitter,
            "locked": self.locked,
            "abs_pos": self.abs_pos.to_list() if self.abs_pos else None,
            "rel_pos": self.rel_pos.to_list() if self.rel_pos else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BotConfig":
        cfg = cls(
            bite_delay=data.get("bite_delay", 1.0),
            hook_to_hold_delay=data.get("hook_to_hold_delay", 0.10),
            hold_duration=data.get("hold_duration", 3.0),
            cycle_delay=data.get("cycle_delay", 0.5),
            reel_mode=ReelMode.from_raw(data.get("reel_mode")),
            rapid_interval=data.get("rapid_interval", 0.06),
            jitter=data.get("jitter", 0),
            locked=bool(data.get("locked", False)),
            abs_pos=Point.from_raw(data.get("abs_pos")),
            rel_pos=Point.from_raw(data.get("rel_pos")),
        )
        return cfg.normalize()

    def copy(self) -> "BotConfig":
        return BotConfig(
            bite_delay=self.bite_delay,
            hook_to_hold_delay=self.hook_to_hold_delay,
            hold_duration=self.hold_duration,
            cycle_delay=self.cycle_delay,
            reel_mode=self.reel_mode,
            rapid_interval=self.rapid_interval,
            jitter=self.jitter,
            locked=self.locked,
            abs_pos=self.abs_pos,
            rel_pos=self.rel_pos,
        )


@dataclass(frozen=True)
class RuntimeOptions:
    """Non-persisted execution options provided from CLI flags."""

    focus_check: bool = True
    global_space: bool = False


@dataclass(frozen=True)
class BotSnapshot:
    """Immutable point-in-time snapshot consumed by the CMD dashboard renderer."""

    active: bool
    game: Optional[GameWindowInfo]
    target_pos: Optional[Point]
    cursor_pos: Point
    phase: FishingPhase
    phase_progress: float
    phase_remaining: float
    cycles: int
    active_seconds: float
    config: BotConfig
    focus_check: bool
    message: str
    message_level: MessageLevel = field(default=MessageLevel.INFO)
