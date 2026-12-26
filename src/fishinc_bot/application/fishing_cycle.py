"""Fishing cycle & End-of-Day Summary executor (Cast->Bite->Hook->Reel->4x Quota->Next Day)."""

from __future__ import annotations

import random
import threading
import time
from typing import Callable, Optional

from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import FishingPhase, MessageLevel, ReelMode, ReelStatus
from fishinc_bot.domain.models import BotConfig, Point
from fishinc_bot.domain.ports import MousePort, WindowManagerPort


class FishingCycleRunner:
    """Executes interruptible Fishing Inc cycles with automatic 4x-quota Next Day handling."""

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
        Execute one fishing cycle or handle End-of-Day Summary -> Next Day transition.
        Returns True if completed, False if paused/interrupted/aborted.
        """
        if not self._ensure_game_ready():
            return False

        cfg = self._state.get_config_copy()

        # If Summary panel is already visible on screen before casting, advance day directly
        if cfg.auto_next_day and self._state.telemetry.should_trigger_next_day():
            return self._handle_summary_next_day(cfg)

        target = self._state.resolve_target_pos()
        if target is None:
            self._deactivate("Koordinat target tidak valid.", MessageLevel.ERROR)
            return False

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

            quota_done, quota_total = self._state.increment_cycles()
            if cfg.auto_next_day and (
                quota_done >= quota_total or self._state.telemetry.should_trigger_next_day()
            ):
                return self._handle_summary_next_day(cfg)

            return self._wait_interruptible(cfg.cycle_delay, FishingPhase.COOLDOWN)
        except Exception as exc:
            self._deactivate(f"Error saat eksekusi klik: {exc}", MessageLevel.ERROR)
            return False

    def _handle_summary_next_day(self, cfg: BotConfig) -> bool:
        """Wait for Summary panel after quota reached, click Next Day, and reset quota."""
        self._state.telemetry.mark_summary_entered()
        if not self._wait_interruptible(cfg.summary_delay, FishingPhase.WAIT_SUMMARY):
            return False

        next_day_pos, source = self._state.resolve_next_day_pos()
        if next_day_pos is None:
            self._deactivate(
                "Koordinat tombol Next Day tidak ditemukan. Tekan F7 di atas tombol Next Day.",
                MessageLevel.WARN,
            )
            return False

        self._state.set_phase(FishingPhase.CLICK_NEXT_DAY, progress=0.5, remaining=0.0)
        self._mouse.move(next_day_pos)
        self._sleeper(self.CAST_SETTLE_SEC)
        if not self._is_running():
            return False
        self._mouse.click(self.CLICK_HOLD_SEC)

        if not self._wait_interruptible(cfg.next_day_delay, FishingPhase.NEXT_DAY_COOLDOWN):
            return False

        new_day = self._state.telemetry.record_next_day_completed()
        self._state.set_message(
            f"Summary selesai -> Klik Next Day ({source})! Memulai Day #{new_day}.",
            MessageLevel.OK,
        )
        return True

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
        self._state.telemetry.update_reel(ReelStatus.CASTING, elapsed=0.0)
        self._state.set_phase(FishingPhase.CAST, progress=0.0, remaining=0.0)
        self._mouse.move(aim)
        self._sleeper(self.CAST_SETTLE_SEC)
        if not self._is_running():
            return False
        self._mouse.click(self.CLICK_HOLD_SEC)
        self._state.telemetry.update_reel(ReelStatus.WAITING_BITE, elapsed=0.0)
        return True

    def _hook_fish(self, aim: Point, hook_gap: float) -> bool:
        self._state.telemetry.update_reel(ReelStatus.HOOKED, elapsed=0.0)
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
            return self._wait_interruptible(
                duration,
                FishingPhase.HOLD_REEL,
                on_tick=lambda elapsed: self._state.telemetry.update_reel(
                    ReelStatus.REELING, elapsed=elapsed, target=duration
                ),
            )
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
            elapsed = now - start
            progress = elapsed / duration if duration > 0 else 1.0
            self._state.telemetry.update_reel(ReelStatus.REELING, elapsed=elapsed, target=duration)
            self._state.set_phase(FishingPhase.RAPID_REEL, progress=progress, remaining=end - now)
            self._mouse.click(click_hold)
            self._sleeper(max(0.01, interval - click_hold))
        self._state.telemetry.update_reel(ReelStatus.MAX_REEL, elapsed=duration, target=duration)
        return True

    def _wait_interruptible(
        self,
        duration: float,
        phase: FishingPhase,
        on_tick: Optional[Callable[[float], None]] = None,
    ) -> bool:
        start = self._clock()
        end = start + duration
        while not self._stop_event.is_set():
            if not self._state.is_active():
                return False
            game = self._state.get_game_window()
            if game and not self._check_focus(game.hwnd):
                return False
            now = self._clock()
            elapsed = now - start
            remaining = end - now
            if on_tick is not None:
                on_tick(min(elapsed, duration))
            if remaining <= 0:
                self._state.set_phase(phase, progress=1.0, remaining=0.0)
                return True
            progress = elapsed / duration if duration > 0 else 1.0
            self._state.set_phase(phase, progress=progress, remaining=remaining)
            self._sleeper(min(self.POLL_SLICE_SEC, remaining))
        return False
