"""Hexagonal architecture ports decoupling domain/application from OS adapters."""

from __future__ import annotations

from typing import Callable, Optional, Protocol

from fishinc_bot.domain.enums import HotkeyAction
from fishinc_bot.domain.models import (
    BotConfig,
    BotSnapshot,
    GameWindowInfo,
    OcrLine,
    Point,
    WindowRect,
)


class MousePort(Protocol):
    """Port for sending OS-level pointer movement and left-button actions."""

    def move(self, point: Point) -> None: ...

    def left_down(self) -> None: ...

    def left_up(self) -> None: ...

    def force_release(self) -> None: ...

    def click(self, hold_sec: float = 0.045) -> None: ...


class WindowManagerPort(Protocol):
    """Port for discovering, focusing, and tracking the target game window."""

    def find_game_window(self) -> Optional[GameWindowInfo]: ...

    def is_window_valid(self, hwnd: int) -> bool: ...

    def get_window_rect(self, hwnd: int) -> Optional[WindowRect]: ...

    def get_foreground_window(self) -> int: ...

    def is_relevant_foreground(self, game_hwnd: Optional[int]) -> bool: ...

    def focus_window(self, hwnd: int) -> bool: ...

    def get_cursor_pos(self) -> Point: ...


class ConfigRepositoryPort(Protocol):
    """Port for loading and saving persistent bot configuration."""

    def load(self) -> BotConfig: ...

    def save(self, config: BotConfig) -> None: ...


class HotkeyListenerPort(Protocol):
    """Port for global/scoped keyboard shortcut interception."""

    def start(
        self,
        on_action: Callable[[HotkeyAction], None],
        is_bot_active: Callable[[], bool],
        is_relevant_foreground: Callable[[], bool],
        on_error: Callable[[str], None],
    ) -> None: ...

    def stop(self) -> None: ...


class ScreenTelemetryPort(Protocol):
    """Port for capturing the game screen and extracting Fast OCR text lines."""

    @property
    def is_ready(self) -> bool: ...

    @property
    def last_latency_ms(self) -> float: ...

    def capture_ocr_lines(
        self,
        game: GameWindowInfo,
        region: Optional[tuple[float, float, float, float]] = None,
    ) -> Optional[list[OcrLine]]: ...

    def close(self) -> None: ...


class VisionPort(Protocol):
    """Port for ultra-fast in-memory pixel/motion sensing around the bobber and HUD."""

    def capture_bobber_patch(
        self,
        game: GameWindowInfo,
        aim: Point,
        radius: int = 75,
    ) -> Optional[object]: ...

    def capture_window_thumb(
        self,
        game: GameWindowInfo,
        size: tuple[int, int] = (160, 90),
    ) -> Optional[object]: ...

    def frame_diff_stats(self, frame_a: object, frame_b: object) -> tuple[float, float]: ...


class OverlayPort(Protocol):
    """Port for an always-on-top click-through HUD overlay over the game."""

    def start(self) -> None: ...

    def update(self, snapshot: BotSnapshot) -> None: ...

    def set_visible(self, visible: bool) -> None: ...

    def stop(self) -> None: ...


class DashboardRendererPort(Protocol):
    """Port for rendering live status snapshots to the terminal."""

    def setup(self) -> None: ...

    def render(self, snapshot: BotSnapshot) -> None: ...

    def teardown(self) -> None: ...
