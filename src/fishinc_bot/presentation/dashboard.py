"""Flicker-free CMD ANSI dashboard renderer for BotSnapshot with full telemetry."""

from __future__ import annotations

import os
import sys

from fishinc_bot.domain.enums import MessageLevel, ReelMode, TimingMode
from fishinc_bot.domain.models import BotSnapshot
from fishinc_bot.domain.telemetry_parser import format_currency

MESSAGE_COLORS: dict[MessageLevel, str] = {
    MessageLevel.INFO: "36",
    MessageLevel.OK: "1;32",
    MessageLevel.WARN: "1;33",
    MessageLevel.ERROR: "1;31",
}


class AnsiDashboardRenderer:
    """Renders live bot state, telemetry, quota, reel metrics, and hotkeys in Windows CMD."""

    def __init__(self, ansi_enabled: bool = True) -> None:
        self._ansi = ansi_enabled

    def _color(self, text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self._ansi else text

    @staticmethod
    def format_duration(seconds: float) -> str:
        total = max(0, int(seconds))
        hours, rem = divmod(total, 3600)
        minutes, secs = divmod(rem, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    @staticmethod
    def progress_bar(progress: float, width: int = 20) -> str:
        clamped = max(0.0, min(1.0, progress))
        filled = int(round(clamped * width))
        return "[" + "#" * filled + "-" * (width - filled) + "]"

    def format_snapshot(self, snap: BotSnapshot) -> str:
        cfg = snap.config
        tel = snap.telemetry
        status_badge = (
            self._color("  AKTIF (RUNNING)  ", "1;30;42")
            if snap.active
            else self._color("  NONAKTIF (PAUSED)  ", "1;30;43")
        )

        if snap.game is not None:
            g = snap.game
            game_line = self._color(
                f"TERDETEKSI  (PID: {g.pid} | '{g.title}' | {g.rect.width}x{g.rect.height})",
                "1;32",
            )
        else:
            game_line = self._color("TIDAK DITEMUKAN  (Menunggu FishingInc.exe...)", "1;31")

        if snap.target_pos is not None:
            tag = self._color("[DIKUNCI]", "1;36") if cfg.locked else self._color("[AUTO-KURSOR]", "33")
            coord_line = f"({snap.target_pos.x}, {snap.target_pos.y}) {tag}"
        else:
            coord_line = self._color("Belum diset (arahkan mouse ke air lalu SPACE / F8)", "33")

        nd_coord = (
            f"({snap.next_day_pos.x}, {snap.next_day_pos.y}) [{tel.next_day_source}]"
            if snap.next_day_pos
            else "Menunggu jendela game"
        )
        nd_mode = "ON" if cfg.auto_next_day else "OFF"
        nd_marker = self._color("SHOW:ON", "1;32") if snap.show_next_day_marker else self._color("SHOW:OFF", "90")

        mode_str = (
            "HOLD (Klik Tahan)"
            if cfg.reel_mode == ReelMode.HOLD
            else f"RAPID CLICK ({cfg.rapid_interval}s)"
        )
        bar = self.progress_bar(snap.phase_progress if snap.active else 0.0)
        phase_detail = (
            f"{snap.phase.value}  {bar}  {snap.phase_remaining:.2f}s"
            if snap.active
            else "IDLE (Tekan SPACE untuk mulai)"
        )

        delta = f" ({format_currency(tel.money_delta)})" if tel.money_delta != 0 else ""
        lat = f" {tel.ocr_latency_ms:.0f}ms" if tel.ocr_latency_ms > 0 else ""
        ocr_badge = self._color(f"OCR:ON{lat}", "1;32") if tel.ocr_active else self._color("OCR:STANDBY", "33")
        hud_badge = self._color("HUD:ON", "1;36") if snap.overlay_visible else self._color("HUD:OFF", "90")
        eng_badge = (
            self._color("ADAPTIVE (Vision+OCR)", "1;36")
            if cfg.timing_mode == TimingMode.ADAPTIVE
            else self._color("FIXED (Timer)", "33")
        )
        pips = "●" * min(tel.quota_done, tel.quota_total) + "○" * max(0, tel.quota_total - tel.quota_done)

        msg_code = MESSAGE_COLORS.get(snap.message_level, "37")
        sep = self._color("=" * 74, "90")
        thin = self._color("-" * 74, "90")
        if cfg.timing_mode == TimingMode.ADAPTIVE:
            tune_line = (
                f"  Fine-Tuning  : MaxBite {self._color(f'{cfg.bite_max_wait:.2f}s', '1;33')} (F1/F2)"
                f" | MaxHold {self._color(f'{cfg.hold_max_duration:.2f}s', '1;33')} (F3/F4)"
                f" | Mode: {self._color(mode_str, '1;35')} (F5)"
            )
        else:
            tune_line = (
                f"  Fine-Tuning  : Bite {self._color(f'{cfg.bite_delay:.2f}s', '1;33')} (F1/F2)"
                f" | Hold {self._color(f'{cfg.hold_duration:.2f}s', '1;33')} (F3/F4)"
                f" | Mode: {self._color(mode_str, '1;35')} (F5)"
            )

        lines = [
            sep,
            self._color("   FISHING INC - ADAPTIVE AUTO BOT", "1;36") + "             " + status_badge,
            sep,
            f"  Proses Game  : {game_line}",
            f"  Spot Pancing : {coord_line}  |  Mouse: ({snap.cursor_pos.x}, {snap.cursor_pos.y})",
            f"  Next Day Btn : {nd_coord}  |  Auto:{nd_mode}  |  Marker(F11): {nd_marker}",
            thin,
            f"  Aktivitas    : {self._color(phase_detail, '1;37')}",
            f"  Engine/Layar : {eng_badge}  |  State: {self._color(tel.screen_state.value, '1;37')}  |  {ocr_badge}  |  {hud_badge}",
            f"  Keuangan     : {self._color(tel.money_text + delta, '1;33')}   |   Quota: {self._color(f'{tel.quota_done}/{tel.quota_total} {pips}', '1;32')}  (Day #{tel.day_number}, Done:{tel.days_completed})",
            f"  Kondisi Reel : {self._color(tel.reel_status.value, '1;35')} ({tel.reel_fill_pct:.0f}%)  |  Last Bite:{tel.last_bite_sec:.2f}s[{tel.bite_trigger_source}]  Last Reel:{tel.last_reel_sec:.2f}s[{tel.reel_stop_source}]",
            f"  Max Reel/Log : Peak {tel.max_reel_recorded:.2f}s  |  {self._color(tel.last_catch_status, '1;32')}  |  Total: {tel.total_caught}  |  {self.format_duration(snap.active_seconds)}",
            thin,
            tune_line,
            f"  Timing Lain  : HookGap {cfg.hook_to_hold_delay:.2f}s | Cooldown {cfg.cycle_delay:.2f}s | Sens {cfg.bite_sensitivity:.1f}x | FocusGuard {'ON' if snap.focus_check else 'OFF'}",
            thin,
            self._color("  HOTKEY:", "1;37"),
            "    [SPACE] Toggle ON/OFF | [INS] Adaptive/Fixed  | [F6] Toggle HUD",
            "    [F7] Kunci Next Day   | [F11] Show Next Day   | [F8/F9] Pin/Unpin Spot",
            "    [F1/F2] Bite Tuning   | [F3/F4] Hold Tuning   | [F5] HOLD/RAPID | [F10] Exit",
            thin,
            f"  Status: {self._color(snap.message, msg_code)}",
            sep,
        ]
        return "\n".join(lines)

    def setup(self) -> None:
        os.system("cls")
        if self._ansi:
            sys.stdout.write("\033[?25l")
            sys.stdout.flush()

    def render(self, snapshot: BotSnapshot) -> None:
        frame = self.format_snapshot(snapshot)
        if self._ansi:
            sys.stdout.write("\033[H" + frame + "\033[J")
            sys.stdout.flush()
        else:
            os.system("cls")
            print(frame)

    def teardown(self) -> None:
        if self._ansi:
            sys.stdout.write("\033[?25h")
            sys.stdout.flush()
        print("\n" + self._color("Bot berhenti dengan aman. Tombol mouse telah dilepas.", "1;32"))
