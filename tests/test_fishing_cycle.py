"""Unit tests for FishingCycleRunner execution order, hold safety, and focus guard."""

from __future__ import annotations

import threading
import unittest

from fishinc_bot.application.fishing_cycle import FishingCycleRunner
from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import ReelMode
from fishinc_bot.domain.models import BotConfig, GameWindowInfo, Point, RuntimeOptions, WindowRect
from tests.fakes import FakeClock, FakeConfigRepository, FakeMouse, FakeWindowManager


class TestFishingCycleRunner(unittest.TestCase):
    def _build_harness(
        self,
        config: BotConfig | None = None,
        focus_check: bool = True,
    ) -> tuple[FishingCycleRunner, FakeMouse, FakeWindowManager, BotStateStore, FakeClock, threading.Event]:
        game = GameWindowInfo(
            hwnd=1001,
            pid=13300,
            title="FishingInc",
            rect=WindowRect(0, 0, 1920, 1080),
        )
        clock = FakeClock()
        mouse = FakeMouse()
        windows = FakeWindowManager(game=game, foreground_hwnd=1001, cursor=Point(600, 400))
        repo = FakeConfigRepository(config or BotConfig(abs_pos=Point(600, 400)))
        state = BotStateStore(
            config=repo.load(),
            config_repo=repo,
            options=RuntimeOptions(focus_check=focus_check),
            clock=clock.monotonic,
        )
        state.set_game_window(game)
        state.activate("test active")
        stop_event = threading.Event()
        runner = FishingCycleRunner(
            mouse=mouse,
            windows=windows,
            state=state,
            stop_event=stop_event,
            clock=clock.monotonic,
            sleeper=clock.sleep,
        )
        return runner, mouse, windows, state, clock, stop_event

    def test_hold_mode_executes_cast_bite_hook_hold_cooldown_in_order(self) -> None:
        runner, mouse, _win, state, clock, _stop = self._build_harness(
            BotConfig(
                bite_delay=1.0,
                hook_to_hold_delay=0.10,
                hold_duration=3.0,
                cycle_delay=0.5,
                reel_mode=ReelMode.HOLD,
                abs_pos=Point(600, 400),
            )
        )

        completed = runner.execute_cycle()

        self.assertTrue(completed)
        self.assertFalse(mouse.is_down)
        self.assertEqual(state.snapshot(Point(0, 0)).cycles, 1)
        event_names = [name for name, _ in mouse.events]
        self.assertEqual(event_names, ["move", "click", "move", "click", "down", "up"])
        # Total virtual time should cover settle + bite + hook_gap + hold + cooldown (~4.63s)
        self.assertGreaterEqual(clock.now, 4.6)

    def test_rapid_mode_sends_multiple_clicks_without_sticking_button(self) -> None:
        runner, mouse, _win, state, _clock, _stop = self._build_harness(
            BotConfig(
                bite_delay=0.2,
                hook_to_hold_delay=0.05,
                hold_duration=0.3,
                cycle_delay=0.1,
                reel_mode=ReelMode.RAPID,
                rapid_interval=0.06,
                abs_pos=Point(600, 400),
            )
        )

        completed = runner.execute_cycle()

        self.assertTrue(completed)
        self.assertFalse(mouse.is_down)
        clicks = [ev for ev in mouse.events if ev[0] == "click"]
        # 1 cast + 1 hook + multiple rapid reel clicks
        self.assertGreaterEqual(len(clicks), 5)
        self.assertEqual(state.snapshot(Point(0, 0)).cycles, 1)

    def test_focus_loss_mid_hold_releases_mouse_and_auto_pauses(self) -> None:
        runner, mouse, windows, state, clock, _stop = self._build_harness(
            BotConfig(bite_delay=0.2, hold_duration=2.0, abs_pos=Point(600, 400)),
            focus_check=True,
        )

        def _lose_focus_during_hold(now: float) -> None:
            if mouse.is_down and now >= 0.5:
                windows.foreground_hwnd = 9999  # Simulated Alt+Tab

        clock.on_sleep = _lose_focus_during_hold

        completed = runner.execute_cycle()

        self.assertFalse(completed)
        self.assertFalse(mouse.is_down)
        self.assertFalse(state.is_active())
        self.assertIn("kehilangan fokus", state.snapshot(Point(0, 0)).message)

    def test_four_cycles_trigger_summary_and_click_next_day_then_reset_quota(self) -> None:
        next_day_btn = Point(960, 840)
        runner, mouse, _win, state, _clock, _stop = self._build_harness(
            BotConfig(
                bite_delay=0.2,
                hook_to_hold_delay=0.05,
                hold_duration=1.5,
                cycle_delay=0.1,
                day_quota=4,
                summary_delay=0.3,
                next_day_delay=0.2,
                auto_next_day=True,
                abs_pos=Point(600, 400),
                next_day_locked=True,
                next_day_abs_pos=next_day_btn,
                next_day_rel_pos=next_day_btn,
            )
        )

        for idx in range(4):
            ok = runner.execute_cycle()
            self.assertTrue(ok, f"Cycle {idx + 1} failed")

        snap = state.snapshot(Point(0, 0))
        self.assertEqual(snap.cycles, 4)
        self.assertEqual(snap.telemetry.total_caught, 4)
        self.assertEqual(snap.telemetry.days_completed, 1)
        self.assertEqual(snap.telemetry.day_number, 2)
        self.assertEqual(snap.telemetry.quota_done, 0)
        self.assertGreaterEqual(snap.telemetry.max_reel_recorded, 1.5)
        self.assertIn(("move", next_day_btn), mouse.events)


if __name__ == "__main__":
    unittest.main()
