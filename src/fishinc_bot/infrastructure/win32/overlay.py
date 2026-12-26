"""Always-on-top click-through tkinter HUD overlay with live telemetry & fine-tuning keys."""

from __future__ import annotations

import threading
import tkinter as tk
from typing import Optional

from fishinc_bot.domain.enums import ReelMode, ReelStatus, TimingMode
from fishinc_bot.domain.models import BotSnapshot
from fishinc_bot.domain.telemetry_parser import format_currency
from fishinc_bot.infrastructure.win32.next_day_marker import (
    NextDayMarkerWindow,
    apply_click_through_style,
    describe_next_day_status,
)

BG_DARK = "#0F172A"
BG_CARD = "#1E293B"
BG_KEYS = "#162033"
FG_MUTED = "#94A3B8"
FG_LIGHT = "#F8FAFC"
ACCENT_GREEN = "#22C55E"
ACCENT_AMBER = "#F59E0B"
ACCENT_CYAN = "#38BDF8"
ACCENT_GOLD = "#FACC15"
ACCENT_PURPLE = "#C084FC"


class TkHudOverlay:
    """Click-through transparent telemetry HUD + Next Day target marker over FishingInc."""

    REFRESH_MS = 120

    def __init__(self, enabled: bool = True, alpha: float = 0.89) -> None:
        self._enabled = enabled
        self._alpha = alpha
        self._lock = threading.Lock()
        self._latest: Optional[BotSnapshot] = None
        self._visible = enabled
        self._stop_flag = False
        self._thread: Optional[threading.Thread] = None
        self._root: Optional[tk.Tk] = None
        self._marker: Optional[NextDayMarkerWindow] = None
        self._vars: dict[str, tk.StringVar] = {}
        self._badge: Optional[tk.Label] = None
        self._next_day_label: Optional[tk.Label] = None
        self._last_pos: tuple[int, int] = (20, 20)

    def start(self) -> None:
        if not self._enabled or (self._thread and self._thread.is_alive()):
            return
        self._stop_flag = False
        self._thread = threading.Thread(target=self._run_ui, name="hud-overlay", daemon=True)
        self._thread.start()

    def update(self, snapshot: BotSnapshot) -> None:
        with self._lock:
            self._latest = snapshot

    def set_visible(self, visible: bool) -> None:
        with self._lock:
            self._visible = visible

    def stop(self) -> None:
        self._stop_flag = True
        if self._thread:
            self._thread.join(timeout=1.5)
            self._thread = None

    def _run_ui(self) -> None:
        try:
            root = tk.Tk()
        except Exception:
            return
        self._root = root
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-alpha", self._alpha)
        root.configure(bg=BG_DARK)
        root.geometry("+20+20")

        self._build_widgets(root)
        apply_click_through_style(root)
        self._marker = NextDayMarkerWindow(root)
        root.after(self.REFRESH_MS, self._tick)
        try:
            root.mainloop()
        except Exception:
            pass
        finally:
            if self._marker is not None:
                self._marker.destroy()
                self._marker = None
            self._root = None

    def _build_widgets(self, root: tk.Tk) -> None:
        outer = tk.Frame(
            root, bg=BG_DARK, padx=10, pady=8, highlightbackground=ACCENT_CYAN, highlightthickness=1
        )
        outer.pack(fill="both", expand=True)

        header = tk.Frame(outer, bg=BG_DARK)
        header.pack(fill="x", pady=(0, 6))
        tk.Label(
            header, text="FISHING INC BOT HUD", bg=BG_DARK, fg=ACCENT_CYAN, font=("Consolas", 10, "bold")
        ).pack(side="left")

        self._vars["status"] = tk.StringVar(value="PAUSED")
        self._badge = tk.Label(
            header,
            textvariable=self._vars["status"],
            bg=ACCENT_AMBER,
            fg="#090D16",
            font=("Consolas", 8, "bold"),
            padx=6,
            pady=1,
        )
        self._badge.pack(side="right")

        rows = [
            ("Aktivitas", "activity", FG_LIGHT),
            ("Progress", "progress", ACCENT_CYAN),
            ("Vision/OCR", "sensor", ACCENT_CYAN),
            ("Keuangan", "money", ACCENT_GOLD),
            ("Quota / Day", "quota", ACCENT_GREEN),
            ("Kondisi Reel", "reel", ACCENT_PURPLE),
            ("Max Reel", "max_reel", FG_LIGHT),
            ("Tertangkap", "catch", ACCENT_GREEN),
            ("Next Day", "next_day", ACCENT_AMBER),
        ]
        card = tk.Frame(outer, bg=BG_CARD, padx=8, pady=6)
        card.pack(fill="x")

        for idx, (label_text, key, color) in enumerate(rows):
            self._vars[key] = tk.StringVar(value="--")
            tk.Label(
                card, text=f"{label_text:<12}:", bg=BG_CARD, fg=FG_MUTED, font=("Consolas", 9), anchor="w"
            ).grid(row=idx, column=0, sticky="w", pady=1)
            val_lbl = tk.Label(
                card,
                textvariable=self._vars[key],
                bg=BG_CARD,
                fg=color,
                font=("Consolas", 9, "bold"),
                anchor="w",
                width=32,
            )
            val_lbl.grid(row=idx, column=1, sticky="w", padx=(4, 0), pady=1)
            if key == "next_day":
                self._next_day_label = val_lbl

        self._build_finetune_panel(outer)

    def _build_finetune_panel(self, outer: tk.Frame) -> None:
        panel = tk.Frame(outer, bg=BG_KEYS, padx=8, pady=5)
        panel.pack(fill="x", pady=(6, 0))

        tk.Label(
            panel, text="FINE-TUNING & HOTKEY LIVE", bg=BG_KEYS, fg=ACCENT_CYAN, font=("Consolas", 8, "bold")
        ).pack(anchor="w", pady=(0, 2))

        for key, fg in (("ft_timing", ACCENT_GOLD), ("ft_mode", FG_LIGHT), ("ft_controls", FG_MUTED)):
            self._vars[key] = tk.StringVar(value="")
            tk.Label(
                panel, textvariable=self._vars[key], bg=BG_KEYS, fg=fg, font=("Consolas", 8), anchor="w"
            ).pack(anchor="w")

    def _tick(self) -> None:
        root = self._root
        if root is None:
            return
        if self._stop_flag:
            if self._marker is not None:
                self._marker.destroy()
            root.destroy()
            return

        with self._lock:
            snap = self._latest
            visible = self._visible

        if not visible:
            root.withdraw()
            if self._marker is not None:
                self._marker.hide()
            root.after(self.REFRESH_MS, self._tick)
            return

        root.deiconify()
        if snap is not None:
            self._apply_snapshot(root, snap)
            if self._marker is not None:
                self._marker.sync(snap, overlay_visible=visible)
        root.after(self.REFRESH_MS, self._tick)

    def _apply_snapshot(self, root: tk.Tk, snap: BotSnapshot) -> None:
        if snap.game is not None:
            pos = (snap.game.rect.left + 16, snap.game.rect.top + 42)
            if pos != self._last_pos:
                root.geometry(f"+{pos[0]}+{pos[1]}")
                self._last_pos = pos

        tel = snap.telemetry
        cfg = snap.config
        self._vars["status"].set("RUNNING" if snap.active else "PAUSED")
        if self._badge is not None:
            self._badge.configure(bg=ACCENT_GREEN if snap.active else ACCENT_AMBER)

        self._vars["activity"].set(snap.phase.value if snap.active else "IDLE (Tekan SPACE)")
        filled = int(round((snap.phase_progress if snap.active else 0.0) * 14))
        bar = "[" + "#" * filled + "-" * (14 - filled) + "]"
        self._vars["progress"].set(f"{bar} {snap.phase_remaining:.1f}s" if snap.active else "[--------------] 0.0s")

        eng = "ADAPTIVE" if cfg.timing_mode == TimingMode.ADAPTIVE else "FIXED"
        lat = f" {tel.ocr_latency_ms:.0f}ms" if tel.ocr_latency_ms > 0 else ""
        self._vars["sensor"].set(
            f"{eng}{lat} | {tel.screen_state.value} | B:{tel.last_bite_sec:.1f}s/{tel.bite_trigger_source}"
        )

        delta_str = f" ({format_currency(tel.money_delta)})" if tel.money_delta != 0 else ""
        ocr_tag = "" if tel.ocr_active else " [OCR off]"
        self._vars["money"].set(f"{tel.money_text}{delta_str}{ocr_tag}")

        pips = "●" * min(tel.quota_done, tel.quota_total) + "○" * max(0, tel.quota_total - tel.quota_done)
        self._vars["quota"].set(f"{tel.quota_done}/{tel.quota_total} {pips} (Day {tel.day_number})")

        mode = "HOLD" if cfg.reel_mode == ReelMode.HOLD else "RAPID"
        reel_pct = f"{tel.reel_fill_pct:.0f}%" if tel.reel_status in (ReelStatus.REELING, ReelStatus.MAX_REEL) else ""
        self._vars["reel"].set(f"{tel.reel_status.value} [{mode}] {reel_pct}".strip())
        self._vars["max_reel"].set(
            f"{tel.reel_elapsed:.2f}s (Last:{tel.last_reel_sec:.2f}s {tel.reel_stop_source} | Max:{tel.max_reel_recorded:.2f}s)"
        )

        rate = (tel.total_caught / (snap.active_seconds / 3600.0)) if snap.active_seconds >= 10 else 0.0
        rate_str = f" {rate:.0f}/j" if rate > 0 else ""
        self._vars["catch"].set(f"{tel.last_catch_status} | #{tel.total_caught}{rate_str}")

        nd_label, nd_color = describe_next_day_status(snap)
        coord_s = f"@({snap.next_day_pos.x},{snap.next_day_pos.y})" if snap.next_day_pos else ""
        self._vars["next_day"].set(f"{nd_label} {coord_s} D:{tel.days_completed}".strip())
        if self._next_day_label is not None:
            self._next_day_label.configure(fg=nd_color)

        marker_tag = "ON" if snap.show_next_day_marker else "OFF"
        if cfg.timing_mode == TimingMode.ADAPTIVE:
            self._vars["ft_timing"].set(
                f"[F1/F2] MaxBite:{cfg.bite_max_wait:.2f}s | [F3/F4] MaxHold:{cfg.hold_max_duration:.2f}s"
            )
        else:
            self._vars["ft_timing"].set(
                f"[F1/F2] Bite:{cfg.bite_delay:.2f}s (-/+0.1) | [F3/F4] Hold:{cfg.hold_duration:.2f}s (-/+0.25)"
            )
        self._vars["ft_mode"].set(
            f"[INS] {eng} | [F5] {mode} | [F7] PinND | [F11] ShowND:{marker_tag}"
        )
        self._vars["ft_controls"].set(
            "[SPACE] ON/OFF | [F6] HUD | [F8/F9] Pin/Unpin Spot | [F10] Exit"
        )
