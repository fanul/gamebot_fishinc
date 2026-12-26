"""Top-level application orchestrator coordinating hotkeys, worker loop, and UI refresh."""

from __future__ import annotations

import threading
import time
from typing import Callable

from fishinc_bot.application.fishing_cycle import FishingCycleRunner
from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import HotkeyAction, MessageLevel, ReelMode
from fishinc_bot.domain.ports import (
    DashboardRendererPort,
    HotkeyListenerPort,
    MousePort,
    WindowManagerPort,
)


class BotOrchestrator:
    """Wires hotkey commands, window discovery, fishing cycles, and CMD rendering."""

    GAME_SCAN_INTERVAL_SEC = 1.0
    UI_REFRESH_INTERVAL_SEC = 0.1

    def __init__(
        self,
        mouse: MousePort,
        windows: WindowManagerPort,
        hotkeys: HotkeyListenerPort,
        renderer: DashboardRendererPort,
        state: BotStateStore,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._mouse = mouse
        self._windows = windows
        self._hotkeys = hotkeys
        self._renderer = renderer
        self._state = state
        self._clock = clock
        self._sleeper = sleeper

        self.stop_event = threading.Event()
        self._cycle_runner = FishingCycleRunner(
            mouse=mouse,
            windows=windows,
            state=state,
            stop_event=self.stop_event,
            clock=clock,
            sleeper=sleeper,
        )

    def refresh_game_window(self) -> bool:
        game = self._windows.find_game_window()
        self._state.set_game_window(game)
        return game is not None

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
        elif action == HotkeyAction.LOCK_SPOT:
            self.capture_cursor_spot(lock_spot=True)
        elif action == HotkeyAction.UNLOCK_SPOT:
            self._state.unlock_spot()
            self._state.set_message(
                "Kunci koordinat dilepas (sekarang ikut posisi kursor saat tekan SPACE).",
                MessageLevel.INFO,
            )
        elif action == HotkeyAction.DECREASE_BITE_DELAY:
            val = self._state.adjust_bite_delay(-0.1)
            self._state.set_message(f"Bite Delay diubah menjadi {val:.2f} detik.")
        elif action == HotkeyAction.INCREASE_BITE_DELAY:
            val = self._state.adjust_bite_delay(+0.1)
            self._state.set_message(f"Bite Delay diubah menjadi {val:.2f} detik.")
        elif action == HotkeyAction.DECREASE_HOLD_DURATION:
            val = self._state.adjust_hold_duration(-0.25)
            self._state.set_message(f"Hold Duration diubah menjadi {val:.2f} detik.")
        elif action == HotkeyAction.INCREASE_HOLD_DURATION:
            val = self._state.adjust_hold_duration(+0.25)
            self._state.set_message(f"Hold Duration diubah menjadi {val:.2f} detik.")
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

    def run(self) -> None:
        self.refresh_game_window()
        self._hotkeys.start(
            on_action=self.handle_action,
            is_bot_active=self._state.is_active,
            is_relevant_foreground=self._is_relevant_foreground,
            on_error=self._on_hotkey_error,
        )
        worker = threading.Thread(target=self._worker_loop, name="fishing-worker", daemon=True)
        worker.start()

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
                self._sleeper(self.UI_REFRESH_INTERVAL_SEC)
        except KeyboardInterrupt:
            self.request_stop("Bot dihentikan via Ctrl+C.")
        finally:
            self.stop_event.set()
            self._mouse.force_release()
            self._hotkeys.stop()
            self._renderer.teardown()
