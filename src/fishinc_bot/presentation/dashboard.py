"""Flicker-free CMD ANSI dashboard renderer for BotSnapshot with full telemetry."""

from __future__ import annotations

import os
import sys

from fishinc_bot.domain.enums import MessageLevel, ReelMode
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
        ocr_badge = self._color("OCR:ON", "1;32") if tel.ocr_active else self._color("OCR:STANDBY", "33")
        hud_badge = self._color("HUD:ON", "1;36") if snap.overlay_visible else self._color("HUD:OFF", "90")
        pips = "●" * min(tel.quota_done, tel.quota_total) + "○" * max(0, tel.quota_total - tel.quota_done)

        msg_code = MESSAGE_COLORS.get(snap.message_level, "37")
        sep = self._color("=" * 72, "90")
        thin = self._color("-" * 72, "90")
        bite_str = f"{cfg.bite_delay:.2f}s"
        hold_str = f"{cfg.hold_duration:.2f}s"

        lines = [
            sep,
            self._color("   FISHING INC - ENTERPRISE AUTO BOT", "1;36") + "           " + status_badge,
            sep,
            f"  Proses Game  : {game_line}",
            f"  Spot Pancing : {coord_line}  |  Mouse: ({snap.cursor_pos.x}, {snap.cursor_pos.y})",
            f"  Next Day Btn : {nd_coord}  |  Auto:{nd_mode}  |  Marker(F11): {nd_marker}",
            thin,
            f"  Aktivitas    : {self._color(phase_detail, '1;37')}",
            f"  Keuangan     : {self._color(tel.money_text + delta, '1;33')}   |   {ocr_badge}   |   {hud_badge}",
            f"  Quota Harian : {self._color(f'{tel.quota_done}/{tel.quota_total} {pips}', '1;32')}   |   Day #{tel.day_number} (Selesai: {tel.days_completed})",
            f"  Kondisi Reel : {self._color(tel.reel_status.value, '1;35')} ({tel.reel_fill_pct:.0f}%)   |   Max Reel: {tel.reel_elapsed:.2f}s / {tel.reel_target:.2f}s (Peak {tel.max_reel_recorded:.2f}s)",
            f"  Tertangkap   : {self._color(tel.last_catch_status, '1;32')}   |   Total: {tel.total_caught}   |   Durasi: {self.format_duration(snap.active_seconds)}",
            thin,
            f"  Bite Delay   : {self._color(bite_str, '1;33')} (F1/F2)  |  Hold: {self._color(hold_str, '1;33')} (F3/F4)  |  Mode: {self._color(mode_str, '1;35')} (F5)",
            f"  Timing Lain  : HookGap {cfg.hook_to_hold_delay:.2f}s | Cooldown {cfg.cycle_delay:.2f}s | Summary {cfg.summary_delay:.2f}s | FocusGuard {'ON' if snap.focus_check else 'OFF'}",
            thin,
            self._color("  HOTKEY:", "1;37"),
            "    [SPACE] Toggle ON/OFF | [F6] Toggle HUD       | [F7] Kunci Next Day",
            "    [F11] Show Next Day   | [F8] Kunci Spot Air   | [F9] Lepas Kunci Spot",
            "    [F1/F2] Bite Delay    | [F3/F4] Hold Duration | [F5] HOLD/RAPID | [F10] Exit",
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
