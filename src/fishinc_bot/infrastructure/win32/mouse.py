"""Win32 SendInput mouse adapter with guaranteed button-release safety."""

from __future__ import annotations

import atexit
import ctypes
import threading
import time

from fishinc_bot.domain.models import Point
from fishinc_bot.infrastructure.win32.bindings import (
    INPUT,
    INPUT_MOUSE,
    MOUSEEVENTF_LEFTDOWN,
    MOUSEEVENTF_LEFTUP,
    MOUSEINPUT,
    user32,
)


class Win32MouseAdapter:
    """Thread-safe Unity-compatible mouse controller backed by Win32 SendInput."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._is_down = False
        atexit.register(self.force_release)

    def _send_mouse_flag(self, flag: int) -> None:
        inp = INPUT()
        inp.type = INPUT_MOUSE
        inp.union.mi = MOUSEINPUT(0, 0, 0, flag, 0, 0)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def move(self, point: Point) -> None:
        user32.SetCursorPos(int(point.x), int(point.y))

    def left_down(self) -> None:
        with self._lock:
            self._send_mouse_flag(MOUSEEVENTF_LEFTDOWN)
            self._is_down = True

    def left_up(self) -> None:
        with self._lock:
            if self._is_down:
                self._send_mouse_flag(MOUSEEVENTF_LEFTUP)
                self._is_down = False

    def force_release(self) -> None:
        """Idempotently release the left mouse button if currently pressed."""
        with self._lock:
            if self._is_down:
                self._send_mouse_flag(MOUSEEVENTF_LEFTUP)
                self._is_down = False

    def click(self, hold_sec: float = 0.045) -> None:
        self.left_down()
        try:
            time.sleep(hold_sec)
        finally:
            self.left_up()
