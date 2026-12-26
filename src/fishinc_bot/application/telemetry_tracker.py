"""Thread-safe telemetry aggregator combining adaptive cycle metrics and Fast OCR."""

from __future__ import annotations

import threading
from typing import Optional

from fishinc_bot.domain.enums import ReelStatus, ScreenState
from fishinc_bot.domain.models import Point, TelemetrySnapshot
from fishinc_bot.domain.telemetry_parser import ParsedScreenTelemetry


class TelemetryTracker:
    """Tracks money, daily quota, reel/max-reel, bite/reel timings, and OCR screen state."""

    def __init__(self, day_quota: int = 4, reel_target: float = 3.0) -> None:
        self._lock = threading.Lock()
        self._money_text = "--"
        self._money_value: Optional[float] = None
        self._initial_money: Optional[float] = None
        self._day_number = 1
        self._quota_done = 0
        self._quota_total = max(1, day_quota)
        self._reel_status = ReelStatus.IDLE
        self._reel_elapsed = 0.0
        self._reel_target = reel_target
        self._max_reel_recorded = 0.0
        self._reel_fill_pct = 0.0
        self._last_catch_status = "STANDBY"
        self._total_caught = 0
        self._days_completed = 0
        self._summary_visible = False
        self._ocr_next_day_rel_pos: Optional[Point] = None
        self._ocr_active = False
        self._ocr_latency_ms = 0.0
        self._screen_state = ScreenState.UNKNOWN
        self._last_bite_sec = 0.0
        self._bite_trigger_source = "--"
        self._last_reel_sec = 0.0
        self._reel_stop_source = "--"

    def set_ocr_active(self, active: bool, latency_ms: float = 0.0) -> None:
        with self._lock:
            self._ocr_active = active
            if latency_ms > 0:
                self._ocr_latency_ms = latency_ms

    def set_reel_target(self, target_sec: float) -> None:
        with self._lock:
            self._reel_target = max(0.25, target_sec)

    def set_day_quota(self, quota: int) -> None:
        with self._lock:
            self._quota_total = max(1, quota)

    def get_quota_done(self) -> int:
        with self._lock:
            return self._quota_done

    def record_bite_metrics(self, elapsed_sec: float, source: str) -> None:
        with self._lock:
            self._last_bite_sec = round(max(0.0, elapsed_sec), 2)
            self._bite_trigger_source = source

    def record_reel_metrics(self, elapsed_sec: float, source: str) -> None:
        with self._lock:
            val = round(max(0.0, elapsed_sec), 2)
            self._last_reel_sec = val
            self._reel_stop_source = source
            if val > self._max_reel_recorded:
                self._max_reel_recorded = val

    def update_reel(self, status: ReelStatus, elapsed: float = 0.0, target: Optional[float] = None) -> None:
        with self._lock:
            self._reel_status = status
            self._reel_elapsed = max(0.0, elapsed)
            if target is not None:
                self._reel_target = max(0.25, target)
            if self._reel_elapsed > self._max_reel_recorded:
                self._max_reel_recorded = round(self._reel_elapsed, 2)
            if status in (ReelStatus.REELING, ReelStatus.MAX_REEL) and self._reel_target > 0:
                self._reel_fill_pct = min(100.0, (self._reel_elapsed / self._reel_target) * 100.0)
                if self._reel_fill_pct >= 98.0:
                    self._reel_status = ReelStatus.MAX_REEL
            elif status == ReelStatus.CAUGHT:
                self._reel_fill_pct = 100.0
            else:
                self._reel_fill_pct = 0.0

    def record_catch_cycle(self) -> tuple[int, int]:
        """Increment catch count and daily quota, returning (quota_done, quota_total)."""
        with self._lock:
            self._total_caught += 1
            self._quota_done = min(self._quota_total, self._quota_done + 1)
            self._reel_status = ReelStatus.CAUGHT
            self._reel_fill_pct = 100.0
            if self._last_catch_status in ("STANDBY", "MENARIK...", "PANEL SUMMARY"):
                self._last_catch_status = "TERTANGKAP ✓"
            return (self._quota_done, self._quota_total)

    def mark_summary_entered(self) -> None:
        with self._lock:
            self._summary_visible = True
            self._screen_state = ScreenState.SUMMARY_DASHBOARD
            self._reel_status = ReelStatus.SUMMARY
            self._last_catch_status = "SUMMARY (Next Day)"

    def record_next_day_completed(self) -> int:
        """Advance day counter, reset daily quota, and return new day number."""
        with self._lock:
            self._days_completed += 1
            self._day_number += 1
            self._quota_done = 0
            self._summary_visible = False
            self._ocr_next_day_rel_pos = None
            self._screen_state = ScreenState.IDLE_POND
            self._reel_status = ReelStatus.IDLE
            self._reel_elapsed = 0.0
            self._reel_fill_pct = 0.0
            return self._day_number

    def should_trigger_next_day(self) -> bool:
        with self._lock:
            return self._summary_visible or self._quota_done >= self._quota_total

    def is_summary_visible(self) -> bool:
        with self._lock:
            return self._summary_visible

    def get_ocr_next_day_rel_pos(self) -> Optional[Point]:
        with self._lock:
            return self._ocr_next_day_rel_pos

    def apply_ocr(self, parsed: ParsedScreenTelemetry, latency_ms: float = 0.0) -> None:
        with self._lock:
            self._ocr_active = True
            if latency_ms > 0:
                self._ocr_latency_ms = latency_ms
            if parsed.screen_state != ScreenState.UNKNOWN:
                self._screen_state = parsed.screen_state
            if parsed.money_text is not None:
                self._money_text = parsed.money_text
            if parsed.money_value is not None:
                if self._initial_money is None:
                    self._initial_money = parsed.money_value
                self._money_value = parsed.money_value
            if parsed.quota_done is not None and parsed.quota_total is not None:
                self._quota_done = parsed.quota_done
                self._quota_total = parsed.quota_total
            elif parsed.casts_remaining is not None and 0 <= parsed.casts_remaining <= self._quota_total:
                self._quota_done = self._quota_total - parsed.casts_remaining
            if parsed.day_number is not None:
                self._day_number = parsed.day_number
            self._summary_visible = parsed.summary_visible
            if parsed.next_day_rel_pos is not None:
                self._ocr_next_day_rel_pos = parsed.next_day_rel_pos
            if parsed.catch_note is not None:
                self._last_catch_status = parsed.catch_note
            if parsed.max_reel_detected:
                self._reel_status = ReelStatus.MAX_REEL
                self._reel_fill_pct = 100.0

    def snapshot(self, next_day_source: str) -> TelemetrySnapshot:
        with self._lock:
            delta = 0.0
            if self._money_value is not None and self._initial_money is not None:
                delta = self._money_value - self._initial_money
            return TelemetrySnapshot(
                money_text=self._money_text,
                money_value=self._money_value,
                money_delta=delta,
                day_number=self._day_number,
                quota_done=self._quota_done,
                quota_total=self._quota_total,
                reel_status=self._reel_status,
                reel_elapsed=self._reel_elapsed,
                reel_target=self._reel_target,
                max_reel_recorded=self._max_reel_recorded,
                reel_fill_pct=self._reel_fill_pct,
                last_catch_status=self._last_catch_status,
                total_caught=self._total_caught,
                days_completed=self._days_completed,
                summary_visible=self._summary_visible,
                next_day_source=next_day_source,
                ocr_active=self._ocr_active,
                ocr_latency_ms=self._ocr_latency_ms,
                screen_state=self._screen_state,
                last_bite_sec=self._last_bite_sec,
                bite_trigger_source=self._bite_trigger_source,
                last_reel_sec=self._last_reel_sec,
                reel_stop_source=self._reel_stop_source,
            )
