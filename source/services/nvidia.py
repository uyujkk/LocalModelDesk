"""NVIDIA driver access on Windows. Policy and readback checks live in gpu_power."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import subprocess
import winreg

from i18n import tr


def nvidia_smi():
    system_path = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(system_path, len(system_path))
    paths = []
    if 0 < length < len(system_path):
        paths.append(Path(system_path.value) / "nvidia-smi.exe")
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion",
                            access=winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            program_files, _ = winreg.QueryValueEx(key, "ProgramFilesDir")
        paths.append(Path(program_files) / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe")
    except OSError:
        pass
    for path in paths:
        if path.is_file():
            return path
    raise RuntimeError(tr('在 NVIDIA 驱动的标准安装目录找不到 nvidia-smi.exe。'))


def query_csv() -> str:
    result = subprocess.run(
        [str(nvidia_smi()), "--query-gpu=index,name,uuid,power.draw,power.limit,"
         "power.default_limit,power.min_limit,power.max_limit", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, errors="replace", timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or tr('NVIDIA 查询失败。'))
    return result.stdout


class ShellExecuteInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


def _run_elevated(path, args):
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    shell.ShellExecuteExW.argtypes = [ctypes.POINTER(ShellExecuteInfo)]
    shell.ShellExecuteExW.restype = wintypes.BOOL
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetExitCodeProcess.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    info = ShellExecuteInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x40 | 0x100 | 0x400  # NOCLOSEPROCESS | NOASYNC | FLAG_NO_UI
    info.lpVerb = "runas"
    info.lpFile = str(path)
    info.lpDirectory = str(path.parent)
    info.lpParameters = subprocess.list2cmdline(args)
    info.nShow = 0  # SW_HIDE
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        error = ctypes.get_last_error()
        if error == 1223:
            raise RuntimeError(tr('已取消 Windows 管理员授权。'))
        raise ctypes.WinError(error)
    if not info.hProcess:
        raise RuntimeError(tr('无法取得 NVIDIA 命令的进程句柄，请刷新确认当前上限。'))
    try:
        wait = kernel.WaitForSingleObject(info.hProcess, 20000)
        if wait == 258:
            raise RuntimeError(tr('NVIDIA 命令尚未确认完成，请稍后刷新功耗上限。'))
        if wait != 0:
            raise ctypes.WinError(ctypes.get_last_error())
        code = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(info.hProcess, ctypes.byref(code)):
            raise ctypes.WinError(ctypes.get_last_error())
        if code.value:
            raise RuntimeError(tr('NVIDIA 驱动未接受功耗设置（退出码 {0}）。请检查设备是否支持修改。', code.value))
    finally:
        kernel.CloseHandle(info.hProcess)


def apply_limit(uuid, target):
    _run_elevated(nvidia_smi(), ["-i", uuid, "-pl", format(target, "f")])
