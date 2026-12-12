"""QwenDesk engine control. No Qt dependency; subprocesses are scoped to this install."""
from __future__ import annotations

from i18n import tr
from opencode_desktop import OpenCodeV2, background_service, find_desktop

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import time
from typing import Callable

import psutil

from catalog import Family, catalog, context_name
from services import ControlError, strata_health
from services.opencode_config import sync_legacy
from services.opencode_process import matching_processes, request_close
from services.strata_cli import DUAL_GPU_ROLES, command_line, control_version, find_cli, run_command, strata_version

LEGACY_FAMILY = "qwen3.8-flash-next"
MODEL = "qwen3.8-flash-next-iq2_xs"
PRESET = "qwen-dual12g-256k"
CONTEXT = 262144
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
    return sync_legacy(path, profile, fallback_model=MODEL, apply=apply)


class Controller:
    def __init__(self, root: Path, emit: Callable[[str], None] = lambda _: None,
                 url: str = "http://127.0.0.1:8080", desktop_exe: Path | None = None,
                 dual: bool = True, cli: Path | None = None):
        self.root = Path(root)
        self.dual = dual
        self.cli_override = cli
        self.emit = emit
        self.url = url.rstrip("/")
        self.opener = strata_health.local_opener()
        self.desktop_exe = desktop_exe
        self.desktop = find_desktop(self.agent, desktop_exe)

    @property
    def agent(self) -> Path:
        return self.root / "agent"

    def health(self) -> dict | None:
        return strata_health.read_health(self.opener, self.url)

    def desktop_processes(self) -> list[psutil.Process]:
        if self.desktop_exe is not None and self.desktop is None:
            return []
        exe = self.desktop.exe if self.desktop else self.agent / "desktop" / "OpenCode.exe"
        return matching_processes(exe)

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
        run_command(self.root, self._cli_command(args), self.emit, timeout=timeout)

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
            request_close(targets, force=force, emit=self.emit)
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
