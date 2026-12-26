"""Unit tests for BotOrchestrator hotkeys, Next Day pin, overlay toggle, and OCR telemetry."""

from __future__ import annotations

import unittest

from fishinc_bot.application.orchestrator import BotOrchestrator
from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import HotkeyAction, ReelMode
from fishinc_bot.domain.models import (
    BotConfig,
    GameWindowInfo,
    OcrLine,
    Point,
    RuntimeOptions,
    WindowRect,
)
from fishinc_bot.presentation.dashboard import AnsiDashboardRenderer
from tests.fakes import (
    FakeClock,
    FakeConfigRepository,
    FakeHotkeyListener,
    FakeMouse,
    FakeOverlay,
    FakeRenderer,
    FakeScreenTelemetry,
    FakeWindowManager,
)


class TestBotOrchestrator(unittest.TestCase):
    def _create_orchestrator(
        self,
        cursor: Point = Point(450, 320),
        foreground_hwnd: int = 1001,
        game_rect: WindowRect = WindowRect(100, 100, 1100, 800),
        ocr_lines: list[OcrLine] | None = None,
    ) -> tuple[
        BotOrchestrator,
        BotStateStore,
        FakeWindowManager,
        FakeMouse,
        FakeConfigRepository,
        FakeOverlay,
    ]:
        game = GameWindowInfo(hwnd=1001, pid=13300, title="FishingInc", rect=game_rect)
        clock = FakeClock()
        mouse = FakeMouse()
        windows = FakeWindowManager(game=game, foreground_hwnd=foreground_hwnd, cursor=cursor)
        repo = FakeConfigRepository(BotConfig())
        overlay = FakeOverlay()
        telemetry_port = FakeScreenTelemetry(lines=ocr_lines)
        state = BotStateStore(
            config=repo.load(),
            config_repo=repo,
            options=RuntimeOptions(focus_check=True, overlay_enabled=True, ocr_enabled=True),
            clock=clock.monotonic,
        )
        orchestrator = BotOrchestrator(
            mouse=mouse,
            windows=windows,
            hotkeys=FakeHotkeyListener(),
            renderer=FakeRenderer(),
            state=state,
            telemetry_port=telemetry_port,
            overlay=overlay,
            clock=clock.monotonic,
            sleeper=clock.sleep,
        )
        return orchestrator, state, windows, mouse, repo, overlay

    def test_space_toggle_captures_cursor_and_toggles_off_cleanly(self) -> None:
        orch, state, _win, mouse, _repo, _ov = self._create_orchestrator(cursor=Point(450, 320))

        orch.handle_action(HotkeyAction.TOGGLE_BOT)
        self.assertTrue(state.is_active())
        self.assertEqual(state.resolve_target_pos(), Point(450, 320))

        mouse.left_down()
        orch.handle_action(HotkeyAction.TOGGLE_BOT)
        self.assertFalse(state.is_active())
        self.assertFalse(mouse.is_down)

    def test_lock_spot_and_next_day_track_window_movement(self) -> None:
        orch, state, _win, _mouse, repo, _ov = self._create_orchestrator(
            cursor=Point(450, 320),
            game_rect=WindowRect(100, 100, 1100, 800),
        )

        orch.handle_action(HotkeyAction.LOCK_SPOT)
        self.assertTrue(repo.stored.locked)
        self.assertEqual(repo.stored.rel_pos, Point(350, 220))

        orch.handle_action(HotkeyAction.LOCK_NEXT_DAY)
        self.assertTrue(repo.stored.next_day_locked)
        self.assertEqual(repo.stored.next_day_rel_pos, Point(350, 220))

        moved = WindowRect(300, 200, 1300, 900)
        state.update_game_rect(moved)
        self.assertEqual(state.resolve_target_pos(), Point(650, 420))
        nd_pos, nd_src = state.resolve_next_day_pos()
        self.assertEqual(nd_pos, Point(650, 420))
        self.assertEqual(nd_src, "PIN F7")

        orch.handle_action(HotkeyAction.UNLOCK_SPOT)
        self.assertFalse(repo.stored.locked)

    def test_overlay_toggle_ocr_ingestion_and_dashboard_rendering(self) -> None:
        ocr_lines = [
            OcrLine("$3,450", 30, 20, 100, 30),
            OcrLine("2/4", 490, 60, 50, 30),
            OcrLine("Day 7", 880, 20, 80, 28),
            OcrLine("Next Day", 450, 560, 140, 40),
        ]
        orch, state, _win, _mouse, repo, overlay = self._create_orchestrator(ocr_lines=ocr_lines)
        orch.refresh_game_window()

        self.assertTrue(orch.poll_screen_telemetry_once())
        orch.handle_action(HotkeyAction.TOGGLE_OVERLAY)
        self.assertFalse(overlay.visible)
        self.assertFalse(state.is_overlay_visible())

        orch.handle_action(HotkeyAction.TOGGLE_REEL_MODE)
        self.assertEqual(repo.stored.reel_mode, ReelMode.RAPID)

        snap = state.snapshot(Point(450, 320))
        self.assertEqual(snap.telemetry.money_text, "$3,450")
        self.assertEqual(snap.telemetry.quota_done, 2)
        self.assertEqual(snap.telemetry.day_number, 7)
        self.assertEqual(snap.telemetry.next_day_source, "OCR")

        rendered = AnsiDashboardRenderer(ansi_enabled=False).format_snapshot(snap)
        self.assertIn("FISHING INC - ADAPTIVE AUTO BOT", rendered)
        self.assertIn("$3,450", rendered)
        self.assertIn("2/4", rendered)
        self.assertIn("RAPID CLICK", rendered)

        orch.handle_action(HotkeyAction.TOGGLE_TIMING_MODE)
        self.assertEqual(repo.stored.timing_mode.value, "fixed")
        orch.handle_action(HotkeyAction.TOGGLE_TIMING_MODE)
        self.assertEqual(repo.stored.timing_mode.value, "adaptive")

    def test_f11_toggles_next_day_marker_and_status_descriptor(self) -> None:
        from fishinc_bot.infrastructure.win32.next_day_marker import (
            COLOR_ACTIVE,
            COLOR_DEFAULT,
            describe_next_day_status,
        )

        orch, state, _win, _mouse, _repo, _ov = self._create_orchestrator()
        orch.refresh_game_window()

        self.assertFalse(state.is_next_day_marker_visible())
        label, color = describe_next_day_status(state.snapshot(Point(0, 0)))
        self.assertIn("DEFAULT", label)
        self.assertEqual(color, COLOR_DEFAULT)

        orch.handle_action(HotkeyAction.TOGGLE_NEXT_DAY_MARKER)
        self.assertTrue(state.is_next_day_marker_visible())
        self.assertIn("SHOW:ON", AnsiDashboardRenderer(ansi_enabled=False).format_snapshot(state.snapshot(Point(0, 0))))

        orch.handle_action(HotkeyAction.LOCK_NEXT_DAY)
        label2, color2 = describe_next_day_status(state.snapshot(Point(0, 0)))
        self.assertEqual(label2, "AKTIF [PIN F7]")
        self.assertEqual(color2, COLOR_ACTIVE)

        orch.handle_action(HotkeyAction.TOGGLE_NEXT_DAY_MARKER)
        self.assertFalse(state.is_next_day_marker_visible())


if __name__ == "__main__":
    unittest.main()
