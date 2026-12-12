"""Match only the selected OpenCode installation and request its shutdown."""
import ctypes
import os
from pathlib import Path

import psutil

from i18n import tr


def matching_processes(exe: Path) -> list[psutil.Process]:
    expected = os.path.normcase(os.path.abspath(exe))
    found = []
    for process in psutil.process_iter(["name", "exe"]):
        try:
            if (process.info["name"] or "").casefold() != exe.name.casefold():
                continue
            if os.path.normcase(os.path.abspath(process.info["exe"] or "")) == expected:
                found.append(process)
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
            continue
    return found


def request_close(targets: list[psutil.Process], *, force: bool, emit) -> None:
    if force:
        emit(tr('按确认结束此安装目录的 OpenCode 进程。'))
        for process in targets:
            try:
                process.kill()
            except psutil.NoSuchProcess:
                pass
    else:
        pids = {process.pid for process in targets}
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_ssize_t)
        user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]

        @callback_type
        def callback(hwnd, _):
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                user32.PostMessageW(hwnd, 0x0010, 0, 0)
            return True

        user32.EnumWindows(callback, 0)
        emit(tr('已请求正常关闭 OpenCode。'))
