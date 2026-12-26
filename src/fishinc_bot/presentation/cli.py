"""CLI argument parser and Composition Root wiring all enterprise layers together."""

from __future__ import annotations

import argparse
from pathlib import Path
import signal
import sys
from typing import Optional, Sequence

from fishinc_bot.application.orchestrator import BotOrchestrator
from fishinc_bot.application.state_store import BotStateStore
from fishinc_bot.domain.enums import ReelMode, TimingMode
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
        "--timing",
        choices=[TimingMode.ADAPTIVE.value, TimingMode.FIXED.value],
        default=None,
        help="Strategi timing: 'adaptive' (Vision+Fast OCR dinamis) atau 'fixed' (timer tetap)",
    )
    parser.add_argument(
        "--bite",
        type=float,
        default=None,
        help="Jeda tetap mode fixed antara lempar & hook dalam detik (default: 1.0)",
    )
    parser.add_argument(
        "--bite-max",
        type=float,
        default=None,
        help="Batas maksimal tunggu gigitan mode adaptive dalam detik (default: 4.5)",
    )
    parser.add_argument(
        "--sensitivity",
        type=float,
        default=None,
        help="Sensitivitas deteksi gerakan/splash gigitan (default: 2.6, makin kecil makin sensitif)",
    )
    parser.add_argument(
        "--hold",
        type=float,
        default=None,
        help="Durasi klik tahan mode fixed dalam detik (default: 3.0)",
    )
    parser.add_argument(
        "--hold-max",
        type=float,
        default=None,
        help="Batas maksimal klik tahan ikan besar mode adaptive dalam detik (default: 7.0)",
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
        "--quota",
        type=int,
        default=None,
        help="Jumlah siklus ikan per hari sebelum panel Summary / Next Day (default: 4)",
    )
    parser.add_argument(
        "--summary-delay",
        type=float,
        default=None,
        help="Jeda menunggu animasi panel Summary sebelum klik Next Day (default: 1.2)",
    )
    parser.add_argument(
        "--next-day-delay",
        type=float,
        default=None,
        help="Jeda transisi setelah klik Next Day sebelum mulai memancing (default: 1.0)",
    )
    parser.add_argument(
        "--no-next-day",
        action="store_true",
        help="Nonaktifkan klik otomatis tombol Next Day setelah quota tercapai",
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
        "--no-overlay",
        action="store_true",
        help="Nonaktifkan HUD overlay transparan di atas layar game",
    )
    parser.add_argument(
        "--show-next-day",
        action="store_true",
        help="Langsung tampilkan penanda crosshair posisi tombol Next Day saat startup (toggle via F11)",
    )
    parser.add_argument(
        "--no-ocr",
        action="store_true",
        help="Nonaktifkan pembacaan telemetri layar via Windows OCR",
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
    if args.timing is not None:
        config.timing_mode = TimingMode.from_raw(args.timing)
    if args.bite is not None:
        config.bite_delay = args.bite
    if args.bite_max is not None:
        config.bite_max_wait = args.bite_max
    if args.sensitivity is not None:
        config.bite_sensitivity = args.sensitivity
    if args.hold is not None:
        config.hold_duration = args.hold
    if args.hold_max is not None:
        config.hold_max_duration = args.hold_max
    if args.hook_gap is not None:
        config.hook_to_hold_delay = args.hook_gap
    if args.cooldown is not None:
        config.cycle_delay = args.cooldown
    if args.quota is not None:
        config.day_quota = args.quota
    if args.summary_delay is not None:
        config.summary_delay = args.summary_delay
    if args.next_day_delay is not None:
        config.next_day_delay = args.next_day_delay
    if args.no_next_day:
        config.auto_next_day = False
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
        TkHudOverlay,
        Win32HotkeyListener,
        Win32MouseAdapter,
        Win32OcrTelemetryAdapter,
        Win32VisionAdapter,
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
        overlay_enabled=not args.no_overlay,
        ocr_enabled=not args.no_ocr,
        show_next_day_marker=bool(args.show_next_day),
    )

    state = BotStateStore(config=config, config_repo=repo, options=options)
    orchestrator = BotOrchestrator(
        mouse=Win32MouseAdapter(),
        windows=Win32WindowManager(),
        hotkeys=Win32HotkeyListener(global_space=options.global_space),
        renderer=AnsiDashboardRenderer(ansi_enabled=ansi_ok),
        state=state,
        telemetry_port=Win32OcrTelemetryAdapter(enabled=options.ocr_enabled),
        vision=Win32VisionAdapter(),
        overlay=TkHudOverlay(enabled=options.overlay_enabled),
    )

    def _handle_signal(_signum: int, _frame: object) -> None:
        orchestrator.request_stop("Bot dihentikan oleh sinyal sistem.")

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    orchestrator.run()
