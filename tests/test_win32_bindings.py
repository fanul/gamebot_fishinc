"""Windows-specific tests verifying 64-bit Win32 ctypes struct layout and hook lifecycle."""

from __future__ import annotations

import ctypes
import sys
import time
import unittest

from fishinc_bot.infrastructure.win32.bindings import INPUT, KBDLLHOOKSTRUCT
from fishinc_bot.infrastructure.win32.hotkey_hook import Win32HotkeyListener


@unittest.skipUnless(sys.platform == "win32", "Win32-only bindings test")
class TestWin32Bindings(unittest.TestCase):
    def test_input_struct_matches_win32_abi_size(self) -> None:
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(INPUT), expected)
        self.assertGreaterEqual(ctypes.sizeof(KBDLLHOOKSTRUCT), 20)

    def test_hotkey_listener_starts_and_stops_cleanly(self) -> None:
        listener = Win32HotkeyListener()
        errors: list[str] = []
        listener.start(
            on_action=lambda _a: None,
            is_bot_active=lambda: False,
            is_relevant_foreground=lambda: False,
            on_error=errors.append,
        )
        time.sleep(0.2)
        try:
            self.assertEqual(errors, [])
            self.assertTrue(listener.is_installed)
        finally:
            listener.stop()
        self.assertFalse(listener.is_installed)


if __name__ == "__main__":
    unittest.main()
