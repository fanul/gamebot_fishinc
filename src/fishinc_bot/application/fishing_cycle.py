"""6-step Fishing Inc cycle executor: Idle -> Cast/Bite -> Hook -> Variable Reel -> Summary -> Next Day."""

from __future__ import annotations

import random
import threading
import time
from typing import Callable, Optional

from fishinc_bot.application.adaptive_sensors import AdaptiveSensorSuite
from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.application.summary_handler import SummaryTransitionHandler
from fishinc_bot.domain.enums import FishingPhase, MessageLevel, ReelMode, ReelStatus, TimingMode
from fishinc_bot.domain.models import BotConfig, GameWindowInfo, Point
from fishinc_bot.domain.ports import (
    MousePort,
    ScreenTelemetryPort,
    VisionPort,
    WindowManagerPort,
)


class FishingCycleRunner:
    """Executes interruptible Fishing Inc cycles with adaptive Vision + Fast OCR sync."""

    POLL_SLICE_SEC = 0.02
    CAST_SETTLE_SEC = 0.025
    CLICK_HOLD_SEC = 0.04
    NEXT_DAY_MAX_RETRIES = 2

    def __init__(
        self,
        mouse: MousePort,
        windows: WindowManagerPort,
        state: BotStateStore,
        stop_event: threading.Event,
        vision: Optional[VisionPort] = None,
        telemetry_port: Optional[ScreenTelemetryPort] = None,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._mouse = mouse
        self._windows = windows
        self._state = state
        self._stop_event = stop_event
        self._clock = clock
        self._sleeper = sleeper
        self._sensors = AdaptiveSensorSuite(
            state=state,
            stop_event=stop_event,
            check_ready=self._is_running_and_focused,
            vision=vision,
            telemetry_port=telemetry_port,
            clock=clock,
            sleeper=sleeper,
        )
        self._summary = SummaryTransitionHandler(
            mouse=mouse,
            state=state,
            sensors=self._sensors,
            wait_interruptible=self._wait_interruptible,
            check_ready=self._is_running_and_focused,
            deactivate=self._deactivate,
            sleeper=sleeper,
        )

    def execute_cycle(self) -> bool:
        """
        Execute one step of the 6-step Fishing Inc loop:
          1. Idle ready -> 2. Cast & Wait Bite -> 3. Bite Click ->
          4. Variable Reel Hold (until 4x quota empty) -> 5. Summary Wait -> 6. Next Day Click.
        """
        game = self._ensure_game_ready()
        if game is None:
            return False

        cfg = self._state.get_config_copy()

        # Step 1 guard: if Summary dashboard is already open, jump directly to Step 5/6
        if cfg.auto_next_day and self._state.telemetry.should_trigger_next_day():
            return self._handle_summary_next_day(game, cfg)

        target = self._state.resolve_target_pos()
        if target is None:
            self._deactivate("Koordinat target tidak valid.", MessageLevel.ERROR)
            return False

        aim = self._apply_jitter(target, cfg.jitter)
        use_adaptive = cfg.timing_mode == TimingMode.ADAPTIVE and (
            self._sensors.can_use_ocr() or self._sensors._vision is not None
        )
        idle_thumb = self._sensors.capture_idle_thumb(game) if use_adaptive else None
        pre_cast_quota = self._state.telemetry.get_quota_done()

        try:
            # Step 2: Cast & wait dynamically (or fixed) for fish bite
            if not self._cast_line(aim):
                return False

            ok_bite, bite_sec, bite_src = self._wait_for_bite_step(game, aim, cfg, use_adaptive)
            if bite_src == "SUMMARY" and cfg.auto_next_day:
                return self._handle_summary_next_day(game, cfg)
            if not ok_bite:
                return False
            self._state.telemetry.record_bite_metrics(bite_sec, bite_src)

            # Step 3: Instant Bite Click (Hook!)
            if not self._hook_fish(aim, cfg.hook_to_hold_delay):
                return False

            # Step 4: Variable Reel Hold (small fish fast, big fish longer)
            ok_reel, reel_sec, reel_src = self._reel_fish(
                game, cfg, use_adaptive, idle_thumb, pre_cast_quota
            )
            if not ok_reel:
                return False
            self._state.telemetry.record_reel_metrics(reel_sec, reel_src)

            quota_done, quota_total = self._state.increment_cycles()
            if cfg.auto_next_day and (
                reel_src == "OCR_SUMMARY"
                or quota_done >= quota_total
                or self._state.telemetry.should_trigger_next_day()
            ):
                return self._handle_summary_next_day(game, cfg)

            return self._wait_interruptible(cfg.cycle_delay, FishingPhase.COOLDOWN)
        except Exception as exc:
            self._deactivate(f"Error saat eksekusi klik: {exc}", MessageLevel.ERROR)
            return False

    def _wait_for_bite_step(
        self,
        game: GameWindowInfo,
        aim: Point,
        cfg: BotConfig,
        use_adaptive: bool,
    ) -> tuple[bool, float, str]:
        if use_adaptive:
            return self._sensors.wait_for_bite(game, aim, cfg)
        ok = self._wait_interruptible(cfg.bite_delay, FishingPhase.WAIT_BITE)
        return (ok, cfg.bite_delay, "FIXED")

    def _reel_fish(
        self,
        game: GameWindowInfo,
        cfg: BotConfig,
        use_adaptive: bool,
        idle_thumb: Optional[object],
        pre_cast_quota: int,
    ) -> tuple[bool, float, str]:
        if cfg.reel_mode == ReelMode.RAPID:
            if use_adaptive:
                return self._sensors.monitor_reel_until_done(
                    game=game,
                    cfg=cfg,
                    idle_thumb=idle_thumb,
                    pre_cast_quota=pre_cast_quota,
                    phase=FishingPhase.RAPID_REEL,
                    step_action=lambda: self._rapid_click_step(cfg.rapid_interval),
                )
            return self._fixed_rapid_reel(cfg.hold_duration, cfg.rapid_interval)

        self._mouse.left_down()
        try:
            if use_adaptive:
                return self._sensors.monitor_reel_until_done(
                    game=game,
                    cfg=cfg,
                    idle_thumb=idle_thumb,
                    pre_cast_quota=pre_cast_quota,
                    phase=FishingPhase.HOLD_REEL,
                )
            ok = self._wait_interruptible(
                cfg.hold_duration,
                FishingPhase.HOLD_REEL,
                on_tick=lambda elapsed: self._state.telemetry.update_reel(
                    ReelStatus.REELING, elapsed=elapsed, target=cfg.hold_duration
                ),
            )
            return (ok, cfg.hold_duration, "FIXED")
        finally:
            self._mouse.left_up()

    def _rapid_click_step(self, interval: float) -> None:
        click_hold = 0.025
        self._mouse.click(click_hold)
        self._sleeper(max(0.01, interval - click_hold))

    def _fixed_rapid_reel(self, duration: float, interval: float) -> tuple[bool, float, str]:
        start = self._clock()
        end = start + duration
        while self._clock() < end:
            if not self._is_running_and_focused():
                return (False, self._clock() - start, "ABORT")
            now = self._clock()
            elapsed = now - start
            self._state.telemetry.update_reel(ReelStatus.REELING, elapsed=elapsed, target=duration)
            self._state.set_phase(
                FishingPhase.RAPID_REEL,
                progress=min(1.0, elapsed / duration) if duration > 0 else 1.0,
                remaining=max(0.0, end - now),
            )
            self._rapid_click_step(interval)
        self._state.telemetry.update_reel(ReelStatus.MAX_REEL, elapsed=duration, target=duration)
        return (True, duration, "FIXED")

    def _handle_summary_next_day(self, game: GameWindowInfo, cfg: BotConfig) -> bool:
        return self._summary.execute(game, cfg)

    def _ensure_game_ready(self) -> Optional[GameWindowInfo]:
        game = self._state.get_game_window()
        if game is None or not self._windows.is_window_valid(game.hwnd):
            refreshed = self._windows.find_game_window()
            self._state.set_game_window(refreshed)
            if refreshed is None:
                self._deactivate("FishingInc.exe tertutup! Bot dihentikan.", MessageLevel.ERROR)
                return None
            game = refreshed

        if not self._check_focus(game.hwnd):
            return None

        rect = self._windows.get_window_rect(game.hwnd)
        if rect is not None:
            self._state.update_game_rect(rect)
            game = self._state.get_game_window() or game
        return game

    def _check_focus(self, game_hwnd: int) -> bool:
        if not self._state.options.focus_check:
            return True
        if self._windows.get_foreground_window() != game_hwnd:
            self._deactivate("Auto-pause: jendela FishingInc kehilangan fokus.", MessageLevel.WARN)
            return False
        return True

    def _is_running_and_focused(self) -> bool:
        if self._stop_event.is_set() or not self._state.is_active():
            return False
        game = self._state.get_game_window()
        if game is not None and not self._check_focus(game.hwnd):
            return False
        return True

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
        if not self._is_running_and_focused():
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

    def _wait_interruptible(
        self,
        duration: float,
        phase: FishingPhase,
        on_tick: Optional[Callable[[float], None]] = None,
    ) -> bool:
        start = self._clock()
        end = start + duration
        while not self._stop_event.is_set():
            if not self._is_running_and_focused():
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
