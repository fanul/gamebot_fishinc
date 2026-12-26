#!/usr/bin/env python3
"""Thin backward-compatible CMD launcher for `python bot.py`."""

from __future__ import annotations

from pathlib import Path
import sys


def _bootstrap() -> None:
    src_dir = str(Path(__file__).resolve().parent / "src")
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)


if __name__ == "__main__":
    _bootstrap()
    from fishinc_bot.presentation.cli import main

    main()
