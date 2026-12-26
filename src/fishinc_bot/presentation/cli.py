"""CLI argument parser and Composition Root wiring all enterprise layers together."""

from __future__ import annotations

import argparse
from pathlib import Path
import signal
import sys
from typing import Optional, Sequence

from fishinc_bot.application.orchestrator import BotOrchestrator
from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import ReelMode
from fishinc_bot.domain.models import BotConfig, RuntimeOptions
from fishinc_bot.infrastructure.config_repository import JsonConfigRepository
from fishinc_bot.presentation.dashboard import AnsiDashboardRenderer

DEFAULT_CONFIG_FILENAME = "config.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fishinc-bot",
        description="CMD Auto-Fishing Bot untuk Fishing Inc (FishingInc.exe)",
    )
    parser.add_argument(
        "--bite",
        type=float,
        default=None,
        help="Jeda antara klik lempar & klik hook dalam detik (default: 1.0)",
    )
    parser.add_argument(
        "--hold",
        type=float,
        default=None,
        help="Durasi klik tahan untuk reel ikan dalam detik (default: 3.0)",
    )
    parser.add_argument(
        "--hook-gap",
        type=float,
        default=None,
        help="Jeda singkat antara klik hook & mulai klik tahan (default: 0.10)",
    )
    parser.add_argument(
        "--cooldown",
        type=float,
        default=None,
        help="Jeda setelah selesai reel sebelum lempar lagi (default: 0.5)",
    )
    parser.add_argument(
        "--mode",
        choices=[ReelMode.HOLD.value, ReelMode.RAPID.value],
        default=None,
        help="Mode reel: 'hold' (klik tahan) atau 'rapid' (klik cepat berulang)",
    )
    parser.add_argument(
        "--jitter",
        type=int,
        default=None,
        help="Variasi acak koordinat +/- pixel saat klik (default: 0)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path kustom untuk file konfigurasi JSON (default: ./config.json)",
    )
    parser.add_argument(
        "--no-focus-check",
        action="store_true",
        help="Nonaktifkan auto-pause saat jendela FishingInc tidak fokus",
    )
    parser.add_argument(
        "--global-space",
        action="store_true",
        help="Izinkan SPACE mengaktifkan bot dari jendela mana saja",
    )
    return parser


def apply_cli_overrides(config: BotConfig, args: argparse.Namespace) -> BotConfig:
    if args.bite is not None:
        config.bite_delay = args.bite
    if args.hold is not None:
        config.hold_duration = args.hold
    if args.hook_gap is not None:
        config.hook_to_hold_delay = args.hook_gap
    if args.cooldown is not None:
        config.cycle_delay = args.cooldown
    if args.mode is not None:
        config.reel_mode = ReelMode.from_raw(args.mode)
    if args.jitter is not None:
        config.jitter = args.jitter
    return config.normalize()


def resolve_default_config_path() -> Path:
    project_root = Path(__file__).resolve().parents[3]
    return project_root / DEFAULT_CONFIG_FILENAME


def main(argv: Optional[Sequence[str]] = None) -> None:
    if sys.platform != "win32":
        print("Error: Bot ini hanya mendukung sistem operasi Windows.")
        sys.exit(1)

    args = build_parser().parse_args(argv)

    from fishinc_bot.infrastructure.win32 import (
        Win32HotkeyListener,
        Win32MouseAdapter,
        Win32WindowManager,
        enable_ansi_console,
        enable_dpi_awareness,
    )

    enable_dpi_awareness()
    ansi_ok = enable_ansi_console()

    config_path = args.config if args.config else resolve_default_config_path()
    repo = JsonConfigRepository(config_path)
    config = apply_cli_overrides(repo.load(), args)
    options = RuntimeOptions(
        focus_check=not args.no_focus_check,
        global_space=bool(args.global_space),
    )

    state = BotStateStore(config=config, config_repo=repo, options=options)
    orchestrator = BotOrchestrator(
        mouse=Win32MouseAdapter(),
        windows=Win32WindowManager(),
        hotkeys=Win32HotkeyListener(global_space=options.global_space),
        renderer=AnsiDashboardRenderer(ansi_enabled=ansi_ok),
        state=state,
    )

    def _handle_signal(_signum: int, _frame: object) -> None:
        orchestrator.request_stop("Bot dihentikan oleh sinyal sistem.")

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    orchestrator.run()
