"""The Windows window to choose files, as a program of its own.

It prints the chosen paths as JSON. It uses only the standard library, because it runs
apart from the tool: the window loads extensions of other programs, and neither a slow
disk nor a crash of theirs can reach the queue.
"""

import ctypes
import json
import os
from ctypes import wintypes

_TITLE = "Escolha as gravações da sessão"
_KINDS = (
    *("mp4", "mkv", "mov", "avi", "webm", "m4v"),
    *("mp3", "m4a", "wav", "ogg", "opus", "flac", "aac", "wma"),
)
_FILTER = (
    f"Gravações\0{';'.join(f'*.{kind}' for kind in _KINDS)}\0Todos os arquivos\0*.*\0\0"
)
_BUFFER = 1 << 16  # characters, for all the paths together
_EXPLORER, _FILE_MUST_EXIST, _PATH_MUST_EXIST = 0x80000, 0x1000, 0x800
_MANY, _HIDE_READ_ONLY, _KEEP_FOLDER = 0x200, 0x4, 0x8
_TOPMOST, _POPUP = 0x8, 0x80000000
_PER_MONITOR_AWARE = -4


class _Request(ctypes.Structure):
    _fields_ = (
        ("lStructSize", wintypes.DWORD),
        ("hwndOwner", wintypes.HWND),
        ("hInstance", wintypes.HINSTANCE),
        ("lpstrFilter", ctypes.c_void_p),
        ("lpstrCustomFilter", wintypes.LPWSTR),
        ("nMaxCustFilter", wintypes.DWORD),
        ("nFilterIndex", wintypes.DWORD),
        ("lpstrFile", ctypes.c_void_p),
        ("nMaxFile", wintypes.DWORD),
        ("lpstrFileTitle", wintypes.LPWSTR),
        ("nMaxFileTitle", wintypes.DWORD),
        ("lpstrInitialDir", wintypes.LPCWSTR),
        ("lpstrTitle", wintypes.LPCWSTR),
        ("Flags", wintypes.DWORD),
        ("nFileOffset", wintypes.WORD),
        ("nFileExtension", wintypes.WORD),
        ("lpstrDefExt", wintypes.LPCWSTR),
        ("lCustData", wintypes.LPARAM),
        ("lpfnHook", ctypes.c_void_p),
        ("lpTemplateName", wintypes.LPCWSTR),
        ("pvReserved", ctypes.c_void_p),
        ("dwReserved", wintypes.DWORD),
        ("FlagsEx", wintypes.DWORD),
    )


def main() -> None:
    user32, comdlg32 = ctypes.WinDLL("user32"), ctypes.WinDLL("comdlg32")
    user32.SetProcessDpiAwarenessContext.argtypes = (ctypes.c_void_p,)
    user32.SetProcessDpiAwarenessContext(_PER_MONITOR_AWARE)  # or the text is blurred
    chosen = ctypes.create_unicode_buffer(_BUFFER)
    kinds = ctypes.create_unicode_buffer(_FILTER)
    request = _Request(
        lStructSize=ctypes.sizeof(_Request),
        hwndOwner=_owner(user32),
        lpstrFilter=ctypes.addressof(kinds),
        lpstrFile=ctypes.addressof(chosen),
        nMaxFile=_BUFFER,
        lpstrTitle=_TITLE,
        Flags=_EXPLORER
        | _FILE_MUST_EXIST
        | _PATH_MUST_EXIST
        | _MANY
        | _HIDE_READ_ONLY
        | _KEEP_FOLDER,
    )
    accepted = comdlg32.GetOpenFileNameW(ctypes.byref(request))
    error = comdlg32.CommDlgExtendedError()  # 0 when it was only closed
    paths = split_choice(chosen[:]) if accepted else []
    print(json.dumps({"paths": paths, "error": error}))


def split_choice(buffer: str) -> list[str]:
    """One whole path, or a folder followed by the names of the files in it."""
    first, *names = buffer.split("\0\0", 1)[0].split("\0")
    return [os.path.join(first, name) for name in names] or [first]


def _owner(user32: ctypes.WinDLL) -> int | None:
    """An invisible window above the others.

    Windows does not let a program in the background come forward, and without this the
    window to choose files would open behind the browser.
    """
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
    middle = [user32.GetSystemMetrics(side) // 4 for side in (0, 1)]
    owner = user32.CreateWindowExW(
        _TOPMOST, "STATIC", _TITLE, _POPUP, *middle, 0, 0, None, None, None, None
    )
    user32.SetForegroundWindow(owner)
    return owner


if __name__ == "__main__":
    main()
