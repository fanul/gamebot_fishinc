"""Thread-safe runtime state store producing immutable snapshots for UI & workers."""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from fishinc_bot.domain.enums import FishingPhase, MessageLevel, ReelMode
from fishinc_bot.domain.models import (
    BotConfig,
    BotSnapshot,
    GameWindowInfo,
    Point,
    RuntimeOptions,
    WindowRect,
)
from fishinc_bot.domain.ports import ConfigRepositoryPort


class BotStateStore:
    """Centralizes thread-safe access to configuration and live bot telemetry."""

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

        self._active = False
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

    def increment_cycles(self) -> None:
        with self._lock:
            self._cycles += 1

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

    def resolve_target_pos(self) -> Optional[Point]:
        """Compute active screen target, adjusting locked spots when the game window moves."""
        with self._lock:
            if self._config.locked and self._game and self._config.rel_pos:
                return self._game.rect.to_absolute(self._config.rel_pos)
            if self._active_pos is not None:
                return self._active_pos
            return self._config.abs_pos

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

    def unlock_spot(self) -> None:
        with self._lock:
            self._config.locked = False
            snapshot_cfg = self._config.copy()
        self._repo.save(snapshot_cfg)

    def adjust_bite_delay(self, delta: float) -> float:
        with self._lock:
            self._config.bite_delay += delta
            self._config.normalize()
            new_val = self._config.bite_delay
            snapshot_cfg = self._config.copy()
        self._repo.save(snapshot_cfg)
        return new_val

    def adjust_hold_duration(self, delta: float) -> float:
        with self._lock:
            self._config.hold_duration += delta
            self._config.normalize()
            new_val = self._config.hold_duration
            snapshot_cfg = self._config.copy()
        self._repo.save(snapshot_cfg)
        return new_val

    def toggle_reel_mode(self) -> ReelMode:
        with self._lock:
            self._config.reel_mode = (
                ReelMode.RAPID if self._config.reel_mode == ReelMode.HOLD else ReelMode.HOLD
            )
            new_mode = self._config.reel_mode
            snapshot_cfg = self._config.copy()
        self._repo.save(snapshot_cfg)
        return new_mode

    def snapshot(self, cursor_pos: Point) -> BotSnapshot:
        target = self.resolve_target_pos()
        with self._lock:
            run_sec = self._total_run_sec
            if self._active and self._session_start is not None:
                run_sec += max(0.0, self._clock() - self._session_start)
            return BotSnapshot(
                active=self._active,
                game=self._game,
                target_pos=target,
                cursor_pos=cursor_pos,
                phase=self._phase,
                phase_progress=self._phase_progress,
                phase_remaining=self._phase_remaining,
                cycles=self._cycles,
                active_seconds=run_sec,
                config=self._config.copy(),
                focus_check=self._options.focus_check,
                message=self._message,
                message_level=self._message_level,
            )
