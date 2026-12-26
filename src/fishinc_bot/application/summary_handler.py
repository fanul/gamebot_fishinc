"""Dedicated handler for Step 5 & 6: Summary dashboard wait, Next Day click, and OCR verify."""

from __future__ import annotations

import time
from typing import Callable

from fishinc_bot.application.adaptive_sensors import AdaptiveSensorSuite, SUMMARY_OCR_REGION
from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import FishingPhase, MessageLevel, TimingMode
from fishinc_bot.domain.models import BotConfig, GameWindowInfo
from fishinc_bot.domain.ports import MousePort


class SummaryTransitionHandler:
    """Waits for the End-of-Day Summary dashboard, clicks Next Day, and verifies dismissal."""

    MAX_RETRIES = 2
    SETTLE_SEC = 0.025
    CLICK_HOLD_SEC = 0.04

    def __init__(
        self,
        mouse: MousePort,
        state: BotStateStore,
        sensors: AdaptiveSensorSuite,
        wait_interruptible: Callable[[float, FishingPhase], bool],
        check_ready: Callable[[], bool],
        deactivate: Callable[[str, MessageLevel], None],
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._mouse = mouse
        self._state = state
        self._sensors = sensors
        self._wait_interruptible = wait_interruptible
        self._check_ready = check_ready
        self._deactivate = deactivate
        self._sleeper = sleeper

    def execute(self, game: GameWindowInfo, cfg: BotConfig) -> bool:
        """Run Step 5 (Summary wait) and Step 6 (verified Next Day click)."""
        self._state.telemetry.mark_summary_entered()

        if cfg.timing_mode == TimingMode.ADAPTIVE and self._sensors.can_use_ocr():
            ok, ocr_found = self._sensors.wait_for_summary_panel(game, cfg)
            if not ok:
                return False
            if not ocr_found and not self._wait_interruptible(cfg.summary_delay, FishingPhase.WAIT_SUMMARY):
                return False
        else:
            if not self._wait_interruptible(cfg.summary_delay, FishingPhase.WAIT_SUMMARY):
                return False

        source = "DEFAULT"
        for attempt in range(self.MAX_RETRIES + 1):
            next_day_pos, source = self._state.resolve_next_day_pos()
            if next_day_pos is None:
                self._deactivate(
                    "Koordinat tombol Next Day tidak ditemukan. Tekan F7 di atas tombol Next Day.",
                    MessageLevel.WARN,
                )
                return False

            self._state.set_phase(FishingPhase.CLICK_NEXT_DAY, progress=0.5, remaining=0.0)
            self._mouse.move(next_day_pos)
            self._sleeper(self.SETTLE_SEC)
            if not self._check_ready():
                return False
            self._mouse.click(self.CLICK_HOLD_SEC)

            verify_wait = 0.35 if self._sensors.can_use_ocr() else cfg.next_day_delay
            if not self._wait_interruptible(verify_wait, FishingPhase.NEXT_DAY_COOLDOWN):
                return False

            if not self._sensors.can_use_ocr() or attempt == self.MAX_RETRIES:
                break
            parsed = self._sensors.scan_fast_ocr(game, region=SUMMARY_OCR_REGION)
            if parsed is None or not parsed.summary_visible:
                break

        new_day = self._state.telemetry.record_next_day_completed()
        self._state.set_message(
            f"Summary -> Next Day ({source}) terverifikasi! Memulai Day #{new_day}.",
            MessageLevel.OK,
        )
        return True
