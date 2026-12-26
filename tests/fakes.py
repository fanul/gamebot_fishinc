"""In-memory test doubles for hexagonal architecture ports."""

from __future__ import annotations

from typing import Callable, Optional

from fishinc_bot.domain.enums import HotkeyAction
from fishinc_bot.domain.models import BotConfig, GameWindowInfo, OcrLine, Point, WindowRect


class FakeClock:
    """Deterministic virtual clock so timing tests run instantaneously."""

    def __init__(self, initial: float = 0.0) -> None:
        self.now = initial
        self.on_sleep: Optional[Callable[[float], None]] = None

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += max(0.0, seconds)
        if self.on_sleep is not None:
            self.on_sleep(self.now)


class FakeMouse:
    """Records all mouse events and tracks left-button down/up invariants."""

    def __init__(self) -> None:
        self.events: list[tuple[str, object]] = []
        self.is_down = False
        self.force_release_count = 0

    def move(self, point: Point) -> None:
        self.events.append(("move", point))

    def left_down(self) -> None:
        self.is_down = True
        self.events.append(("down", None))

    def left_up(self) -> None:
        if self.is_down:
            self.is_down = False
            self.events.append(("up", None))

    def force_release(self) -> None:
        self.force_release_count += 1
        if self.is_down:
            self.is_down = False
            self.events.append(("force_up", None))

    def click(self, hold_sec: float = 0.045) -> None:
        self.events.append(("click", hold_sec))


class FakeWindowManager:
    """Configurable in-memory WindowManagerPort test double."""

    def __init__(
        self,
        game: Optional[GameWindowInfo] = None,
        foreground_hwnd: int = 0,
        cursor: Point = Point(500, 500),
    ) -> None:
        self.game = game
        self.foreground_hwnd = foreground_hwnd
        self.cursor = cursor
        self.window_valid = True
        self.focused_hwnds: list[int] = []

    def find_game_window(self) -> Optional[GameWindowInfo]:
        return self.game

    def is_window_valid(self, hwnd: int) -> bool:
        return self.window_valid and self.game is not None and self.game.hwnd == hwnd

    def get_window_rect(self, hwnd: int) -> Optional[WindowRect]:
        if self.game and self.game.hwnd == hwnd:
            return self.game.rect
        return None

    def get_foreground_window(self) -> int:
        return self.foreground_hwnd

    def is_relevant_foreground(self, game_hwnd: Optional[int]) -> bool:
        return bool(game_hwnd and self.foreground_hwnd == game_hwnd)

    def focus_window(self, hwnd: int) -> bool:
        self.focused_hwnds.append(hwnd)
        self.foreground_hwnd = hwnd
        return True

    def get_cursor_pos(self) -> Point:
        return self.cursor


class FakeConfigRepository:
    """In-memory ConfigRepositoryPort double."""

    def __init__(self, initial: Optional[BotConfig] = None) -> None:
        self.stored = (initial or BotConfig()).copy()
        self.save_count = 0

    def load(self) -> BotConfig:
        return self.stored.copy()

    def save(self, config: BotConfig) -> None:
        self.stored = config.copy()
        self.save_count += 1


class FakeHotkeyListener:
    """No-op HotkeyListenerPort double capturing registered callbacks."""

    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self.on_action: Optional[Callable[[HotkeyAction], None]] = None

    def start(
        self,
        on_action: Callable[[HotkeyAction], None],
        is_bot_active: Callable[[], bool],
        is_relevant_foreground: Callable[[], bool],
        on_error: Callable[[str], None],
    ) -> None:
        self.started = True
        self.on_action = on_action

    def stop(self) -> None:
        self.stopped = True


class FakeRenderer:
    """Captures rendered snapshots without writing to stdout."""

    def __init__(self) -> None:
        self.snapshots: list[object] = []
        self.setup_called = False
        self.teardown_called = False

    def setup(self) -> None:
        self.setup_called = True

    def render(self, snapshot: object) -> None:
        self.snapshots.append(snapshot)

    def teardown(self) -> None:
        self.teardown_called = True


class FakeScreenTelemetry:
    """In-memory ScreenTelemetryPort returning static or scripted sequences of OCR lines."""

    def __init__(
        self,
        lines: Optional[list[OcrLine]] = None,
        scripted: Optional[Callable[[float, Optional[tuple[float, float, float, float]]], Optional[list[OcrLine]]]] = None,
        clock: Optional[FakeClock] = None,
    ) -> None:
        self.lines = lines
        self.scripted = scripted
        self.clock = clock
        self.closed = False
        self.calls: list[Optional[tuple[float, float, float, float]]] = []

    @property
    def is_ready(self) -> bool:
        return True

    @property
    def last_latency_ms(self) -> float:
        return 32.5

    def capture_ocr_lines(
        self,
        game: GameWindowInfo,
        region: Optional[tuple[float, float, float, float]] = None,
    ) -> Optional[list[OcrLine]]:
        self.calls.append(region)
        if self.scripted is not None:
            now = self.clock.now if self.clock is not None else 0.0
            return self.scripted(now, region)
        return self.lines

    def close(self) -> None:
        self.closed = True


class FakeVision:
    """In-memory VisionPort returning scripted bobber patches and window thumbnails."""

    def __init__(
        self,
        bobber_fn: Optional[Callable[[float], object]] = None,
        thumb_fn: Optional[Callable[[float], object]] = None,
        clock: Optional[FakeClock] = None,
    ) -> None:
        self.bobber_fn = bobber_fn
        self.thumb_fn = thumb_fn
        self.clock = clock

    def capture_bobber_patch(self, game: GameWindowInfo, aim: Point, radius: int = 75) -> Optional[object]:
        if self.bobber_fn is None:
            return None
        return self.bobber_fn(self.clock.now if self.clock else 0.0)

    def capture_window_thumb(self, game: GameWindowInfo, size: tuple[int, int] = (160, 90)) -> Optional[object]:
        if self.thumb_fn is None:
            return None
        return self.thumb_fn(self.clock.now if self.clock else 0.0)

    def frame_diff_stats(self, frame_a: object, frame_b: object) -> tuple[float, float]:
        from fishinc_bot.infrastructure.win32.vision import compute_frame_diff_stats

        return compute_frame_diff_stats(frame_a, frame_b)


class FakeOverlay:
    """In-memory OverlayPort recording visibility and snapshots."""

    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self.visible = True
        self.snapshots: list[object] = []

    def start(self) -> None:
        self.started = True

    def update(self, snapshot: object) -> None:
        self.snapshots.append(snapshot)

    def set_visible(self, visible: bool) -> None:
        self.visible = visible

    def stop(self) -> None:
        self.stopped = True
