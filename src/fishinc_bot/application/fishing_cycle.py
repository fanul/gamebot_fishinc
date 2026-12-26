"""Single-cycle fishing executor implementing Cast -> Bite -> Hook -> Reel -> Cooldown."""

from __future__ import annotations

import random
import threading
import time
from typing import Callable

from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import FishingPhase, MessageLevel, ReelMode
from fishinc_bot.domain.models import BotConfig, Point
from fishinc_bot.domain.ports import MousePort, WindowManagerPort


class FishingCycleRunner:
    """Executes one interruptible Fishing Inc automation cycle with focus & release safety."""

    POLL_SLICE_SEC = 0.02
    CAST_SETTLE_SEC = 0.03
    CLICK_HOLD_SEC = 0.045

    def __init__(
        self,
        mouse: MousePort,
        windows: WindowManagerPort,
        state: BotStateStore,
        stop_event: threading.Event,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._mouse = mouse
        self._windows = windows
        self._state = state
        self._stop_event = stop_event
        self._clock = clock
        self._sleeper = sleeper

    def execute_cycle(self) -> bool:
        """
        Run one full fishing cycle.
        Returns True if the cycle completed, False if paused/interrupted/aborted.
        """
        if not self._ensure_game_ready():
            return False

        target = self._state.resolve_target_pos()
        if target is None:
            self._deactivate("Koordinat target tidak valid.", MessageLevel.ERROR)
            return False

        cfg = self._state.get_config_copy()
        aim = self._apply_jitter(target, cfg.jitter)

        try:
            if not self._cast_line(aim):
                return False
            if not self._wait_interruptible(cfg.bite_delay, FishingPhase.WAIT_BITE):
                return False
            if not self._hook_fish(aim, cfg.hook_to_hold_delay):
                return False
            if not self._reel_fish(cfg):
                return False

            self._state.increment_cycles()
            return self._wait_interruptible(cfg.cycle_delay, FishingPhase.COOLDOWN)
        except Exception as exc:
            self._deactivate(f"Error saat eksekusi klik: {exc}", MessageLevel.ERROR)
            return False

    def _ensure_game_ready(self) -> bool:
        game = self._state.get_game_window()
        if game is None or not self._windows.is_window_valid(game.hwnd):
            refreshed = self._windows.find_game_window()
            self._state.set_game_window(refreshed)
            if refreshed is None:
                self._deactivate("FishingInc.exe tertutup! Bot dihentikan.", MessageLevel.ERROR)
                return False
            game = refreshed

        if not self._check_focus(game.hwnd):
            return False

        rect = self._windows.get_window_rect(game.hwnd)
        if rect is not None:
            self._state.update_game_rect(rect)
        return True

    def _check_focus(self, game_hwnd: int) -> bool:
        if not self._state.options.focus_check:
            return True
        if self._windows.get_foreground_window() != game_hwnd:
            self._deactivate("Auto-pause: jendela FishingInc kehilangan fokus.", MessageLevel.WARN)
            return False
        return True

    def _is_running(self) -> bool:
        return not self._stop_event.is_set() and self._state.is_active()

    def _deactivate(self, message: str, level: MessageLevel) -> None:
        self._mouse.force_release()
        self._state.deactivate(message, level)

    def _apply_jitter(self, target: Point, jitter: int) -> Point:
        if jitter <= 0:
            return target
        return Point(
            target.x + random.randint(-jitter, jitter),
            target.y + random.randint(-jitter, jitter),
        )

    def _cast_line(self, aim: Point) -> bool:
        self._state.set_phase(FishingPhase.CAST, progress=0.0, remaining=0.0)
        self._mouse.move(aim)
        self._sleeper(self.CAST_SETTLE_SEC)
        if not self._is_running():
            return False
        self._mouse.click(self.CLICK_HOLD_SEC)
        return True

    def _hook_fish(self, aim: Point, hook_gap: float) -> bool:
        self._state.set_phase(FishingPhase.HOOK, progress=0.5, remaining=0.0)
        self._mouse.move(aim)
        self._mouse.click(self.CLICK_HOLD_SEC)
        return self._wait_interruptible(hook_gap, FishingPhase.HOOK_TO_REEL)

    def _reel_fish(self, cfg: BotConfig) -> bool:
        if cfg.reel_mode == ReelMode.RAPID:
            return self._rapid_reel(cfg.hold_duration, cfg.rapid_interval)
        return self._hold_reel(cfg.hold_duration)

    def _hold_reel(self, duration: float) -> bool:
        self._mouse.left_down()
        try:
            return self._wait_interruptible(duration, FishingPhase.HOLD_REEL)
        finally:
            self._mouse.left_up()

    def _rapid_reel(self, duration: float, interval: float) -> bool:
        start = self._clock()
        end = start + duration
        click_hold = 0.025
        while self._clock() < end:
            if not self._is_running():
                return False
            game = self._state.get_game_window()
            if game and not self._check_focus(game.hwnd):
                return False
            now = self._clock()
            progress = (now - start) / duration if duration > 0 else 1.0
            self._state.set_phase(FishingPhase.RAPID_REEL, progress=progress, remaining=end - now)
            self._mouse.click(click_hold)
            self._sleeper(max(0.01, interval - click_hold))
        return True

    def _wait_interruptible(self, duration: float, phase: FishingPhase) -> bool:
        start = self._clock()
        end = start + duration
        while not self._stop_event.is_set():
            if not self._state.is_active():
                return False
            game = self._state.get_game_window()
            if game and not self._check_focus(game.hwnd):
                return False
            now = self._clock()
            remaining = end - now
            if remaining <= 0:
                self._state.set_phase(phase, progress=1.0, remaining=0.0)
                return True
            progress = (now - start) / duration if duration > 0 else 1.0
            self._state.set_phase(phase, progress=progress, remaining=remaining)
            self._sleeper(min(self.POLL_SLICE_SEC, remaining))
        return False
