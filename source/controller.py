"""QwenDesk engine control. No Qt dependency; subprocesses are scoped to this install."""
from __future__ import annotations

from i18n import tr
from opencode_desktop import OpenCodeV2, background_service, find_desktop

import ctypes
from copy import deepcopy
from dataclasses import dataclass
import json
import locale
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from typing import Callable

import psutil

from catalog import Family, catalog, context_name

LEGACY_FAMILY = "qwen3.8-flash-next"
MODEL = "qwen3.8-flash-next-iq2_xs"
PRESET = "qwen-dual12g-256k"
CONTEXT = 262144
DUAL_GPU_ROLES = "0=main,1=helper"
DUAL_TAG = "dual12g"
SINGLE_TAG = "single"


@dataclass(frozen=True)
class Profile:
    """One launchable configuration: model family, build (quant/pack), context and image input."""
    quant: str
    context: int
    images: bool = False
    family: str = LEGACY_FAMILY

    @property
    def spec(self) -> Family:
        found = catalog().get(self.family)
        if found is None:
            raise ControlError(tr('模型目录中没有 {0}，请检查 models.json。', self.family))
        return found

    @property
    def model(self):
        return self.spec.model_id(self.quant)

    @property
    def title(self):
        return f"{self.spec.title} {self.quant}"

    @property
    def context_name(self):
        return context_name(self.context)

    def preset_for(self, dual: bool = True) -> str:
        spec = self.spec
        if dual and (legacy := spec.legacy_preset(self.quant, self.context)):
            return legacy
        build = spec.build(self.quant)
        slug = (build.arg if build else self.quant.lower()).replace("_", "")
        return f"{spec.preset_prefix}-{slug}-{DUAL_TAG if dual else SINGLE_TAG}-{self.context_name.lower()}"

    @property
    def preset(self):
        return self.preset_for(True)

    @property
    def output(self):
        return self.context // 8

    @property
    def input(self):
        return self.context - self.output

    @property
    def reserved(self):
        return self.context // 16

    def launch_args(self, data_dir: Path, dual: bool = True):
        spec = self.spec
        if dual and not self.images and spec.legacy_preset(self.quant, self.context):
            return ["launch", "--preset", self.preset_for(dual), "--vision", "off"]
        build = spec.build(self.quant)
        args = ["launch", "--family", spec.strata_family, "--model", build.arg if build else self.quant.lower(),
                "--context", self.context_name.lower()]
        if dual:
            args += ["--gpu-roles", DUAL_GPU_ROLES]
        args += list(spec.launch_extra)
        args += ["--vision", spec.vision if self.images and spec.supports_images else "off",
                 "--access", "local", "--port", "8080", "--data-dir", str(data_dir),
                 "--save-preset", self.preset_for(dual)]
        return args


def _legacy():
    spec = catalog().get(LEGACY_FAMILY)
    return spec


QUANTS = tuple(build.name for build in _legacy().builds) if _legacy() else ("IQ2_XS", "IQ3_XXS")
CONTEXTS = _legacy().contexts if _legacy() else (32768, 65536, 131072, 262144)
DEFAULT_PROFILE = Profile("IQ2_XS", CONTEXT)
# A missing expectation allows a fresh lookup. Explicit None requires an offline port.
_UNSPECIFIED = object()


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


class ControlError(RuntimeError):
    pass


def active_model_context(health: dict | None, profile: Profile) -> bool:
    return bool(health and health.get("service") == "strata"
                and health.get("model") == profile.model
                and type(health.get("max_context")) is int
                and health["max_context"] == profile.context)


def matches(health: dict | None, profile=DEFAULT_PROFILE) -> bool:
    return active_model_context(health, profile) and health.get("images", False) is profile.images


def running_profile(health):
    """The catalog profile the service runs, or None (offline, or a model this catalog does not know)."""
    if not health or health.get("service") != "strata":
        return None
    found = catalog().find_model(health.get("model", ""))
    context = health.get("max_context")
    images = health.get("images", False)
    if not found or type(context) is not int or type(images) is not bool or type(health.get("loaded")) is not bool:
        return None
    family, build = found
    if context not in family.contexts or (images and not family.supports_images):
        return None
    return Profile(build.name, context, images, family.key)


def external_model(health) -> dict | None:
    """Explain why a responding endpoint must be treated as read-only."""
    if health is None or running_profile(health) is not None:
        return None
    context = health.get("max_context")
    model = health.get("model")
    if health.get("service") != "strata":
        kind = "service"
    elif isinstance(model, str) and model and not catalog().find_model(model):
        kind = "model"
    else:
        kind = "config"
    return {"kind": kind, "model": str(model or "?")[:80],
            "context": context if type(context) is int else None,
            "loaded": loaded(health), "images": health.get("images") is True}


