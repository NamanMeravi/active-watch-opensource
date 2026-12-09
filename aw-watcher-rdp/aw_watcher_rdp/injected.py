"""Injected-input counter.

Low-level mouse and keyboard hooks (WH_MOUSE_LL / WH_KEYBOARD_LL) on a
dedicated thread with its own message loop. For every event only one bit is
looked at: whether Windows flagged it as injected (LLMHF_INJECTED /
LLKHF_INJECTED), which is how most remote-control tools deliver input.

PRIVACY: key codes, scan codes, positions and timings are never read or
stored - the callbacks only increment two counters per second.

If the hooks cannot be installed (blocked by endpoint security) the counter
reports None and the watcher carries on with the other signals.
"""

import ctypes
import logging
import threading
import time
from collections import deque
from ctypes import wintypes
from typing import Deque, Dict, List, Optional

logger = logging.getLogger(__name__)

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
LLKHF_INJECTED = 0x10
LLMHF_INJECTED = 0x01
WM_QUIT = 0x0012


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


_HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class InjectedInputCounter:
    def __init__(self, window_seconds: int = 30):
        self.window = int(window_seconds)
        # per-second buckets: [second, injected, total]
        self._buckets: Deque[List[int]] = deque()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._thread_id = 0
        self.available = False

    def _count(self, injected: bool) -> None:
        now = int(time.monotonic())
        with self._lock:
            if not self._buckets or self._buckets[-1][0] != now:
                self._buckets.append([now, 0, 0])
            bucket = self._buckets[-1]
            bucket[2] += 1
            if injected:
                bucket[1] += 1

    def snapshot(self) -> Optional[Dict[str, int]]:
        if not self.available:
            return None
        cutoff = int(time.monotonic()) - self.window
        with self._lock:
            while self._buckets and self._buckets[0][0] < cutoff:
                self._buckets.popleft()
            injected = sum(b[1] for b in self._buckets)
            total = sum(b[2] for b in self._buckets)
        return {"injected": injected, "total": total}

    def start(self) -> None:
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(ready,),
                                        name="injected-input-hooks", daemon=True)
        self._thread.start()
        ready.wait(5)

    def stop(self) -> None:
        if self._thread_id:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)

    def _run(self, ready: threading.Event) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32.SetWindowsHookExW.argtypes = [ctypes.c_int, _HOOKPROC, wintypes.HINSTANCE,
                                             wintypes.DWORD]
        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM,
                                          wintypes.LPARAM]
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        self._thread_id = kernel32.GetCurrentThreadId()

        def keyboard(code, wparam, lparam):
            if code >= 0:
                flags = ctypes.cast(lparam, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents.flags
                self._count(bool(flags & LLKHF_INJECTED))
            return user32.CallNextHookEx(None, code, wparam, lparam)

        def mouse(code, wparam, lparam):
            if code >= 0:
                flags = ctypes.cast(lparam, ctypes.POINTER(_MSLLHOOKSTRUCT)).contents.flags
                self._count(bool(flags & LLMHF_INJECTED))
            return user32.CallNextHookEx(None, code, wparam, lparam)

        # Keep references so the callbacks are not garbage-collected.
        self._procs = (_HOOKPROC(keyboard), _HOOKPROC(mouse))
        module = kernel32.GetModuleHandleW(None)
        hooks = [user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._procs[0], module, 0),
                 user32.SetWindowsHookExW(WH_MOUSE_LL, self._procs[1], module, 0)]
        if not all(hooks):
            logger.warning("Input hooks unavailable (error %s); injected-input signal off",
                           ctypes.get_last_error())
            for hook in hooks:
                if hook:
                    user32.UnhookWindowsHookEx(hook)
            ready.set()
            return
        self.available = True
        ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        for hook in hooks:
            user32.UnhookWindowsHookEx(hook)
        self.available = False
