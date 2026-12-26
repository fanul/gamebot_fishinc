"""Unit tests for adaptive Vision + Fast OCR variable bite, variable reel, and Next Day verification."""

from __future__ import annotations

import threading
import unittest

import numpy as np

from fishinc_bot.application.fishing_cycle import FishingCycleRunner
from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import TimingMode
from fishinc_bot.domain.models import (
    BotConfig,
    GameWindowInfo,
    OcrLine,
    Point,
    RuntimeOptions,
    WindowRect,
)
from tests.fakes import (
    FakeClock,
    FakeConfigRepository,
    FakeMouse,
    FakeScreenTelemetry,
    FakeVision,
    FakeWindowManager,
)


class TestAdaptiveFishingCycle(unittest.TestCase):
    def _build_adaptive_runner(
        self,
        config: BotConfig,
        vision: FakeVision | None = None,
        ocr: FakeScreenTelemetry | None = None,
        clock: FakeClock | None = None,
    ) -> tuple[FishingCycleRunner, FakeMouse, BotStateStore, FakeClock]:
        clk = clock or FakeClock()
        game = GameWindowInfo(hwnd=1001, pid=13300, title="FishingInc", rect=WindowRect(0, 0, 1920, 1080))
        mouse = FakeMouse()
        windows = FakeWindowManager(game=game, foreground_hwnd=1001, cursor=Point(600, 400))
        repo = FakeConfigRepository(config)
        state = BotStateStore(
            config=repo.load(),
            config_repo=repo,
            options=RuntimeOptions(focus_check=True, ocr_enabled=(ocr is not None)),
            clock=clk.monotonic,
        )
        state.set_game_window(game)
        state.activate("adaptive test")
        runner = FishingCycleRunner(
            mouse=mouse,
            windows=windows,
            state=state,
            stop_event=threading.Event(),
            vision=vision,
            telemetry_port=ocr,
            clock=clk.monotonic,
            sleeper=clk.sleep,
        )
        return runner, mouse, state, clk

    def test_variable_bite_by_motion_and_fast_small_fish_release_by_ocr(self) -> None:
        clock = FakeClock()
        calm_patch = np.full((32, 32), 40.0, dtype=np.float32)
        splash_patch_a = np.full((32, 32), 120.0, dtype=np.float32)
        splash_patch_b = np.full((32, 32), 20.0, dtype=np.float32)
        toggle = {"n": 0}

        def bobber_fn(now: float) -> np.ndarray:
            # Calm water until t=0.65s, then alternating splash frames trigger motion detector
            if now < 0.65:
                return calm_patch
            toggle["n"] += 1
            return splash_patch_a if (toggle["n"] % 2 == 1) else splash_patch_b

        def ocr_fn(now: float, _region) -> list[OcrLine]:
            # Small fish caught quickly around t=1.65s (~0.9s of reeling)
            if now >= 1.65:
                return [OcrLine("+$15 Common", 850, 400, 180, 36)]
            return [OcrLine("$100", 40, 20, 90, 30)]

        cfg = BotConfig(
            timing_mode=TimingMode.ADAPTIVE,
            bite_min_delay=0.35,
            bite_max_wait=4.5,
            hold_min_duration=0.70,
            hold_max_duration=7.0,
            cycle_delay=0.2,
            abs_pos=Point(600, 400),
        )
        vision = FakeVision(bobber_fn=bobber_fn, clock=clock)
        ocr = FakeScreenTelemetry(scripted=ocr_fn, clock=clock)
        runner, mouse, state, clock = self._build_adaptive_runner(cfg, vision=vision, ocr=ocr, clock=clock)

        ok = runner.execute_cycle()

        self.assertTrue(ok)
        self.assertFalse(mouse.is_down)
        snap = state.snapshot(Point(0, 0))
        self.assertEqual(snap.telemetry.bite_trigger_source, "MOTION")
        self.assertLess(snap.telemetry.last_bite_sec, 1.2)
        self.assertEqual(snap.telemetry.reel_stop_source, "OCR_CATCH")
        self.assertLess(snap.telemetry.last_reel_sec, 2.0)

    def test_large_fish_holds_longer_until_screen_returns_to_idle_pond(self) -> None:
        clock = FakeClock()
        idle_thumb = np.full((30, 50), 50.0, dtype=np.float32)
        reel_thumb = np.full((30, 50), 140.0, dtype=np.float32)

        def thumb_fn(now: float) -> np.ndarray:
            # Idle before cast, active reel UI from t=1.2s..5.0s, then back to idle pond
            if now < 1.0 or now >= 5.0:
                return idle_thumb
            return reel_thumb

        def ocr_fn(now: float, _region) -> list[OcrLine]:
            if 0.85 <= now < 1.1:
                return [OcrLine("BITE!", 900, 300, 90, 36)]
            return [OcrLine("$200", 40, 20, 90, 30)]

        cfg = BotConfig(
            timing_mode=TimingMode.ADAPTIVE,
            bite_min_delay=0.35,
            bite_max_wait=4.5,
            hold_min_duration=0.70,
            hold_max_duration=7.0,
            cycle_delay=0.2,
            abs_pos=Point(600, 400),
        )
        vision = FakeVision(thumb_fn=thumb_fn, clock=clock)
        ocr = FakeScreenTelemetry(scripted=ocr_fn, clock=clock)
        runner, mouse, state, clock = self._build_adaptive_runner(cfg, vision=vision, ocr=ocr, clock=clock)

        ok = runner.execute_cycle()

        self.assertTrue(ok)
        self.assertFalse(mouse.is_down)
        snap = state.snapshot(Point(0, 0))
        self.assertEqual(snap.telemetry.bite_trigger_source, "OCR")
        self.assertEqual(snap.telemetry.reel_stop_source, "IDLE_MATCH")
        # Held >3.5s for heavy fish without timing out at 7.0s
        self.assertGreater(snap.telemetry.last_reel_sec, 3.5)
        self.assertLess(snap.telemetry.last_reel_sec, 5.5)

    def test_summary_next_day_verifies_dismissal_and_retries_if_first_click_missed(self) -> None:
        clock = FakeClock()
        clicks_seen = {"count": 0}

        def ocr_fn(_now: float, _region) -> list[OcrLine]:
            # Summary stays visible until the 2nd Next Day click lands
            if clicks_seen["count"] < 2:
                return [
                    OcrLine("Daily Summary", 820, 200, 260, 40),
                    OcrLine("Next Day", 880, 820, 160, 44),
                ]
            return [OcrLine("Day 2", 1700, 20, 90, 30), OcrLine("0/4", 930, 80, 60, 32)]

        cfg = BotConfig(
            timing_mode=TimingMode.ADAPTIVE,
            day_quota=4,
            summary_max_wait=2.0,
            auto_next_day=True,
            abs_pos=Point(600, 400),
        )
        ocr = FakeScreenTelemetry(scripted=ocr_fn, clock=clock)
        runner, mouse, state, clock = self._build_adaptive_runner(cfg, ocr=ocr, clock=clock)
        state.telemetry.mark_summary_entered()

        orig_click = mouse.click

        def counting_click(hold_sec: float = 0.045) -> None:
            clicks_seen["count"] += 1
            orig_click(hold_sec)

        mouse.click = counting_click  # type: ignore[method-assign]

        ok = runner.execute_cycle()

        self.assertTrue(ok)
        self.assertEqual(clicks_seen["count"], 2)
        snap = state.snapshot(Point(0, 0))
        self.assertEqual(snap.telemetry.days_completed, 1)
        self.assertEqual(snap.telemetry.quota_done, 0)
        self.assertIn(("move", Point(960, 842)), mouse.events)


if __name__ == "__main__":
    unittest.main()