def loaded(health: dict | None) -> bool:
    return bool(health and health.get("loaded") is True)


def _checked_profile(health, expected, *, starting=False):
    active = running_profile(health)
    if health is not None and active is None:
        if starting:
            raise ControlError(tr('8080 端口已有其他模型或上下文配置，请先自行停止。'))
        raise ControlError(tr('8080 端口是其他模型或上下文配置，未停止该服务。'))
    if expected is not _UNSPECIFIED and active != expected:
        raise ControlError(tr('当前运行的预设已改变，请刷新状态后再切换。'))
    return active


def sync_config(path: Path, profile=DEFAULT_PROFILE, *, apply=True) -> bool:
    """Update the selected model, limits, and image capability; preserve unrelated config and permissions."""
    original = path.read_text(encoding="utf-8-sig")
    config = json.loads(original)
    try:
        models = config["provider"]["strata"]["models"]
        template = models.get(profile.model) or models.get(MODEL) or next(
            (value for value in models.values() if isinstance(value, dict)), None)
        if not isinstance(template, dict):
            raise KeyError(profile.model)
    except (KeyError, TypeError) as exc:
        raise ControlError(tr('OpenCode 没有配置任何 Strata 模型，请检查安装位置。')) from exc
    before = json.dumps(config, sort_keys=True, ensure_ascii=False)
    selected = f"strata/{profile.model}"
    previous_id = str(config.get("model", "")).removeprefix("strata/")
    previous_context = models.get(previous_id, {}).get("limit", {}).get("context")
    profile_changed = config.get("model") != selected or previous_context != profile.context
    if profile.model not in models:
        models[profile.model] = deepcopy(template)
        models[profile.model]["name"] = f"{profile.title} via Strata"
    model = models[profile.model]
    model.setdefault("limit", {}).update(context=profile.context, input=profile.input, output=profile.output)
    modalities = model.get("modalities", {})
    inputs = modalities.get("input", ["text"])
    if profile.images:
        model.setdefault("modalities", {}).update(input=list(dict.fromkeys([*inputs, "text", "image"])))
        model["modalities"].setdefault("output", ["text"])
        model["attachment"] = True
    elif "image" in inputs:
        remaining = [value for value in inputs if value != "image"]
        modalities["input"] = list(dict.fromkeys([*remaining, "text"]))
        if not any(value != "text" for value in remaining):
            model["attachment"] = False
    config.update(model=selected, small_model=selected)
    compaction = config.setdefault("compaction", {})
    compaction.pop("buffer", None)
    compaction.setdefault("auto", True)
    reserved = compaction.get("reserved")
    if profile_changed or type(reserved) is not int or not 0 <= reserved < profile.input:
        compaction["reserved"] = profile.reserved
    if json.dumps(config, sort_keys=True, ensure_ascii=False) == before:
        return False
    if not apply:
        return True
    backup = path.with_name(path.name + ".qwendesk-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".bak")
    backup.write_text(original, encoding="utf-8")
    try:
        path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        path.write_text(original, encoding="utf-8")
        raise
    return True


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


class Controller:
    def __init__(self, root: Path, emit: Callable[[str], None] = lambda _: None,
                 url: str = "http://127.0.0.1:8080", desktop_exe: Path | None = None,
                 dual: bool = True, cli: Path | None = None):
        self.root = Path(root)
        self.dual = dual
        self.cli_override = cli
        self.emit = emit
        self.url = url.rstrip("/")
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.desktop_exe = desktop_exe
        self.desktop = find_desktop(self.agent, desktop_exe)

    @property
    def agent(self) -> Path:
        return self.root / "agent"

    def health(self) -> dict | None:
        try:
            with self.opener.open(self.url + "/health", timeout=4) as response:
                result = json.load(response)
            if not isinstance(result, dict):
                raise ControlError(tr('8080 接口返回的不是预期的服务状态。'))
            return result
        except urllib.error.HTTPError as exc:
            raise ControlError(tr('8080 状态接口返回 HTTP {0}，未按离线服务处理。', exc.code)) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, ConnectionRefusedError):
                return None
            raise ControlError(tr('Strata 状态暂时不可读：{0}', exc.reason)) from exc
        except ConnectionRefusedError:
            return None
        except (TimeoutError, ConnectionError) as exc:
            raise ControlError(tr('Strata 状态暂时不可读：{0}', exc)) from exc
        except (ValueError, UnicodeError) as exc:
            raise ControlError(tr('8080 接口返回了无法解析的状态，未操作该服务。')) from exc

    def desktop_processes(self) -> list[psutil.Process]:
        if self.desktop_exe is not None and self.desktop is None:
            return []
        exe = self.desktop.exe if self.desktop else self.agent / "desktop" / "OpenCode.exe"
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

    @property
    def cli(self) -> Path | None:
        return find_cli(self.root, self.cli_override)

    def status(self) -> dict:
        try:
            free = shutil.disk_usage(self.root).free if self.root.is_dir() else None
        except (OSError, ValueError):
            free = None
        cli = self.cli
        result = {"desktop_count": len(self.desktop_processes()), "free_bytes": free,
                  "strata_version": control_version(self.root, cli), "cli_available": cli is not None}
        try:
            result["health"] = self.health()
        except ControlError as exc:
            # A failed probe is distinct from an offline endpoint. Keep independent local readings.
            result["error"] = str(exc)
        return result

    def plan(self, profile):
        free = shutil.disk_usage(self.root).free / 1024 ** 3
        self.emit(tr('磁盘剩余空间 {0} GiB。', format(free, '.1f')))
        self.run_cli([*profile.launch_args(self.root / "models", self.dual), "--plan"])
        return {"message": tr('预检完成。请核对日志中的待下载容量和内存提示。')}

    def _cli_command(self, args: list[str]) -> str:
        cli = self.cli
        if cli is None:
            raise ControlError(tr('找不到 Strata：{0}', self.cli_override or self.root / "terminal" / "<版本>" / "bin" / "strata.cmd"))
        return command_line(cli, args)

    def run_cli(self, args: list[str], *, timeout=900) -> None:
        command = self._cli_command(args)
        env = os.environ.copy()
        env.update(STRATA_DATA_DIR=str(self.root),
                   STRATA_COMPONENTS_DIR=str(self.root / "components"),
                   STRATA_UPDATE_FEED=str(self.root / "offline-feed"),
                   STRATA_SOURCE="modelscope", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        with subprocess.Popen(command, cwd=self.root, env=env,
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
                        self.emit(text.rstrip())
            reader = threading.Thread(target=consume, daemon=True)
            reader.start()
            try:
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                process.terminate()
                process.wait(timeout=10)
                raise ControlError(tr('Strata 命令超过 15 分钟仍未结束。服务可能仍在加载，请检查日志。')) from exc
            reader.join(timeout=2)
            if code:
                raise ControlError(tr('Strata 命令退出码为 {0}，请查看运行日志。', code))

    def _stop_args(self, active: Profile) -> list[str]:
        return ["launch", "--stop", "--preset", active.preset_for(self.dual)]

    def stop(self, expected=_UNSPECIFIED) -> dict:
        active = _checked_profile(self.health(), expected)
        if active is None:
            return {"message": tr('Strata 当前未连接。')}
        self.emit(tr('正在停止 {0} 服务；模型文件会保留。', active.title))
        self.run_cli(self._stop_args(active))
        for _ in range(30):
            if self.health() is None:
                return {"message": tr('模型服务已停止，模型文件保留。')}
            time.sleep(1)
        raise ControlError(tr('停止命令结束，但服务仍在响应。请检查引擎日志。'))

    def _recheck_start(self, expected, previous):
        """Long-running steps can invalidate both the selected profile and the reuse decision."""
        if expected is not _UNSPECIFIED:
            current = self.health()
            _checked_profile(current, expected, starting=True)
            if loaded(current) != loaded(previous):
                raise ControlError(tr('当前运行的预设已改变，请刷新状态后再切换。'))

    def _validate_desktop(self, launcher: Path, config: Path) -> OpenCodeV2 | None:
        if self.desktop_exe is not None and self.desktop is None:
            raise ControlError(tr("所选 OpenCode Desktop 程序不可用，请在设置中检查路径。"))
        v2 = OpenCodeV2(self.desktop, self.agent, self.url) if self.desktop and self.desktop.v2 else None
        if v2:
            v2.validate()
        elif not launcher.is_file() or not config.is_file():
            raise ControlError(tr('找不到现有 OpenCode 启动器或配置，请在设置中检查安装位置。'))
        elif self.desktop_exe is not None and self.desktop.exe != (self.agent / "desktop" / "OpenCode.exe").resolve():
            raise ControlError(tr("OpenCode 1.x 仍需通过 Strata 安装目录中的旧启动器运行。"))
        return v2

    def _launch_model(self, profile, active, launch_args):
        if active is not None:
            self.stop(expected=active)
        self.emit(tr('正在启动{0} {1} / {2}。首次启动可能需要下载模型。', tr('双卡') if self.dual else tr('单卡'),
                     profile.title, profile.context_name))
        self.run_cli(launch_args, timeout=None)
        deadline = time.monotonic() + 600
        while True:
            health = self.health()
            if loaded(health):
                if matches(health, profile):
                    return
                if active_model_context(health, profile):
                    raise ControlError(tr('模型已加载，但 Strata 报告的图片输入状态与所选配置不同。请检查启动日志。'))
                raise ControlError(tr('启动后检测到其他模型或上下文，未更改 OpenCode 配置。请刷新状态并检查 Strata 日志。'))
            if time.monotonic() > deadline:
                raise ControlError(tr('10 分钟内模型未报告就绪，请检查 Strata 引擎日志。'))
            time.sleep(3)

    def start(self, profile=DEFAULT_PROFILE, force=False, restart_service=False, *,
              expected=_UNSPECIFIED, open_desktop=True) -> dict:
        launcher = self.agent / "Start-Qwen-Desktop.cmd"
        config = self.agent / "config" / "opencode" / "opencode.json"
        v2 = self._validate_desktop(launcher, config) if open_desktop else None
        service = background_service() if v2 else None
        change_service = service is not None and not v2.owns(service)
        if change_service and not restart_service:
            return {"needs_service_restart": True}

        health = self.health()
        active = _checked_profile(health, expected, starting=True)
        ready = active == profile and loaded(health)
        needs_sync = open_desktop and (v2.sync(profile, apply=False) if v2 else sync_config(config, profile, apply=False))
        if not ready:
            launch_args = [*profile.launch_args(self.root / "models", self.dual), "--yes", "--no-tui"]
            # Even launches that skip the plan need a valid CLI before we close a working desktop.
            self._cli_command(launch_args)
            if active != profile and (health is not None or profile != DEFAULT_PROFILE):
                self.plan(profile)
                self._recheck_start(expected, health)
        if open_desktop and (not ready or needs_sync or change_service) and self.desktop_processes():
            result = self.close(force=force)
            if result.get("needs_force"):
                return result
            self._recheck_start(expected, health)
        if change_service:
            v2.stop_service(service)
            self._recheck_start(expected, health)
        if not ready:
            self._launch_model(profile, active, launch_args)
        if not open_desktop:
            return {"message": tr('模型已经就绪，复用当前服务。') if ready else tr('模型已就绪，可通过 {0} 访问。', self.url)}
        if ready:
            self.emit(tr('模型已经就绪，复用当前服务。'))
        changed = v2.sync(profile) if v2 else sync_config(config, profile)
        self.emit(tr('已同步 OpenCode {0} / {1} 并备份原配置。', profile.quant, profile.context_name) if changed else tr('OpenCode 已使用对应的模型与上下文。'))
        if self.desktop_processes():
            if v2:
                return self.wait_v2(v2, profile)
            return {"message": tr('OpenCode 已在运行。') + (tr('上下文配置已更新，请退出后重新打开。') if changed else "")}
        if v2:
            self.emit(tr("正在启动 OpenCode {0}：{1}", ".".join(map(str, v2.desktop.version)), v2.desktop.exe))
            v2.launch()
            return self.wait_v2(v2, profile)
        subprocess.Popen(command_line(launcher, []), cwd=self.agent, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(30):
            if self.desktop_processes():
                return {"message": tr('模型已就绪，OpenCode 已启动。')}
            time.sleep(0.5)
        raise ControlError(tr('模型已就绪，但 15 秒内未检测到 OpenCode 进程。请检查桌面启动器。'))

    def wait_v2(self, desktop: OpenCodeV2, profile: Profile) -> dict:
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            if self.desktop_processes() and (service := background_service()) and desktop.ready(service, profile):
                desktop.remember(service)
                self.emit(tr("OpenCode 已确认当前 Strata 模型和 strata-charts 图表插件。"))
                return {"message": tr("模型已就绪，OpenCode 与图表插件已加载。")}
            time.sleep(0.5)
        raise ControlError(tr("模型已就绪，但 OpenCode 未确认模型或图表插件。请检查桌面窗口和后台服务。"))

    def close(self, force: bool = False, stop_after: bool = False, *, expected=_UNSPECIFIED) -> dict:
        targets = self.desktop_processes()
        if stop_after and targets:
            # The desktop may take seconds to exit. Check again in stop() before unloading.
            expected = _checked_profile(self.health(), expected)
            if expected is not None:
                self._cli_command(self._stop_args(expected))
        if targets:
            if force:
                self.emit(tr('按确认结束此安装目录的 OpenCode 进程。'))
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
                self.emit(tr('已请求正常关闭 OpenCode。'))
            for _ in range(15):
                if not self.desktop_processes():
                    break
                time.sleep(0.2)
            if self.desktop_processes():
                if force:
                    raise ControlError(tr('OpenCode 仍有进程，请检查托盘或任务管理器。'))
                return {"needs_force": True, "stop_after": stop_after}
        if stop_after:
            return self.stop(expected=expected)
        return {"message": tr('OpenCode 已关闭。')}
