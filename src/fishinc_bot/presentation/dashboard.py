"""Flicker-free CMD ANSI dashboard renderer for BotSnapshot."""

from __future__ import annotations

import os
import sys

from fishinc_bot.domain.enums import MessageLevel, ReelMode
from fishinc_bot.domain.models import BotSnapshot

MESSAGE_COLORS: dict[MessageLevel, str] = {
    MessageLevel.INFO: "36",
    MessageLevel.OK: "1;32",
    MessageLevel.WARN: "1;33",
    MessageLevel.ERROR: "1;31",
}


class AnsiDashboardRenderer:
    """Renders live bot state, phase progress bar, and hotkeys in Windows CMD."""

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
    def progress_bar(progress: float, width: int = 24) -> str:
        clamped = max(0.0, min(1.0, progress))
        filled = int(round(clamped * width))
        return "[" + "#" * filled + "-" * (width - filled) + "]"

    def format_snapshot(self, snap: BotSnapshot) -> str:
        cfg = snap.config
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
            coord_line = self._color("Belum diset (arahkan mouse ke air lalu tekan SPACE / F8)", "33")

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

        msg_code = MESSAGE_COLORS.get(snap.message_level, "37")
        sep = self._color("=" * 68, "90")
        thin = self._color("-" * 68, "90")
        bite_str = f"{cfg.bite_delay:.2f}s"
        hold_str = f"{cfg.hold_duration:.2f}s"

        lines = [
            sep,
            self._color("   FISHING INC - CMD AUTO FISHING BOT", "1;36") + "          " + status_badge,
            sep,
            f"  Proses Game  : {game_line}",
            f"  Koordinat    : {coord_line}",
            f"  Posisi Mouse : ({snap.cursor_pos.x}, {snap.cursor_pos.y})",
            thin,
            f"  Fase Saat Ini: {self._color(phase_detail, '1;37')}",
            (
                f"  Total Siklus : {self._color(str(snap.cycles), '1;32')} kali"
                f"   |   Durasi Aktif: {self._color(self.format_duration(snap.active_seconds), '1;36')}"
            ),
            thin,
            f"  Bite Delay   : {self._color(bite_str, '1;33')}  (F1 -0.1s / F2 +0.1s)",
            f"  Hold Duration: {self._color(hold_str, '1;33')}  (F3 -0.25s / F4 +0.25s)",
            (
                f"  Hook Gap     : {cfg.hook_to_hold_delay:.2f}s  |  Cooldown: {cfg.cycle_delay:.2f}s"
                f"  |  Jitter: +/-{cfg.jitter}px"
            ),
            f"  Mode Reel    : {self._color(mode_str, '1;35')}  (F5 ganti mode)",
            f"  Focus Guard  : {'ON (auto-pause jika Alt+Tab)' if snap.focus_check else 'OFF'}",
            thin,
            self._color("  HOTKEY:", "1;37"),
            "    [SPACE]  : Toggle ON / OFF bot (otomatis blokir Space ke game)",
            "    [F8]     : Kunci koordinat di posisi mouse saat ini",
            "    [F9]     : Lepas kunci koordinat (mode auto-kursor saat SPACE)",
            "    [F1/F2]  : Atur jeda gigitan (Bite Delay)",
            "    [F3/F4]  : Atur lama klik tahan (Hold Duration)",
            "    [F5]     : Ganti mode HOLD <-> RAPID CLICK",
            "    [F10]    : Keluar bot (atau Ctrl+C)",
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
