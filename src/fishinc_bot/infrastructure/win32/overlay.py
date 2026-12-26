"""Always-on-top click-through tkinter HUD overlay showing live Fishing Inc telemetry."""

from __future__ import annotations

import threading
import tkinter as tk
from typing import Optional

from fishinc_bot.domain.enums import ReelMode, ReelStatus
from fishinc_bot.domain.models import BotSnapshot
from fishinc_bot.domain.telemetry_parser import format_currency
from fishinc_bot.infrastructure.win32.bindings import (
    GWL_EXSTYLE,
    WS_EX_LAYERED,
    WS_EX_NOACTIVATE,
    WS_EX_TOOLWINDOW,
    WS_EX_TOPMOST,
    WS_EX_TRANSPARENT,
    user32,
)

BG_DARK = "#0F172A"
BG_CARD = "#1E293B"
FG_MUTED = "#94A3B8"
FG_LIGHT = "#F8FAFC"
ACCENT_GREEN = "#22C55E"
ACCENT_AMBER = "#F59E0B"
ACCENT_CYAN = "#38BDF8"
ACCENT_GOLD = "#FACC15"
ACCENT_PURPLE = "#C084FC"


class TkHudOverlay:
    """Click-through transparent telemetry HUD anchored over the FishingInc window."""

    REFRESH_MS = 120

    def __init__(self, enabled: bool = True, alpha: float = 0.88) -> None:
        self._enabled = enabled
        self._alpha = alpha
        self._lock = threading.Lock()
        self._latest: Optional[BotSnapshot] = None
        self._visible = enabled
        self._stop_flag = False
        self._thread: Optional[threading.Thread] = None
        self._root: Optional[tk.Tk] = None
        self._vars: dict[str, tk.StringVar] = {}
        self._badge: Optional[tk.Label] = None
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

    def _apply_click_through(self, root: tk.Tk) -> None:
        try:
            root.update_idletasks()
            hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            new_style = (
                style
                | WS_EX_LAYERED
                | WS_EX_TRANSPARENT
                | WS_EX_TOPMOST
                | WS_EX_NOACTIVATE
                | WS_EX_TOOLWINDOW
            )
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
        except Exception:
            pass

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
        self._apply_click_through(root)
        root.after(self.REFRESH_MS, self._tick)
        try:
            root.mainloop()
        except Exception:
            pass
        finally:
            self._root = None

    def _build_widgets(self, root: tk.Tk) -> None:
        outer = tk.Frame(root, bg=BG_DARK, padx=10, pady=8, highlightbackground=ACCENT_CYAN, highlightthickness=1)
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
            ("Keuangan", "money", ACCENT_GOLD),
            ("Quota / Day", "quota", ACCENT_GREEN),
            ("Kondisi Reel", "reel", ACCENT_PURPLE),
            ("Max Reel", "max_reel", FG_LIGHT),
            ("Tertangkap", "catch", ACCENT_GREEN),
            ("Next Day", "next_day", FG_MUTED),
        ]
        card = tk.Frame(outer, bg=BG_CARD, padx=8, pady=6)
        card.pack(fill="x")

        for idx, (label_text, key, color) in enumerate(rows):
            self._vars[key] = tk.StringVar(value="--")
            tk.Label(
                card, text=f"{label_text:<12}:", bg=BG_CARD, fg=FG_MUTED, font=("Consolas", 9), anchor="w"
            ).grid(row=idx, column=0, sticky="w", pady=1)
            tk.Label(
                card,
                textvariable=self._vars[key],
                bg=BG_CARD,
                fg=color,
                font=("Consolas", 9, "bold"),
                anchor="w",
                width=28,
            ).grid(row=idx, column=1, sticky="w", padx=(4, 0), pady=1)

        tk.Label(
            outer,
            text="SPACE:Toggle | F6:HUD | F7:NextDay | F8:Spot",
            bg=BG_DARK,
            fg=FG_MUTED,
            font=("Consolas", 8),
        ).pack(anchor="w", pady=(6, 0))

    def _tick(self) -> None:
        root = self._root
        if root is None:
            return
        if self._stop_flag:
            root.destroy()
            return

        with self._lock:
            snap = self._latest
            visible = self._visible

        if not visible:
            root.withdraw()
            root.after(self.REFRESH_MS, self._tick)
            return

        root.deiconify()
        if snap is not None:
            self._apply_snapshot(root, snap)
        root.after(self.REFRESH_MS, self._tick)

    def _apply_snapshot(self, root: tk.Tk, snap: BotSnapshot) -> None:
        if snap.game is not None:
            pos = (snap.game.rect.left + 16, snap.game.rect.top + 42)
            if pos != self._last_pos:
                root.geometry(f"+{pos[0]}+{pos[1]}")
                self._last_pos = pos

        tel = snap.telemetry
        self._vars["status"].set("RUNNING" if snap.active else "PAUSED")
        if self._badge is not None:
            self._badge.configure(bg=ACCENT_GREEN if snap.active else ACCENT_AMBER)

        self._vars["activity"].set(snap.phase.value if snap.active else "IDLE (Tekan SPACE)")
        filled = int(round((snap.phase_progress if snap.active else 0.0) * 14))
        bar = "[" + "#" * filled + "-" * (14 - filled) + "]"
        self._vars["progress"].set(f"{bar} {snap.phase_remaining:.1f}s" if snap.active else "[--------------] 0.0s")

        delta_str = f" ({format_currency(tel.money_delta)})" if tel.money_delta != 0 else ""
        ocr_tag = "" if tel.ocr_active else " [OCR off]"
        self._vars["money"].set(f"{tel.money_text}{delta_str}{ocr_tag}")

        pips = "●" * min(tel.quota_done, tel.quota_total) + "○" * max(0, tel.quota_total - tel.quota_done)
        self._vars["quota"].set(f"{tel.quota_done}/{tel.quota_total} {pips} (Day {tel.day_number})")

        mode = "HOLD" if snap.config.reel_mode == ReelMode.HOLD else "RAPID"
        reel_pct = f"{tel.reel_fill_pct:.0f}%" if tel.reel_status in (ReelStatus.REELING, ReelStatus.MAX_REEL) else ""
        self._vars["reel"].set(f"{tel.reel_status.value} [{mode}] {reel_pct}".strip())
        self._vars["max_reel"].set(
            f"{tel.reel_elapsed:.2f}s / {tel.reel_target:.2f}s (Max:{tel.max_reel_recorded:.2f}s)"
        )

        rate = (tel.total_caught / (snap.active_seconds / 3600.0)) if snap.active_seconds >= 10 else 0.0
        rate_str = f" {rate:.0f}/j" if rate > 0 else ""
        self._vars["catch"].set(f"{tel.last_catch_status} | #{tel.total_caught}{rate_str}")

        nd_state = "AUTO ON" if snap.config.auto_next_day else "OFF"
        self._vars["next_day"].set(f"{nd_state} [{tel.next_day_source}] Days:{tel.days_completed}")
