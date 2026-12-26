"""JSON-backed persistence adapter for BotConfig."""

from __future__ import annotations

import json
from pathlib import Path

from fishinc_bot.domain.models import BotConfig


class JsonConfigRepository:
    """Loads and atomically persists BotConfig to a local JSON file."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> BotConfig:
        if not self._path.exists():
            return BotConfig().normalize()
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return BotConfig.from_dict(raw)
        except (OSError, json.JSONDecodeError, ValueError):
            pass
        return BotConfig().normalize()

    def save(self, config: BotConfig) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self._path.with_suffix(self._path.suffix + ".tmp")
            payload = json.dumps(config.to_dict(), indent=2)
            tmp_path.write_text(payload, encoding="utf-8")
            tmp_path.replace(self._path)
        except OSError:
            pass
