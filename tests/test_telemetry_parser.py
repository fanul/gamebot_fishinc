"""Unit tests for Fishing Inc HUD OCR telemetry parser."""

from __future__ import annotations

import unittest

from fishinc_bot.domain.models import OcrLine, Point, WindowRect
from fishinc_bot.domain.telemetry_parser import format_currency, parse_ocr_lines


class TestTelemetryParser(unittest.TestCase):
    def test_parses_money_center_quota_day_and_catch_rarity(self) -> None:
        rect = WindowRect(0, 0, 1920, 1080)
        lines = [
            OcrLine("$1,250", 40, 20, 110, 32),
            OcrLine("Day 5", 1720, 20, 90, 30),
            OcrLine("3/4", 930, 80, 60, 32),
            OcrLine("Perfect! ++ Epic", 860, 420, 200, 36),
            OcrLine("MAX REEL", 1400, 600, 120, 28),
        ]

        parsed = parse_ocr_lines(lines, rect)

        self.assertEqual(parsed.money_text, "$1,250")
        self.assertEqual(parsed.money_value, 1250.0)
        self.assertEqual(parsed.day_number, 5)
        self.assertEqual(parsed.quota_done, 3)
        self.assertEqual(parsed.quota_total, 4)
        self.assertFalse(parsed.summary_visible)
        self.assertTrue(parsed.max_reel_detected)
        self.assertEqual(parsed.catch_note, "PERFECT! TERTANGKAP (EPIC!)")

    def test_detects_summary_panel_and_next_day_button_center(self) -> None:
        rect = WindowRect(0, 0, 1920, 1080)
        lines = [
            OcrLine("Daily Summary", 840, 220, 240, 40),
            OcrLine("$2.5K", 900, 500, 120, 36),
            OcrLine("Next Day", 880, 820, 160, 44),
        ]

        parsed = parse_ocr_lines(lines, rect)

        self.assertTrue(parsed.summary_visible)
        self.assertEqual(parsed.money_value, 2500.0)
        self.assertEqual(parsed.next_day_rel_pos, Point(960, 842))

    def test_format_currency_handles_positive_negative_and_millions(self) -> None:
        self.assertEqual(format_currency(450.0), "+$450")
        self.assertEqual(format_currency(12500.0), "+$12,500")
        self.assertEqual(format_currency(1_500_000.0), "+$1.50M")
        self.assertEqual(format_currency(-75.0), "-$75")


if __name__ == "__main__":
    unittest.main()
