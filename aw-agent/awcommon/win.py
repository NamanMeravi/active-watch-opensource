"""Read-only Windows helpers shared by the watchers (ctypes + psutil only)."""

import ctypes
import fnmatch
import sys
from ctypes import wintypes
from typing import Callable, Dict, Iterable, List, Optional, Tuple

ProcessTable = Dict[int, Tuple[str, int]]  # pid -> (lowercase exe name, parent pid)


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def process_table() -> ProcessTable:
    """pid -> (exe name, parent pid) for all processes, from one snapshot.

    CreateToolhelp32Snapshot needs no admin rights and takes milliseconds,
    unlike opening every process (psutil.process_iter).
    """
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snapshot in (None, wintypes.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    table: ProcessTable = {}
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            table[entry.th32ProcessID] = (entry.szExeFile.lower(), entry.th32ParentProcessID)
            ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return table


def name_matches(name: str, patterns: Iterable[str]) -> bool:
    """Case-insensitive exe-name match; patterns may use * wildcards."""
    lowered = name.lower()
    return any(fnmatch.fnmatchcase(lowered, p.lower()) for p in patterns)


def ancestors(pid: int, table: ProcessTable, depth: int = 6) -> List[str]:
    """Exe names of pid and up to `depth` ancestors (cycle-safe)."""
    names: List[str] = []
    seen = set()
    while pid and pid in table and pid not in seen and len(names) <= depth:
        seen.add(pid)
        name, parent = table[pid]
        names.append(name)
        pid = parent
    return names


def owner_keys(pid: int, table: ProcessTable, profiles: Dict[str, List[str]]) -> List[str]:
    """Profile keys whose process list matches pid or one of its ancestors.

    Ancestors matter: new Teams plays audio from msedgewebview2.exe children of
    ms-teams.exe, and browsers from helper processes.
    """
    chain = ancestors(pid, table)
    return [key for key, patterns in profiles.items()
            if any(name_matches(name, patterns) for name in chain)]


if sys.platform == "win32":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD


def top_level_windows(
    want_title: Callable[[int], bool] = lambda pid: False,
) -> List[Tuple[int, str, Optional[str]]]:
    """(pid, class name, title) for every top-level window, hidden or minimised.

    The title is read only for PIDs where ``want_title(pid)`` is true, so that
    titles of unrelated apps are never even read.
    """
    results: List[Tuple[int, str, Optional[str]]] = []
    class_buf = ctypes.create_unicode_buffer(256)
    title_buf = ctypes.create_unicode_buffer(512)

    def callback(hwnd, _lparam):
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        _user32.GetClassNameW(hwnd, class_buf, 256)
        title = None
        if want_title(pid.value):
            _user32.GetWindowTextW(hwnd, title_buf, 512)
            title = title_buf.value
        results.append((pid.value, class_buf.value, title))
        return True

    _user32.EnumWindows(_WNDENUMPROC(callback), 0)
    return results
