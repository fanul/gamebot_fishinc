"""Adaptive Vision + Fast OCR sensors for variable bite, variable reel, and Summary sync."""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import FishingPhase, ReelStatus
from fishinc_bot.domain.models import BotConfig, GameWindowInfo, Point
from fishinc_bot.domain.ports import ScreenTelemetryPort, VisionPort
from fishinc_bot.domain.telemetry_parser import ParsedScreenTelemetry, parse_ocr_lines

BITE_OCR_REGION = (0.15, 0.05, 0.85, 0.85)
REEL_OCR_REGION = (0.10, 0.02, 0.90, 0.90)
SUMMARY_OCR_REGION = (0.10, 0.08, 0.90, 0.95)


class AdaptiveSensorSuite:
    """Combines ~28Hz bobber/thumbnail pixel sensing with ~40ms ROI Fast OCR."""

    BITE_POLL_SEC = 0.035
    BITE_OCR_INTERVAL_SEC = 0.16
    REEL_POLL_SEC = 0.055
    REEL_OCR_INTERVAL_SEC = 0.17
    SUMMARY_OCR_INTERVAL_SEC = 0.14

    def __init__(
        self,
        state: BotStateStore,
        stop_event: threading.Event,
        check_ready: Callable[[], bool],
        vision: Optional[VisionPort] = None,
        telemetry_port: Optional[ScreenTelemetryPort] = None,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._state = state
        self._stop_event = stop_event
        self._check_ready = check_ready
        self._vision = vision
        self._ocr = telemetry_port
        self._clock = clock
        self._sleeper = sleeper

    def can_use_ocr(self) -> bool:
        return self._ocr is not None and self._state.options.ocr_enabled

    def scan_fast_ocr(
        self,
        game: GameWindowInfo,
        region: Optional[tuple[float, float, float, float]] = None,
    ) -> Optional[ParsedScreenTelemetry]:
        if not self.can_use_ocr() or self._ocr is None:
            return None
        lines = self._ocr.capture_ocr_lines(game, region=region)
        if lines is None:
            return None
        parsed = parse_ocr_lines(lines, game.rect)
        self._state.telemetry.apply_ocr(parsed, latency_ms=self._ocr.last_latency_ms)
        return parsed

    def capture_idle_thumb(self, game: GameWindowInfo) -> Optional[object]:
        if self._vision is None:
            return None
        return self._vision.capture_window_thumb(game)

    def wait_for_bite(
        self,
        game: GameWindowInfo,
        aim: Point,
        cfg: BotConfig,
    ) -> tuple[bool, float, str]:
        """
        Wait dynamically until a fish bites using bobber splash motion + Fast OCR.
        Returns (should_hook, elapsed_sec, trigger_source).
        """
        start = self._clock()
        deadline = start + cfg.bite_max_wait

        # Phase A: settle cast ripple before arming bite detector
        while self._clock() - start < cfg.bite_min_delay:
            if not self._check_ready():
                return (False, self._clock() - start, "ABORT")
            elapsed = self._clock() - start
            self._state.set_phase(
                FishingPhase.WAIT_BITE,
                progress=min(1.0, elapsed / cfg.bite_max_wait),
                remaining=max(0.0, deadline - self._clock()),
            )
            self._sleeper(min(0.02, max(0.005, cfg.bite_min_delay - elapsed)))

        prev_patch = self._vision.capture_bobber_patch(game, aim) if self._vision else None
        cal_mads: list[float] = []
        cal_spikes: list[float] = []
        consecutive_hits = 0
        last_ocr_ts = 0.0

        while not self._stop_event.is_set():
            if not self._check_ready():
                return (False, self._clock() - start, "ABORT")
            now = self._clock()
            elapsed = now - start
            remaining = deadline - now
            self._state.set_phase(
                FishingPhase.WAIT_BITE,
                progress=min(1.0, elapsed / cfg.bite_max_wait),
                remaining=max(0.0, remaining),
            )
            if remaining <= 0:
                return (True, elapsed, "TIMEOUT")

            # Fast OCR check for bite alert or unexpected Summary screen
            if self.can_use_ocr() and (now - last_ocr_ts) >= self.BITE_OCR_INTERVAL_SEC:
                last_ocr_ts = now
                parsed = self.scan_fast_ocr(game, region=BITE_OCR_REGION)
                if parsed is not None:
                    if parsed.summary_visible:
                        return (False, elapsed, "SUMMARY")
                    if parsed.bite_prompt_detected:
                        return (True, elapsed, "OCR")

            # High-frequency bobber splash/motion detection
            if self._vision is not None:
                patch = self._vision.capture_bobber_patch(game, aim)
                if patch is not None and prev_patch is not None:
                    mad, spike = self._vision.frame_diff_stats(prev_patch, patch)
                    if len(cal_mads) < 3:
                        cal_mads.append(mad)
                        cal_spikes.append(spike)
                    else:
                        base_mad = sorted(cal_mads)[len(cal_mads) // 2]
                        base_spike = sorted(cal_spikes)[len(cal_spikes) // 2]
                        mad_thresh = max(7.5, base_mad * cfg.bite_sensitivity)
                        spike_thresh = max(0.06, base_spike * 3.0)
                        if mad >= mad_thresh or spike >= spike_thresh:
                            consecutive_hits += 1
                            if consecutive_hits >= 2:
                                return (True, elapsed, "MOTION")
                        else:
                            consecutive_hits = 0
                prev_patch = patch

            self._sleeper(min(self.BITE_POLL_SEC, max(0.005, remaining)))
        return (False, self._clock() - start, "ABORT")

    def monitor_reel_until_done(
        self,
        game: GameWindowInfo,
        cfg: BotConfig,
        idle_thumb: Optional[object],
        pre_cast_quota: int,
        phase: FishingPhase,
        step_action: Optional[Callable[[], None]] = None,
    ) -> tuple[bool, float, str]:
        """
        Monitor variable-length reeling (small fish fast, large fish longer) via OCR & vision.
        Returns (completed, elapsed_sec, stop_source).
        """
        start = self._clock()
        deadline = start + cfg.hold_max_duration
        last_ocr_ts = start
        diverged = False
        idle_matches = 0

        while not self._stop_event.is_set():
            if not self._check_ready():
                return (False, self._clock() - start, "ABORT")
            now = self._clock()
            elapsed = now - start
            remaining = deadline - now
            self._state.telemetry.update_reel(
                ReelStatus.REELING, elapsed=elapsed, target=cfg.hold_max_duration
            )
            self._state.set_phase(
                phase,
                progress=min(1.0, elapsed / cfg.hold_max_duration),
                remaining=max(0.0, remaining),
            )
            if remaining <= 0:
                self._state.telemetry.update_reel(
                    ReelStatus.MAX_REEL, elapsed=cfg.hold_max_duration, target=cfg.hold_max_duration
                )
                return (True, elapsed, "MAX_HOLD")

            if step_action is not None:
                step_action()

            if elapsed >= cfg.hold_min_duration:
                if self.can_use_ocr() and (now - last_ocr_ts) >= self.REEL_OCR_INTERVAL_SEC:
                    last_ocr_ts = now
                    parsed = self.scan_fast_ocr(game, region=REEL_OCR_REGION)
                    if parsed is not None:
                        if parsed.summary_visible:
                            return (True, elapsed, "OCR_SUMMARY")
                        if parsed.catch_detected:
                            return (True, elapsed, "OCR_CATCH")
                        if parsed.quota_done is not None and parsed.quota_done > pre_cast_quota:
                            return (True, elapsed, "OCR_QUOTA")

                if self._vision is not None and idle_thumb is not None:
                    thumb = self._vision.capture_window_thumb(game)
                    if thumb is not None:
                        mad, _ = self._vision.frame_diff_stats(idle_thumb, thumb)
                        if mad >= 8.5:
                            diverged = True
                            idle_matches = 0
                        elif diverged and mad <= 5.2:
                            idle_matches += 1
                            if idle_matches >= 2:
                                return (True, elapsed, "IDLE_MATCH")

            if step_action is None:
                self._sleeper(min(self.REEL_POLL_SEC, max(0.01, remaining)))
        return (False, self._clock() - start, "ABORT")

    def wait_for_summary_panel(self, game: GameWindowInfo, cfg: BotConfig) -> tuple[bool, bool]:
        """Poll Fast OCR until Summary / Next Day appears (or fallback delay elapses)."""
        if not self.can_use_ocr():
            return (True, False)
        start = self._clock()
        deadline = start + cfg.summary_max_wait
        while not self._stop_event.is_set():
            if not self._check_ready():
                return (False, False)
            now = self._clock()
            remaining = deadline - now
            self._state.set_phase(
                FishingPhase.WAIT_SUMMARY,
                progress=min(1.0, (now - start) / cfg.summary_max_wait),
                remaining=max(0.0, remaining),
            )
            parsed = self.scan_fast_ocr(game, region=SUMMARY_OCR_REGION)
            if parsed is not None and (parsed.summary_visible or parsed.next_day_rel_pos is not None):
                return (True, True)
            if remaining <= 0:
                return (True, False)
            self._sleeper(min(self.SUMMARY_OCR_INTERVAL_SEC, max(0.02, remaining)))
        return (False, False)
