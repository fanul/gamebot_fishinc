"""Top-level application orchestrator coordinating hotkeys, worker loop, OCR, and UI."""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from fishinc_bot.application.fishing_cycle import FishingCycleRunner
from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import HotkeyAction, MessageLevel, ReelMode, TimingMode
from fishinc_bot.domain.ports import (
    DashboardRendererPort,
    HotkeyListenerPort,
    MousePort,
    OverlayPort,
    ScreenTelemetryPort,
    VisionPort,
    WindowManagerPort,
)
from fishinc_bot.domain.telemetry_parser import parse_ocr_lines


class BotOrchestrator:
    """Wires hotkey commands, window discovery, adaptive cycles, Fast OCR, and HUD."""

    GAME_SCAN_INTERVAL_SEC = 1.0
    TELEMETRY_SCAN_INTERVAL_SEC = 0.85
    UI_REFRESH_INTERVAL_SEC = 0.1

    def __init__(
        self,
        mouse: MousePort,
        windows: WindowManagerPort,
        hotkeys: HotkeyListenerPort,
        renderer: DashboardRendererPort,
        state: BotStateStore,
        telemetry_port: Optional[ScreenTelemetryPort] = None,
        vision: Optional[VisionPort] = None,
        overlay: Optional[OverlayPort] = None,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._mouse = mouse
        self._windows = windows
        self._hotkeys = hotkeys
        self._renderer = renderer
        self._state = state
        self._telemetry_port = telemetry_port
        self._vision = vision
        self._overlay = overlay
        self._clock = clock
        self._sleeper = sleeper

        self.stop_event = threading.Event()
        self._cycle_runner = FishingCycleRunner(
            mouse=mouse,
            windows=windows,
            state=state,
            stop_event=self.stop_event,
            vision=vision,
            telemetry_port=telemetry_port,
            clock=clock,
            sleeper=sleeper,
        )

    def refresh_game_window(self) -> bool:
        game = self._windows.find_game_window()
        self._state.set_game_window(game)
        return game is not None

    def poll_screen_telemetry_once(self) -> bool:
        """Capture one OCR frame from FishingInc and ingest parsed telemetry."""
        if self._telemetry_port is None or not self._state.options.ocr_enabled:
            return False
        game = self._state.get_game_window()
        if game is None or not self._windows.is_window_valid(game.hwnd):
            return False
        lines = self._telemetry_port.capture_ocr_lines(game)
        if lines is None:
            self._state.telemetry.set_ocr_active(
                self._telemetry_port.is_ready,
                latency_ms=self._telemetry_port.last_latency_ms,
            )
            return False
        parsed = parse_ocr_lines(lines, game.rect)
        self._state.telemetry.apply_ocr(parsed, latency_ms=self._telemetry_port.last_latency_ms)
        return True

    def capture_cursor_spot(self, lock_spot: bool) -> bool:
        self.refresh_game_window()
        cursor = self._windows.get_cursor_pos()
        game = self._state.get_game_window()

        if game is not None and not game.rect.contains(cursor):
            self._state.set_message(
                f"Kursor ({cursor.x}, {cursor.y}) di luar jendela FishingInc! Arahkan ke air game.",
                MessageLevel.WARN,
            )
            return False

        self._state.set_spot(cursor, lock_spot=lock_spot)
        if lock_spot:
            self._state.set_message(
                f"Koordinat DIKUNCI di ({cursor.x}, {cursor.y}). Disimpan ke config.json.",
                MessageLevel.OK,
            )
        else:
            self._state.set_message(
                f"Koordinat memancing diset ke ({cursor.x}, {cursor.y}).",
                MessageLevel.OK,
            )
        return True

    def capture_next_day_spot(self) -> bool:
        self.refresh_game_window()
        cursor = self._windows.get_cursor_pos()
        game = self._state.get_game_window()

        if game is not None and not game.rect.contains(cursor):
            self._state.set_message(
                f"Kursor ({cursor.x}, {cursor.y}) di luar FishingInc! Arahkan ke tombol Next Day.",
                MessageLevel.WARN,
            )
            return False

        self._state.set_next_day_spot(cursor)
        self._state.set_message(
            f"Tombol Next Day DIKUNCI di ({cursor.x}, {cursor.y}). Disimpan ke config.json.",
            MessageLevel.OK,
        )
        return True

    def toggle_bot(self) -> None:
        if self._state.is_active():
            self._mouse.force_release()
            self._state.deactivate("Bot DIMATIKAN oleh tombol SPACE.", MessageLevel.WARN)
            return

        if not self.refresh_game_window():
            self._state.set_message(
                "FishingInc.exe tidak ditemukan! Buka game Fishing Inc terlebih dahulu.",
                MessageLevel.ERROR,
            )
            return

        game = self._state.get_game_window()
        assert game is not None
        in_game = self._windows.get_foreground_window() == game.hwnd
        cursor = self._windows.get_cursor_pos()
        cfg = self._state.get_config_copy()

        if not cfg.locked:
            if game.rect.contains(cursor):
                self.capture_cursor_spot(lock_spot=False)
            elif self._state.resolve_target_pos() is None:
                self._state.set_message(
                    "Belum ada koordinat! Arahkan mouse ke air FishingInc lalu tekan SPACE / F8.",
                    MessageLevel.WARN,
                )
                return

        target = self._state.resolve_target_pos()
        if target is None:
            self._state.set_message(
                "Koordinat target belum tersedia. Tekan F8 di atas air FishingInc.",
                MessageLevel.WARN,
            )
            return

        if not in_game:
            self._windows.focus_window(game.hwnd)
            self._sleeper(0.15)

        self._state.activate(
            f"Bot AKTIF di koordinat ({target.x}, {target.y})! Tekan SPACE untuk stop."
        )

    def handle_action(self, action: HotkeyAction) -> None:
        if action == HotkeyAction.TOGGLE_BOT:
            self.toggle_bot()
        elif action == HotkeyAction.TOGGLE_OVERLAY:
            visible = self._state.toggle_overlay_visible()
            if self._overlay is not None:
                self._overlay.set_visible(visible)
            self._state.set_message(f"HUD Overlay {'DITAMPILKAN' if visible else 'DISEMBUNYIKAN'} (F6).")
        elif action == HotkeyAction.TOGGLE_NEXT_DAY_MARKER:
            shown = self._state.toggle_next_day_marker()
            pos, source = self._state.resolve_next_day_pos()
            coord_txt = f"({pos.x}, {pos.y}) [{source}]" if pos else "belum tersedia"
            state_txt = "DITAMPILKAN" if shown else "DISEMBUNYIKAN"
            self._state.set_message(f"Penanda posisi Next Day {state_txt} (F11) -> {coord_txt}.")
        elif action == HotkeyAction.LOCK_NEXT_DAY:
            self.capture_next_day_spot()
        elif action == HotkeyAction.LOCK_SPOT:
            self.capture_cursor_spot(lock_spot=True)
        elif action == HotkeyAction.UNLOCK_SPOT:
            self._state.unlock_spot()
            self._state.set_message(
                "Kunci koordinat dilepas (sekarang ikut posisi kursor saat tekan SPACE).",
                MessageLevel.INFO,
            )
        elif action == HotkeyAction.TOGGLE_TIMING_MODE:
            mode = self._state.toggle_timing_mode()
            label = "ADAPTIVE (Vision+OCR)" if mode == TimingMode.ADAPTIVE else "FIXED (Timer)"
            self._state.set_message(f"Mode Timing diubah ke: {label} (INS).")
        elif action == HotkeyAction.DECREASE_BITE_DELAY:
            label, val = self._state.adjust_bite_delay(-0.1)
            self._state.set_message(f"{label} diubah menjadi {val:.2f} detik.")
        elif action == HotkeyAction.INCREASE_BITE_DELAY:
            label, val = self._state.adjust_bite_delay(+0.1)
            self._state.set_message(f"{label} diubah menjadi {val:.2f} detik.")
        elif action == HotkeyAction.DECREASE_HOLD_DURATION:
            label, val = self._state.adjust_hold_duration(-0.25)
            self._state.set_message(f"{label} diubah menjadi {val:.2f} detik.")
        elif action == HotkeyAction.INCREASE_HOLD_DURATION:
            label, val = self._state.adjust_hold_duration(+0.25)
            self._state.set_message(f"{label} diubah menjadi {val:.2f} detik.")
        elif action == HotkeyAction.TOGGLE_REEL_MODE:
            mode = self._state.toggle_reel_mode()
            label = "HOLD (Klik Tahan)" if mode == ReelMode.HOLD else "RAPID CLICK (Klik Cepat)"
            self._state.set_message(f"Mode Reel diubah ke: {label}.")
        elif action == HotkeyAction.EXIT_BOT:
            self.request_stop("Keluar dari bot (F10)...")

    def request_stop(self, reason: str = "Bot dihentikan.") -> None:
        self._mouse.force_release()
        self._state.deactivate(reason, MessageLevel.WARN)
        self.stop_event.set()

    def _is_relevant_foreground(self) -> bool:
        game = self._state.get_game_window()
        return self._windows.is_relevant_foreground(game.hwnd if game else None)

    def _on_hotkey_error(self, message: str) -> None:
        self._state.set_message(message, MessageLevel.ERROR)
        self.stop_event.set()

    def _worker_loop(self) -> None:
        while not self.stop_event.is_set():
            if not self._state.is_active():
                self._mouse.force_release()
                self._sleeper(0.05)
                continue
            self._cycle_runner.execute_cycle()

    def _telemetry_loop(self) -> None:
        while not self.stop_event.is_set():
            # When running in adaptive mode, FishingCycleRunner already runs high-speed ROI OCR
            cfg = self._state.get_config_copy()
            if not self._state.is_active() or cfg.timing_mode == TimingMode.FIXED:
                self.poll_screen_telemetry_once()
            self._sleeper(self.TELEMETRY_SCAN_INTERVAL_SEC)

    def run(self) -> None:
        self.refresh_game_window()
        self._hotkeys.start(
            on_action=self.handle_action,
            is_bot_active=self._state.is_active,
            is_relevant_foreground=self._is_relevant_foreground,
            on_error=self._on_hotkey_error,
        )
        threading.Thread(target=self._worker_loop, name="fishing-worker", daemon=True).start()
        if self._telemetry_port is not None and self._state.options.ocr_enabled:
            threading.Thread(target=self._telemetry_loop, name="ocr-telemetry", daemon=True).start()
        if self._overlay is not None and self._state.options.overlay_enabled:
            self._overlay.start()

        self._renderer.setup()
        last_scan = 0.0
        try:
            while not self.stop_event.is_set():
                now = self._clock()
                if now - last_scan >= self.GAME_SCAN_INTERVAL_SEC:
                    self.refresh_game_window()
                    last_scan = now
                snapshot = self._state.snapshot(self._windows.get_cursor_pos())
                self._renderer.render(snapshot)
                if self._overlay is not None:
                    self._overlay.update(snapshot)
                self._sleeper(self.UI_REFRESH_INTERVAL_SEC)
        except KeyboardInterrupt:
            self.request_stop("Bot dihentikan via Ctrl+C.")
        finally:
            self.stop_event.set()
            self._mouse.force_release()
            self._hotkeys.stop()
            if self._overlay is not None:
                self._overlay.stop()
            if self._telemetry_port is not None:
                self._telemetry_port.close()
            self._renderer.teardown()
