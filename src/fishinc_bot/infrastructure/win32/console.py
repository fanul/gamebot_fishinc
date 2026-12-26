"""Windows console VT ANSI mode and per-monitor DPI awareness helpers."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from fishinc_bot.infrastructure.win32.bindings import (
    DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2,
    ENABLE_VIRTUAL_TERMINAL_PROCESSING,
    STD_OUTPUT_HANDLE,
    kernel32,
    user32,
)


def enable_ansi_console() -> bool:
    """Enable ANSI escape sequences in classic Windows CMD when supported."""
    try:
        handle = kernel32.GetStdHandle(STD_OUTPUT_HANDLE)
        mode = wintypes.DWORD()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            new_mode = mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING
            if kernel32.SetConsoleMode(handle, new_mode):
                return True
    except Exception:
        pass
    return False


def enable_dpi_awareness() -> None:
    """Ensure screen coordinates match physical pixels across high-DPI displays."""
    try:
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        if user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2):
            return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass
