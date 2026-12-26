"""Win32 screen capture + persistent Windows WinRT OCR telemetry adapter."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import threading
from typing import Optional

from fishinc_bot.domain.models import GameWindowInfo, OcrLine
from fishinc_bot.infrastructure.win32.screen_capture import capture_window_bmp

CREATE_NO_WINDOW = 0x08000000
WORKER_SCRIPT = Path(__file__).resolve().with_name("ocr_worker.ps1")


class Win32OcrTelemetryAdapter:
    """Captures FishingInc frames and runs persistent WinRT OCR without external packages."""

    def __init__(self, enabled: bool = True) -> None:
        self._enabled = enabled
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._ready = False
        self._tmp_dir = Path(tempfile.gettempdir()) / "fishinc_bot_ocr"
        self._frame_path = self._tmp_dir / "frame.bmp"

    @property
    def is_ready(self) -> bool:
        return self._enabled and self._ready

    def _ensure_worker(self) -> bool:
        if not self._enabled:
            return False
        if self._proc is not None and self._proc.poll() is None:
            return self._ready

        self._ready = False
        if not WORKER_SCRIPT.exists():
            return False
        try:
            self._tmp_dir.mkdir(parents=True, exist_ok=True)
            self._proc = subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(WORKER_SCRIPT),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                creationflags=CREATE_NO_WINDOW,
            )
            assert self._proc.stdout is not None
            banner = self._proc.stdout.readline().strip()
            if banner:
                meta = json.loads(banner)
                self._ready = bool(meta.get("ready"))
        except Exception:
            self._ready = False
            self._terminate_proc()
        return self._ready

    def analyze_image_file(self, image_path: Path) -> Optional[list[OcrLine]]:
        """Run WinRT OCR on an image file on disk and return parsed OcrLine objects."""
        with self._lock:
            if not self._ensure_worker():
                return None
            assert self._proc is not None and self._proc.stdin and self._proc.stdout
            try:
                self._proc.stdin.write(str(image_path.resolve()) + "\n")
                self._proc.stdin.flush()
                raw_line = self._proc.stdout.readline().strip()
                if not raw_line:
                    return None
                payload = json.loads(raw_line)
                if not payload.get("ok"):
                    return None
                raw_items = payload.get("lines") or []
                if isinstance(raw_items, dict):
                    raw_items = [raw_items]
                return [
                    OcrLine(
                        text=str(item.get("text", "")),
                        x=int(item.get("x", 0)),
                        y=int(item.get("y", 0)),
                        width=int(item.get("w", 1)),
                        height=int(item.get("h", 1)),
                    )
                    for item in raw_items
                ]
            except Exception:
                self._terminate_proc()
                return None

    def capture_ocr_lines(self, game: GameWindowInfo) -> Optional[list[OcrLine]]:
        if not self._enabled:
            return None
        if not capture_window_bmp(game, self._frame_path):
            return None
        return self.analyze_image_file(self._frame_path)

    def _terminate_proc(self) -> None:
        if self._proc is not None:
            try:
                if self._proc.stdin and self._proc.poll() is None:
                    self._proc.stdin.write("EXIT\n")
                    self._proc.stdin.flush()
                self._proc.wait(timeout=1.0)
            except Exception:
                try:
                    self._proc.kill()
                    self._proc.wait(timeout=0.5)
                except Exception:
                    pass
            finally:
                for stream in (self._proc.stdin, self._proc.stdout):
                    if stream is not None:
                        try:
                            stream.close()
                        except Exception:
                            pass
            self._proc = None
        self._ready = False

    def close(self) -> None:
        with self._lock:
            self._terminate_proc()
        try:
            if self._frame_path.exists():
                self._frame_path.unlink()
        except OSError:
            pass
