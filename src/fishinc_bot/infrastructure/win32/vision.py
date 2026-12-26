"""Ultra-fast in-memory numpy pixel/motion vision adapter for Fishing Inc."""

from __future__ import annotations

from typing import Optional

import numpy as np

from fishinc_bot.domain.models import GameWindowInfo, Point
from fishinc_bot.infrastructure.win32.screen_capture import capture_rect_bgra


def bgra_to_luma(raw: bytes, width: int, height: int) -> np.ndarray:
    """Convert raw BGRA bytes into a 2D float32 luminance array."""
    arr = np.frombuffer(raw, dtype=np.uint8).reshape((height, width, 4))
    return (
        arr[:, :, 0].astype(np.float32) * 0.114
        + arr[:, :, 1].astype(np.float32) * 0.587
        + arr[:, :, 2].astype(np.float32) * 0.299
    )


def compute_frame_diff_stats(
    frame_a: object,
    frame_b: object,
    spike_thresh: float = 28.0,
) -> tuple[float, float]:
    """Return (mean_abs_diff, high_change_pixel_ratio) between two 2D luma arrays."""
    a = np.asarray(frame_a, dtype=np.float32)
    b = np.asarray(frame_b, dtype=np.float32)
    if a.shape != b.shape or a.size == 0:
        return (0.0, 0.0)
    diff = np.abs(a - b)
    mad = float(np.mean(diff))
    ratio = float(np.mean(diff >= spike_thresh))
    return (mad, ratio)


class Win32VisionAdapter:
    """Implements VisionPort using direct GDI32 BitBlt + numpy (zero disk I/O)."""

    def capture_bobber_patch(
        self,
        game: GameWindowInfo,
        aim: Point,
        radius: int = 75,
    ) -> Optional[np.ndarray]:
        rect = game.rect
        left = max(rect.left, aim.x - radius)
        top = max(rect.top, aim.y - radius)
        right = min(rect.right, aim.x + radius)
        bottom = min(rect.bottom, aim.y + radius)
        w = right - left
        h = bottom - top
        if w < 20 or h < 20:
            return None
        raw = capture_rect_bgra(left, top, w, h)
        if raw is None:
            return None
        luma = bgra_to_luma(raw, w, h)
        # Downsample 2x if patch is large so diff math stays <0.3ms
        if w >= 120 and h >= 120:
            return luma[::2, ::2]
        return luma

    def capture_window_thumb(
        self,
        game: GameWindowInfo,
        size: tuple[int, int] = (160, 90),
    ) -> Optional[np.ndarray]:
        rect = game.rect
        if rect.width < 64 or rect.height < 64:
            return None
        raw = capture_rect_bgra(rect.left, rect.top, rect.width, rect.height)
        if raw is None:
            return None
        target_w, target_h = max(16, size[0]), max(16, size[1])
        step_x = max(1, rect.width // target_w)
        step_y = max(1, rect.height // target_h)
        arr = np.frombuffer(raw, dtype=np.uint8).reshape((rect.height, rect.width, 4))
        small = arr[::step_y, ::step_x, :]
        return (
            small[:, :, 0].astype(np.float32) * 0.114
            + small[:, :, 1].astype(np.float32) * 0.587
            + small[:, :, 2].astype(np.float32) * 0.299
        )

    def frame_diff_stats(self, frame_a: object, frame_b: object) -> tuple[float, float]:
        return compute_frame_diff_stats(frame_a, frame_b)
