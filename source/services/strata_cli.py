"""Discover the installed Strata CLI and stream its Windows command output."""
from __future__ import annotations

import json
import locale
import os
from pathlib import Path
import subprocess
import threading

from i18n import tr
from . import ControlError

DUAL_GPU_ROLES = "0=main,1=helper"


def strata_version(path: Path) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in path.name.split("."))
    except ValueError:
        return ()


def control_version(root: Path, cli: Path | None) -> str | None:
    """The Strata Control that actually runs: `strata update` installs it under components/control and the
    terminal's strata.py hands over to it, so its active.json wins over the terminal folder name."""
    try:
        active = json.loads((Path(root) / "components" / "control" / "active.json").read_text(encoding="utf-8"))
        version = active.get("version") if isinstance(active, dict) else None
        if isinstance(version, str) and strata_version(Path(version)):
            return version
    except (OSError, ValueError):
        pass
    return cli.parent.parent.name if cli else None


def find_cli(root: Path, override: Path | None = None) -> Path | None:
    """The configured strata.cmd, else the newest terminal/<version>/bin/strata.cmd in the deployment."""
    try:
        if override is not None:
            return override if override.is_file() else None
        terminal = Path(root) / "terminal"
        versions = sorted((item for item in terminal.iterdir() if item.is_dir() and strata_version(item)),
                          key=strata_version, reverse=True)
        for folder in versions:
            cli = folder / "bin" / "strata.cmd"
            if cli.is_file():
                return cli
    except (OSError, ValueError):
        return None
    return None


def command_line(script: Path, args: list[str]) -> str:
    """Fixed CLI args only. No shell-generated code or user-provided command fragments."""
    path = str(script)
    if any(c in path for c in '"%\r\n'):
        raise ControlError(tr('安装路径不能包含双引号、百分号或换行。'))
    quoted = []
    for index, arg in enumerate(args):
        if index and args[index - 1] == "--data-dir":
            if not Path(arg).is_absolute() or any(c in arg for c in '"%\r\n'):
                raise ControlError(tr('无效的模型数据目录。'))
            quoted.append(f'"{arg}"')
        elif index and args[index - 1] == "--gpu-roles" and arg == DUAL_GPU_ROLES:
            quoted.append(f'"{arg}"')
        elif arg and all(c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.=" for c in arg):
            quoted.append(arg)
        else:
            raise ControlError(tr('无效的内部命令参数。'))
    comspec = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "cmd.exe")
    return f'"{comspec}" /d /v:off /s /c ""{path}" {" ".join(quoted)}"'


def run_command(root: Path, command: str, emit, *, timeout=900) -> None:
    env = os.environ.copy()
    env.update(STRATA_DATA_DIR=str(root),
               STRATA_COMPONENTS_DIR=str(root / "components"),
               STRATA_UPDATE_FEED=str(root / "offline-feed"),
               STRATA_SOURCE="modelscope", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    with subprocess.Popen(command, cwd=root, env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW) as process:
        def consume():
            assert process.stdout is not None
            for line in iter(process.stdout.readline, b""):
                try:
                    text = line.decode("utf-8")
                except UnicodeDecodeError:
                    # cmd.exe writes in the console code page even in Python UTF-8 mode.
                    text = line.decode("oem" if os.name == "nt" else locale.getencoding(), errors="replace")
                if text.strip():
                    emit(text.rstrip())
        reader = threading.Thread(target=consume, daemon=True)
        reader.start()
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            process.terminate()
            process.wait(timeout=10)
            raise ControlError(tr('Strata 命令超过 15 分钟仍未结束。服务可能仍在加载，请检查日志。')) from exc
        finally:
            reader.join(timeout=2)
        if code:
            raise ControlError(tr('Strata 命令退出码为 {0}，请查看运行日志。', code))
