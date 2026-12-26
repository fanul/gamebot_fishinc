"""Unit tests for BotOrchestrator hotkey handling, coordinate locking, and dashboard."""

from __future__ import annotations

import unittest

from fishinc_bot.application.orchestrator import BotOrchestrator
from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import HotkeyAction, ReelMode
from fishinc_bot.domain.models import BotConfig, GameWindowInfo, Point, RuntimeOptions, WindowRect
from fishinc_bot.presentation.dashboard import AnsiDashboardRenderer
from tests.fakes import (
    FakeClock,
    FakeConfigRepository,
    FakeHotkeyListener,
    FakeMouse,
    FakeRenderer,
    FakeWindowManager,
)


class TestBotOrchestrator(unittest.TestCase):
    def _create_orchestrator(
        self,
        cursor: Point = Point(450, 320),
        foreground_hwnd: int = 1001,
        game_rect: WindowRect = WindowRect(100, 100, 1100, 800),
    ) -> tuple[BotOrchestrator, BotStateStore, FakeWindowManager, FakeMouse, FakeConfigRepository]:
        game = GameWindowInfo(hwnd=1001, pid=13300, title="FishingInc", rect=game_rect)
        clock = FakeClock()
        mouse = FakeMouse()
        windows = FakeWindowManager(game=game, foreground_hwnd=foreground_hwnd, cursor=cursor)
        repo = FakeConfigRepository(BotConfig())
        state = BotStateStore(
            config=repo.load(),
            config_repo=repo,
            options=RuntimeOptions(focus_check=True),
            clock=clock.monotonic,
        )
        orchestrator = BotOrchestrator(
            mouse=mouse,
            windows=windows,
            hotkeys=FakeHotkeyListener(),
            renderer=FakeRenderer(),
            state=state,
            clock=clock.monotonic,
            sleeper=clock.sleep,
        )
        return orchestrator, state, windows, mouse, repo

    def test_space_toggle_captures_cursor_and_toggles_off_cleanly(self) -> None:
        orch, state, _win, mouse, _repo = self._create_orchestrator(cursor=Point(450, 320))

        orch.handle_action(HotkeyAction.TOGGLE_BOT)
        self.assertTrue(state.is_active())
        self.assertEqual(state.resolve_target_pos(), Point(450, 320))

        mouse.left_down()
        orch.handle_action(HotkeyAction.TOGGLE_BOT)
        self.assertFalse(state.is_active())
        self.assertFalse(mouse.is_down)

    def test_lock_spot_tracks_window_movement_via_relative_offset(self) -> None:
        orch, state, windows, _mouse, repo = self._create_orchestrator(
            cursor=Point(450, 320),
            game_rect=WindowRect(100, 100, 1100, 800),
        )

        orch.handle_action(HotkeyAction.LOCK_SPOT)
        self.assertTrue(repo.stored.locked)
        self.assertEqual(repo.stored.rel_pos, Point(350, 220))

        # Simulate moving FishingInc window to a new screen position
        moved = WindowRect(300, 200, 1300, 900)
        state.update_game_rect(moved)
        self.assertEqual(state.resolve_target_pos(), Point(650, 420))

        orch.handle_action(HotkeyAction.UNLOCK_SPOT)
        self.assertFalse(repo.stored.locked)

    def test_live_timing_and_mode_hotkeys_persist_changes(self) -> None:
        orch, state, _win, _mouse, repo = self._create_orchestrator()

        orch.handle_action(HotkeyAction.INCREASE_BITE_DELAY)
        self.assertEqual(repo.stored.bite_delay, 1.1)

        orch.handle_action(HotkeyAction.DECREASE_BITE_DELAY)
        self.assertEqual(repo.stored.bite_delay, 1.0)

        orch.handle_action(HotkeyAction.INCREASE_HOLD_DURATION)
        self.assertEqual(repo.stored.hold_duration, 3.25)

        orch.handle_action(HotkeyAction.DECREASE_HOLD_DURATION)
        self.assertEqual(repo.stored.hold_duration, 3.0)

        orch.handle_action(HotkeyAction.TOGGLE_REEL_MODE)
        self.assertEqual(repo.stored.reel_mode, ReelMode.RAPID)

        snap = state.snapshot(Point(450, 320))
        rendered = AnsiDashboardRenderer(ansi_enabled=False).format_snapshot(snap)
        self.assertIn("FISHING INC - CMD AUTO FISHING BOT", rendered)
        self.assertIn("RAPID CLICK", rendered)


if __name__ == "__main__":
    unittest.main()
