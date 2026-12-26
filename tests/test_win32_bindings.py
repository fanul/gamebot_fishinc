"""Windows-specific tests verifying 64-bit Win32 ABI, hook lifecycle, and WinRT OCR worker."""

from __future__ import annotations

import ctypes
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from fishinc_bot.domain.models import WindowRect
from fishinc_bot.domain.telemetry_parser import parse_ocr_lines
from fishinc_bot.infrastructure.win32.bindings import INPUT, KBDLLHOOKSTRUCT
from fishinc_bot.infrastructure.win32.hotkey_hook import Win32HotkeyListener
from fishinc_bot.infrastructure.win32.ocr_telemetry import Win32OcrTelemetryAdapter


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

    def test_winrt_ocr_worker_reads_money_quota_and_next_day_from_bitmap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / "hud_sample.bmp"
            ps_script = (
                "Add-Type -AssemblyName System.Drawing; "
                "$bmp = New-Object System.Drawing.Bitmap(900, 500); "
                "$g = [System.Drawing.Graphics]::FromImage($bmp); "
                "$g.Clear([System.Drawing.Color]::White); "
                "$f = New-Object System.Drawing.Font('Arial', 28, [System.Drawing.FontStyle]::Bold); "
                "$b = [System.Drawing.Brushes]::Black; "
                "$g.DrawString('$1,250', $f, $b, 30, 20); "
                "$g.DrawString('3 / 4', $f, $b, 410, 40); "
                "$g.DrawString('Next Day', $f, $b, 360, 380); "
                f"$bmp.Save('{img_path}', [System.Drawing.Imaging.ImageFormat]::Bmp); "
                "$g.Dispose(); $bmp.Dispose()"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True)

            adapter = Win32OcrTelemetryAdapter(enabled=True)
            try:
                lines = adapter.analyze_image_file(img_path)
            finally:
                adapter.close()

            self.assertIsNotNone(lines)
            assert lines is not None
            parsed = parse_ocr_lines(lines, WindowRect(0, 0, 900, 500))
            self.assertEqual(parsed.money_text, "$1,250")
            self.assertEqual(parsed.quota_done, 3)
            self.assertEqual(parsed.quota_total, 4)
            self.assertTrue(parsed.summary_visible)
            self.assertIsNotNone(parsed.next_day_rel_pos)


if __name__ == "__main__":
    unittest.main()
