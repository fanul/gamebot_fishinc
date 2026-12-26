"""Fast Win32 GDI in-memory BGRA capture and downscaled ROI BMP writer for WinRT OCR."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path
import struct
from typing import Optional

import numpy as np

from fishinc_bot.domain.models import GameWindowInfo

gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)

SRCCOPY = 0x00CC0020
DIB_RGB_COLORS = 0
PW_RENDERFULLCONTENT = 0x00000002


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3),
    ]


user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.BitBlt.argtypes = [
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.DWORD,
]
gdi32.BitBlt.restype = wintypes.BOOL
gdi32.GetDIBits.argtypes = [
    wintypes.HDC,
    wintypes.HBITMAP,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.c_void_p,
    ctypes.POINTER(BITMAPINFO),
    wintypes.UINT,
]
gdi32.GetDIBits.restype = ctypes.c_int
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL


def write_bgra_bmp(path: Path, width: int, height: int, bgra_bytes: bytes) -> None:
    """Write bottom-up 32-bit BGRA pixel bytes into a valid Windows BMP file."""
    file_size = 14 + 40 + len(bgra_bytes)
    file_header = struct.pack("<2sIHHI", b"BM", file_size, 0, 0, 54)
    info_header = struct.pack(
        "<IiiHHIIiiII", 40, width, height, 1, 32, 0, len(bgra_bytes), 0, 0, 0, 0
    )
    path.write_bytes(file_header + info_header + bgra_bytes)


def capture_rect_bgra(
    left: int,
    top: int,
    width: int,
    height: int,
    fallback_hwnd: int = 0,
) -> Optional[bytes]:
    """Capture an arbitrary screen rectangle directly into bottom-up BGRA bytes."""
    if width <= 0 or height <= 0:
        return None
    screen_dc = user32.GetDC(None)
    if not screen_dc:
        return None

    mem_dc = None
    bitmap = None
    old_obj = None
    try:
        mem_dc = gdi32.CreateCompatibleDC(screen_dc)
        if not mem_dc:
            return None
        bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
        if not bitmap:
            return None
        old_obj = gdi32.SelectObject(mem_dc, bitmap)

        ok = bool(gdi32.BitBlt(mem_dc, 0, 0, width, height, screen_dc, left, top, SRCCOPY))
        if not ok and fallback_hwnd:
            ok = bool(user32.PrintWindow(fallback_hwnd, mem_dc, PW_RENDERFULLCONTENT))
        if not ok:
            return None

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = height
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0

        buf = ctypes.create_string_buffer(width * height * 4)
        rows = gdi32.GetDIBits(mem_dc, bitmap, 0, height, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
        return buf.raw if rows == height else None
    finally:
        if old_obj and mem_dc:
            gdi32.SelectObject(mem_dc, old_obj)
        if bitmap:
            gdi32.DeleteObject(bitmap)
        if mem_dc:
            gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)


def capture_window_bmp(
    game: GameWindowInfo,
    output_path: Path,
    region: Optional[tuple[float, float, float, float]] = None,
    max_width: int = 960,
) -> Optional[tuple[int, int, float, float]]:
    """
    Capture the game window (or fractional ROI) as a fast downscaled BMP for WinRT OCR.
    Returns (offset_x, offset_y, scale_x, scale_y) to remap OCR boxes to full window pixels.
    """
    rect = game.rect
    if rect.width <= 0 or rect.height <= 0:
        return None

    if region is not None:
        rx0, ry0, rx1, ry1 = region
        off_x = max(0, int(rect.width * rx0))
        off_y = max(0, int(rect.height * ry0))
        cap_w = max(32, int(rect.width * (rx1 - rx0)))
        cap_h = max(32, int(rect.height * (ry1 - ry0)))
        cap_w = min(cap_w, rect.width - off_x)
        cap_h = min(cap_h, rect.height - off_y)
    else:
        off_x, off_y, cap_w, cap_h = 0, 0, rect.width, rect.height

    raw = capture_rect_bgra(
        rect.left + off_x,
        rect.top + off_y,
        cap_w,
        cap_h,
        fallback_hwnd=game.hwnd if region is None else 0,
    )
    if raw is None:
        return None

    step = max(1, cap_w // max_width) if max_width > 0 and cap_w > max_width else 1
    if step > 1:
        arr = np.frombuffer(raw, dtype=np.uint8).reshape((cap_h, cap_w, 4))
        small = np.ascontiguousarray(arr[::step, ::step, :])
        out_h, out_w = small.shape[0], small.shape[1]
        write_bgra_bmp(output_path, out_w, out_h, small.tobytes())
        return (off_x, off_y, cap_w / float(out_w), cap_h / float(out_h))

    write_bgra_bmp(output_path, cap_w, cap_h, raw)
    return (off_x, off_y, 1.0, 1.0)
