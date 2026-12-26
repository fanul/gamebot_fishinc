"""Unit tests for JsonConfigRepository persistence adapter."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from fishinc_bot.domain.enums import ReelMode
from fishinc_bot.domain.models import BotConfig, Point
from fishinc_bot.infrastructure.config_repository import JsonConfigRepository


class TestJsonConfigRepository(unittest.TestCase):
    def test_load_missing_file_returns_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = JsonConfigRepository(Path(tmp) / "missing.json")
            cfg = repo.load()
            self.assertEqual(cfg.bite_delay, 1.0)
            self.assertEqual(cfg.hold_duration, 3.0)
            self.assertEqual(cfg.reel_mode, ReelMode.HOLD)

    def test_save_and_load_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = JsonConfigRepository(Path(tmp) / "config.json")
            expected = BotConfig(
                bite_delay=0.8,
                hold_duration=2.75,
                reel_mode=ReelMode.RAPID,
                locked=True,
                abs_pos=Point(900, 700),
                rel_pos=Point(400, 300),
            )
            repo.save(expected)
            loaded = repo.load()
            self.assertEqual(loaded, expected)

    def test_corrupt_json_falls_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text("{not valid json", encoding="utf-8")
            repo = JsonConfigRepository(path)
            cfg = repo.load()
            self.assertEqual(cfg.bite_delay, 1.0)


if __name__ == "__main__":
    unittest.main()
