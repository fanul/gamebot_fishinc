"""Win32 WH_KEYBOARD_LL hotkey listener that suppresses Spacebar leaks into FishingInc."""

from __future__ import annotations

import ctypes
import threading
from typing import Callable, Optional

from fishinc_bot.domain.enums import HotkeyAction
from fishinc_bot.infrastructure.win32.bindings import (
    HOOKPROC,
    KBDLLHOOKSTRUCT,
    LLKHF_INJECTED,
    MSG,
    VK_F1,
    VK_F2,
    VK_F3,
    VK_F4,
    VK_F5,
    VK_F6,
    VK_F7,
    VK_F8,
    VK_F9,
    VK_F10,
    VK_F11,
    VK_INSERT,
    VK_SPACE,
    WH_KEYBOARD_LL,
    WM_KEYDOWN,
    WM_KEYUP,
    WM_QUIT,
    WM_SYSKEYDOWN,
    WM_SYSKEYUP,
    kernel32,
    user32,
)

VK_ACTION_MAP: dict[int, HotkeyAction] = {
    VK_SPACE: HotkeyAction.TOGGLE_BOT,
    VK_INSERT: HotkeyAction.TOGGLE_TIMING_MODE,
    VK_F6: HotkeyAction.TOGGLE_OVERLAY,
    VK_F7: HotkeyAction.LOCK_NEXT_DAY,
    VK_F8: HotkeyAction.LOCK_SPOT,
    VK_F9: HotkeyAction.UNLOCK_SPOT,
    VK_F1: HotkeyAction.DECREASE_BITE_DELAY,
    VK_F2: HotkeyAction.INCREASE_BITE_DELAY,
    VK_F3: HotkeyAction.DECREASE_HOLD_DURATION,
    VK_F4: HotkeyAction.INCREASE_HOLD_DURATION,
    VK_F5: HotkeyAction.TOGGLE_REEL_MODE,
    VK_F10: HotkeyAction.EXIT_BOT,
    VK_F11: HotkeyAction.TOGGLE_NEXT_DAY_MARKER,
}


class Win32HotkeyListener:
    """Runs a dedicated Win32 message-pump thread for low-level keyboard shortcuts."""

    def __init__(self, global_space: bool = False) -> None:
        self._global_space = global_space
        self._hook_id: Optional[int] = None
        self._hook_proc: Optional[HOOKPROC] = None
        self._thread: Optional[threading.Thread] = None
        self._thread_id: int = 0
        self._keys_down: set[int] = set()

    @property
    def is_installed(self) -> bool:
        return self._hook_id is not None

    def start(
        self,
        on_action: Callable[[HotkeyAction], None],
        is_bot_active: Callable[[], bool],
        is_relevant_foreground: Callable[[], bool],
        on_error: Callable[[str], None],
    ) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._run_pump,
            args=(on_action, is_bot_active, is_relevant_foreground, on_error),
            name="win32-hotkey-hook",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(timeout=1.5)
            self._thread = None
        self._thread_id = 0

    def _run_pump(
        self,
        on_action: Callable[[HotkeyAction], None],
        is_bot_active: Callable[[], bool],
        is_relevant_foreground: Callable[[], bool],
        on_error: Callable[[str], None],
    ) -> None:
        self._thread_id = int(kernel32.GetCurrentThreadId())

        def _low_level_proc(n_code: int, w_param: int, l_param: int) -> int:
            if n_code >= 0 and l_param:
                kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                vk = int(kb.vkCode)
                action = VK_ACTION_MAP.get(vk)
                if action is not None and not (kb.flags & LLKHF_INJECTED):
                    if w_param in (WM_KEYUP, WM_SYSKEYUP):
                        was_consumed = vk in self._keys_down
                        self._keys_down.discard(vk)
                        if was_consumed and vk == VK_SPACE:
                            return 1
                    elif w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                        allowed = self._should_handle(vk, is_bot_active, is_relevant_foreground)
                        if allowed:
                            if vk not in self._keys_down:
                                self._keys_down.add(vk)
                                threading.Thread(
                                    target=on_action,
                                    args=(action,),
                                    daemon=True,
                                ).start()
                            if vk == VK_SPACE:
                                return 1
            return user32.CallNextHookEx(self._hook_id, n_code, w_param, l_param)

        self._hook_proc = HOOKPROC(_low_level_proc)
        hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._hook_proc, None, 0)
        if not hook:
            on_error("Gagal memasang keyboard hook Windows! Coba jalankan CMD sebagai Admin.")
            return
        self._hook_id = hook

        try:
            msg = MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if self._hook_id:
                user32.UnhookWindowsHookEx(self._hook_id)
                self._hook_id = None
            self._keys_down.clear()

    def _should_handle(
        self,
        vk: int,
        is_bot_active: Callable[[], bool],
        is_relevant_foreground: Callable[[], bool],
    ) -> bool:
        if vk == VK_SPACE:
            return is_bot_active() or self._global_space or is_relevant_foreground()
        return is_bot_active() or is_relevant_foreground()
