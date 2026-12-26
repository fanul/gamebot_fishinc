"""Click-through visual crosshair marker highlighting the Next Day button target."""

from __future__ import annotations

import tkinter as tk
from typing import Optional

from fishinc_bot.domain.models import BotSnapshot, Point
from fishinc_bot.infrastructure.win32.bindings import (
    GWL_EXSTYLE,
    WS_EX_LAYERED,
    WS_EX_NOACTIVATE,
    WS_EX_TOOLWINDOW,
    WS_EX_TOPMOST,
    WS_EX_TRANSPARENT,
    user32,
)

TRANSPARENT_KEY = "#010203"
BG_PILL = "#0F172A"
COLOR_ACTIVE = "#22C55E"
COLOR_DEFAULT = "#F59E0B"
COLOR_DISABLED = "#EF4444"


def apply_click_through_style(widget: tk.Misc) -> None:
    """Apply Win32 click-through, topmost, and no-activate extended window styles."""
    try:
        widget.update_idletasks()
        hwnd = user32.GetParent(widget.winfo_id()) or widget.winfo_id()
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


def describe_next_day_status(snap: BotSnapshot) -> tuple[str, str]:
    """Return (status_label, accent_hex) describing Next Day target readiness."""
    source = snap.telemetry.next_day_source
    if not snap.config.auto_next_day:
        return ("NONAKTIF (OFF)", COLOR_DISABLED)
    if snap.next_day_pos is None:
        return ("BELUM TERDETEKSI", COLOR_DISABLED)
    if source in ("OCR", "PIN F7"):
        return (f"AKTIF [{source}]", COLOR_ACTIVE)
    return ("DEFAULT (Tekan F7)", COLOR_DEFAULT)


class NextDayMarkerWindow:
    """Transparent click-through crosshair centered on the active Next Day target coordinate."""

    WIDTH = 240
    HEIGHT = 86
    CROSS_X = WIDTH // 2
    CROSS_Y = 54

    def __init__(self, root: tk.Tk) -> None:
        self._win = tk.Toplevel(root)
        self._win.overrideredirect(True)
        self._win.attributes("-topmost", True)
        self._win.attributes("-transparentcolor", TRANSPARENT_KEY)
        self._win.configure(bg=TRANSPARENT_KEY)
        self._win.withdraw()

        self._canvas = tk.Canvas(
            self._win,
            width=self.WIDTH,
            height=self.HEIGHT,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
        )
        self._canvas.pack()

        cx, cy = self.CROSS_X, self.CROSS_Y
        self._pill_bg = self._canvas.create_rectangle(
            8, 4, self.WIDTH - 8, 28, fill=BG_PILL, outline=COLOR_DEFAULT, width=2
        )
        self._pill_text = self._canvas.create_text(
            cx, 16, text="NEXT DAY", fill=COLOR_DEFAULT, font=("Consolas", 8, "bold")
        )
        self._ring = self._canvas.create_oval(cx - 18, cy - 18, cx + 18, cy + 18, outline=COLOR_DEFAULT, width=2)
        self._h_line = self._canvas.create_line(cx - 26, cy, cx + 26, cy, fill=COLOR_DEFAULT, width=2)
        self._v_line = self._canvas.create_line(cx, cy - 26, cx, cy + 26, fill=COLOR_DEFAULT, width=2)
        self._dot = self._canvas.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill=COLOR_DEFAULT, outline="#FFFFFF")

        apply_click_through_style(self._win)
        self._last_pos: Optional[Point] = None
        self._shown = False

    def sync(self, snap: BotSnapshot, overlay_visible: bool) -> None:
        should_show = overlay_visible and snap.show_next_day_marker and snap.next_day_pos is not None
        if not should_show:
            self.hide()
            return

        pos = snap.next_day_pos
        assert pos is not None
        label, color = describe_next_day_status(snap)
        text = f"NEXT DAY {label} ({pos.x},{pos.y})"

        self._canvas.itemconfigure(self._pill_bg, outline=color)
        self._canvas.itemconfigure(self._pill_text, text=text, fill=color)
        self._canvas.itemconfigure(self._ring, outline=color)
        self._canvas.itemconfigure(self._h_line, fill=color)
        self._canvas.itemconfigure(self._v_line, fill=color)
        self._canvas.itemconfigure(self._dot, fill=color)

        if pos != self._last_pos:
            win_x = pos.x - self.CROSS_X
            win_y = pos.y - self.CROSS_Y
            self._win.geometry(f"{self.WIDTH}x{self.HEIGHT}+{win_x}+{win_y}")
            self._last_pos = pos

        if not self._shown:
            self._win.deiconify()
            apply_click_through_style(self._win)
            self._shown = True

    def hide(self) -> None:
        if self._shown:
            self._win.withdraw()
            self._shown = False

    def destroy(self) -> None:
        try:
            self._win.destroy()
        except Exception:
            pass
