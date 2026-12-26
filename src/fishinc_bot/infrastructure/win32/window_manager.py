"""Win32 window discovery, focus tracking, and cursor adapter for FishingInc.exe."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from typing import Optional

from fishinc_bot.domain.models import GameWindowInfo, Point, WindowRect
from fishinc_bot.infrastructure.win32.bindings import (
    ENUMWINDOWSPROC,
    POINT,
    PROCESS_QUERY_LIMITED_INFORMATION,
    RECT,
    SW_RESTORE,
    kernel32,
    user32,
)

DEFAULT_PROCESS_NAMES = ("fishinginc.exe",)
DEFAULT_TITLE_KEYWORDS = ("fishinginc", "fishing inc")


def get_process_exe_name(pid: int) -> str:
    """Resolve the lowercase executable filename for a running Windows PID."""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(handle)
    return ""


def get_window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


class Win32WindowManager:
    """Discovers FishingInc.exe windows and tracks console/game foreground focus."""

    def __init__(
        self,
        process_names: tuple[str, ...] = DEFAULT_PROCESS_NAMES,
        title_keywords: tuple[str, ...] = DEFAULT_TITLE_KEYWORDS,
    ) -> None:
        self._process_names = process_names
        self._title_keywords = title_keywords
        self._console_hwnds: set[int] = set()
        self._capture_console_hwnds()

    def _capture_console_hwnds(self) -> None:
        console_hwnd = kernel32.GetConsoleWindow()
        if console_hwnd:
            self._console_hwnds.add(int(console_hwnd))
        fg_hwnd = user32.GetForegroundWindow()
        if fg_hwnd:
            self._console_hwnds.add(int(fg_hwnd))

    def get_window_rect(self, hwnd: int) -> Optional[WindowRect]:
        rect = RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return WindowRect(rect.left, rect.top, rect.right, rect.bottom)
        return None

    def is_window_valid(self, hwnd: int) -> bool:
        return bool(hwnd and user32.IsWindow(hwnd))

    def get_foreground_window(self) -> int:
        fg = user32.GetForegroundWindow()
        return int(fg) if fg else 0

    def get_cursor_pos(self) -> Point:
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return Point(pt.x, pt.y)

    def focus_window(self, hwnd: int) -> bool:
        if not self.is_window_valid(hwnd):
            return False
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        return bool(user32.SetForegroundWindow(hwnd))

    def is_relevant_foreground(self, game_hwnd: Optional[int]) -> bool:
        fg = self.get_foreground_window()
        if not fg:
            return False
        if fg in self._console_hwnds or (game_hwnd and fg == game_hwnd):
            return True
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if pid.value:
            return get_process_exe_name(pid.value) in self._process_names
        return False

    def find_game_window(self) -> Optional[GameWindowInfo]:
        candidates: list[GameWindowInfo] = []

        def _enum_cb(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return True

            exe = get_process_exe_name(pid.value)
            title = get_window_title(hwnd)
            if exe in self._process_names or any(k in title.lower() for k in self._title_keywords):
                rect = self.get_window_rect(hwnd)
                if rect and rect.width >= 200 and rect.height >= 150:
                    candidates.append(
                        GameWindowInfo(
                            hwnd=int(hwnd),
                            pid=int(pid.value),
                            title=title or "FishingInc",
                            rect=rect,
                        )
                    )
            return True

        cb = ENUMWINDOWSPROC(_enum_cb)
        user32.EnumWindows(cb, 0)
        if not candidates:
            return None
        candidates.sort(key=lambda info: info.rect.area, reverse=True)
        return candidates[0]
