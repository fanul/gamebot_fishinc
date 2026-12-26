"""Unit tests for pure domain models, clamping, and coordinate math."""

from __future__ import annotations

import unittest

from fishinc_bot.domain.enums import ReelMode
from fishinc_bot.domain.models import BotConfig, Point, WindowRect


class TestDomainModels(unittest.TestCase):
    def test_window_rect_containment_and_relative_conversion(self) -> None:
        rect = WindowRect(left=100, top=200, right=1100, bottom=900)
        inside = Point(350, 500)
        outside = Point(50, 500)

        self.assertEqual(rect.width, 1000)
        self.assertEqual(rect.height, 700)
        self.assertEqual(rect.area, 700_000)
        self.assertTrue(rect.contains(inside))
        self.assertFalse(rect.contains(outside))

        rel = rect.to_relative(inside)
        self.assertEqual(rel, Point(250, 300))

        moved_rect = WindowRect(left=400, top=50, right=1400, bottom=750)
        self.assertEqual(moved_rect.to_absolute(rel), Point(650, 350))

    def test_bot_config_normalizes_out_of_range_values(self) -> None:
        cfg = BotConfig(
            bite_delay=-5.0,
            hook_to_hold_delay=99.0,
            hold_duration=0.01,
            cycle_delay=50.0,
            rapid_interval=0.001,
            jitter=-10,
            reel_mode=ReelMode.from_raw("RAPID"),
        ).normalize()

        self.assertEqual(cfg.bite_delay, 0.1)
        self.assertEqual(cfg.hook_to_hold_delay, 2.0)
        self.assertEqual(cfg.hold_duration, 0.25)
        self.assertEqual(cfg.cycle_delay, 10.0)
        self.assertEqual(cfg.rapid_interval, 0.03)
        self.assertEqual(cfg.jitter, 0)
        self.assertEqual(cfg.reel_mode, ReelMode.RAPID)

    def test_bot_config_round_trip_dict(self) -> None:
        original = BotConfig(
            bite_delay=1.2,
            hold_duration=3.5,
            locked=True,
            abs_pos=Point(800, 600),
            rel_pos=Point(300, 200),
        )
        restored = BotConfig.from_dict(original.to_dict())
        self.assertEqual(restored, original)


if __name__ == "__main__":
    unittest.main()
