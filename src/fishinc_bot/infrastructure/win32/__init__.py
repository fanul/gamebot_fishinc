"""Win32 OS adapters for Fishing Inc automation."""

from fishinc_bot.infrastructure.win32.console import enable_ansi_console, enable_dpi_awareness
from fishinc_bot.infrastructure.win32.hotkey_hook import Win32HotkeyListener
from fishinc_bot.infrastructure.win32.mouse import Win32MouseAdapter
from fishinc_bot.infrastructure.win32.next_day_marker import NextDayMarkerWindow
from fishinc_bot.infrastructure.win32.ocr_telemetry import Win32OcrTelemetryAdapter
from fishinc_bot.infrastructure.win32.overlay import TkHudOverlay
from fishinc_bot.infrastructure.win32.vision import Win32VisionAdapter
from fishinc_bot.infrastructure.win32.window_manager import (
    Win32WindowManager,
    get_process_exe_name,
)

__all__ = [
    "NextDayMarkerWindow",
    "TkHudOverlay",
    "Win32HotkeyListener",
    "Win32MouseAdapter",
    "Win32OcrTelemetryAdapter",
    "Win32VisionAdapter",
    "Win32WindowManager",
    "enable_ansi_console",
    "enable_dpi_awareness",
    "get_process_exe_name",
]
