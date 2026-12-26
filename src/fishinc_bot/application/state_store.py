"""Thread-safe runtime state store producing immutable snapshots for UI & workers."""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from fishinc_bot.application.telemetry_tracker import TelemetryTracker
from fishinc_bot.domain.enums import FishingPhase, MessageLevel, ReelMode, ReelStatus, TimingMode
from fishinc_bot.domain.models import (
    BotConfig,
    BotSnapshot,
    GameWindowInfo,
    Point,
    RuntimeOptions,
    WindowRect,
)
from fishinc_bot.domain.ports import ConfigRepositoryPort

DEFAULT_NEXT_DAY_X_RATIO = 0.50
DEFAULT_NEXT_DAY_Y_RATIO = 0.78


class BotStateStore:
    """Centralizes thread-safe access to configuration, coordinates, and live telemetry."""

    def __init__(
        self,
        config: BotConfig,
        config_repo: ConfigRepositoryPort,
        options: RuntimeOptions,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._lock = threading.Lock()
        self._config = config.normalize()
        self._repo = config_repo
        self._options = options
        self._clock = clock

        self.telemetry = TelemetryTracker(
            day_quota=self._config.day_quota,
            reel_target=self._config.hold_duration,
        )

        self._active = False
        self._overlay_visible = options.overlay_enabled
        self._show_next_day_marker = options.show_next_day_marker
        self._game: Optional[GameWindowInfo] = None
        self._active_pos: Optional[Point] = self._config.abs_pos
        self._phase = FishingPhase.IDLE
        self._phase_progress = 0.0
        self._phase_remaining = 0.0
        self._cycles = 0
        self._session_start: Optional[float] = None
        self._total_run_sec = 0.0
        self._message = "Siap! Arahkan mouse ke air di FishingInc lalu tekan SPACE."
        self._message_level = MessageLevel.INFO

    @property
    def options(self) -> RuntimeOptions:
        return self._options

    def is_active(self) -> bool:
        with self._lock:
            return self._active

    def is_overlay_visible(self) -> bool:
        with self._lock:
            return self._overlay_visible

    def toggle_overlay_visible(self) -> bool:
        with self._lock:
            self._overlay_visible = not self._overlay_visible
            return self._overlay_visible

    def is_next_day_marker_visible(self) -> bool:
        with self._lock:
            return self._show_next_day_marker

    def toggle_next_day_marker(self) -> bool:
        with self._lock:
            self._show_next_day_marker = not self._show_next_day_marker
            return self._show_next_day_marker

    def get_config_copy(self) -> BotConfig:
        with self._lock:
            return self._config.copy()

    def get_game_window(self) -> Optional[GameWindowInfo]:
        with self._lock:
            return self._game

    def set_game_window(self, game: Optional[GameWindowInfo]) -> None:
        with self._lock:
            self._game = game

    def update_game_rect(self, rect: WindowRect) -> None:
        with self._lock:
            if self._game is not None:
                self._game = GameWindowInfo(
                    hwnd=self._game.hwnd,
                    pid=self._game.pid,
                    title=self._game.title,
                    rect=rect,
                )

    def set_message(self, message: str, level: MessageLevel = MessageLevel.INFO) -> None:
        with self._lock:
            self._message = message
            self._message_level = level

    def set_phase(
        self,
        phase: FishingPhase,
        progress: float = 0.0,
        remaining: float = 0.0,
    ) -> None:
        with self._lock:
            self._phase = phase
            self._phase_progress = max(0.0, min(1.0, progress))
            self._phase_remaining = max(0.0, remaining)

    def increment_cycles(self) -> tuple[int, int]:
        with self._lock:
            self._cycles += 1
        return self.telemetry.record_catch_cycle()

    def activate(self, message: str) -> None:
        with self._lock:
            self._active = True
            self._session_start = self._clock()
            self._phase = FishingPhase.STARTING
            self._phase_progress = 0.0
            self._phase_remaining = 0.0
            self._message = message
            self._message_level = MessageLevel.OK

    def deactivate(self, message: str, level: MessageLevel = MessageLevel.WARN) -> None:
        with self._lock:
            if self._active and self._session_start is not None:
                self._total_run_sec += max(0.0, self._clock() - self._session_start)
            self._active = False
            self._session_start = None
            self._phase = FishingPhase.IDLE
            self._phase_progress = 0.0
            self._phase_remaining = 0.0
            self._message = message
            self._message_level = level
        self.telemetry.update_reel(ReelStatus.IDLE, elapsed=0.0)

    def resolve_target_pos(self) -> Optional[Point]:
        """Compute active fishing spot, adjusting locked spots when the game window moves."""
        with self._lock:
            if self._config.locked and self._game and self._config.rel_pos:
                return self._game.rect.to_absolute(self._config.rel_pos)
            if self._active_pos is not None:
                return self._active_pos
            return self._config.abs_pos

    def resolve_next_day_pos(self) -> tuple[Optional[Point], str]:
        """
        Resolve 'Next Day' button coordinates in priority order:
          1. Live OCR bounding box detected on Summary panel
          2. User-pinned F7 coordinate (relative to FishingInc window)
          3. Smart proportional fallback (50% W, 78% H) inside FishingInc window
        """
        ocr_rel = self.telemetry.get_ocr_next_day_rel_pos()
        with self._lock:
            game = self._game
            cfg = self._config

        if ocr_rel is not None and game is not None:
            return (game.rect.to_absolute(ocr_rel), "OCR")
        if cfg.next_day_locked and game is not None and cfg.next_day_rel_pos is not None:
            return (game.rect.to_absolute(cfg.next_day_rel_pos), "PIN F7")
        if cfg.next_day_abs_pos is not None:
            return (cfg.next_day_abs_pos, "PIN F7")
        if game is not None:
            return (
                game.rect.proportional_point(DEFAULT_NEXT_DAY_X_RATIO, DEFAULT_NEXT_DAY_Y_RATIO),
                "DEFAULT",
            )
        return (None, "NONE")

    def set_spot(self, point: Point, lock_spot: bool) -> None:
        with self._lock:
            rel = self._game.rect.to_relative(point) if self._game else None
            self._active_pos = point
            self._config.abs_pos = point
            self._config.rel_pos = rel
            if lock_spot:
                self._config.locked = True
            snapshot_cfg = self._config.copy()
        self._repo.save(snapshot_cfg)

    def set_next_day_spot(self, point: Point) -> None:
        with self._lock:
            rel = self._game.rect.to_relative(point) if self._game else None
            self._config.next_day_abs_pos = point
            self._config.next_day_rel_pos = rel
            self._config.next_day_locked = True
            snapshot_cfg = self._config.copy()
        self._repo.save(snapshot_cfg)

    def unlock_spot(self) -> None:
        with self._lock:
            self._config.locked = False
            snapshot_cfg = self._config.copy()
        self._repo.save(snapshot_cfg)

    def adjust_bite_delay(self, delta: float) -> tuple[str, float]:
        with self._lock:
            if self._config.timing_mode == TimingMode.ADAPTIVE:
                step = 0.25 if delta > 0 else -0.25
                self._config.bite_max_wait += step
                self._config.normalize()
                label, new_val = "Max Bite Wait", self._config.bite_max_wait
            else:
                self._config.bite_delay += delta
                self._config.normalize()
                label, new_val = "Bite Delay", self._config.bite_delay
            snapshot_cfg = self._config.copy()
        self._repo.save(snapshot_cfg)
        return (label, new_val)

    def adjust_hold_duration(self, delta: float) -> tuple[str, float]:
        with self._lock:
            if self._config.timing_mode == TimingMode.ADAPTIVE:
                step = 0.50 if delta > 0 else -0.50
                self._config.hold_max_duration += step
                self._config.normalize()
                label, new_val = "Max Reel Hold", self._config.hold_max_duration
            else:
                self._config.hold_duration += delta
                self._config.normalize()
                label, new_val = "Hold Duration", self._config.hold_duration
            snapshot_cfg = self._config.copy()
        self.telemetry.set_reel_target(new_val)
        self._repo.save(snapshot_cfg)
        return (label, new_val)

    def toggle_reel_mode(self) -> ReelMode:
        with self._lock:
            self._config.reel_mode = (
                ReelMode.RAPID if self._config.reel_mode == ReelMode.HOLD else ReelMode.HOLD
            )
            new_mode = self._config.reel_mode
            snapshot_cfg = self._config.copy()
        self._repo.save(snapshot_cfg)
        return new_mode

    def toggle_timing_mode(self) -> TimingMode:
        with self._lock:
            self._config.timing_mode = (
                TimingMode.FIXED
                if self._config.timing_mode == TimingMode.ADAPTIVE
                else TimingMode.ADAPTIVE
            )
            new_mode = self._config.timing_mode
            reel_target = (
                self._config.hold_max_duration
                if new_mode == TimingMode.ADAPTIVE
                else self._config.hold_duration
            )
            snapshot_cfg = self._config.copy()
        self.telemetry.set_reel_target(reel_target)
        self._repo.save(snapshot_cfg)
        return new_mode

    def snapshot(self, cursor_pos: Point) -> BotSnapshot:
        target = self.resolve_target_pos()
        next_day_pos, next_day_source = self.resolve_next_day_pos()
        telemetry = self.telemetry.snapshot(next_day_source=next_day_source)
        with self._lock:
            run_sec = self._total_run_sec
            if self._active and self._session_start is not None:
                run_sec += max(0.0, self._clock() - self._session_start)
            return BotSnapshot(
                active=self._active,
                game=self._game,
                target_pos=target,
                next_day_pos=next_day_pos,
                cursor_pos=cursor_pos,
                phase=self._phase,
                phase_progress=self._phase_progress,
                phase_remaining=self._phase_remaining,
                cycles=self._cycles,
                active_seconds=run_sec,
                config=self._config.copy(),
                telemetry=telemetry,
                focus_check=self._options.focus_check,
                overlay_visible=self._overlay_visible,
                show_next_day_marker=self._show_next_day_marker,
                message=self._message,
                message_level=self._message_level,
            )
