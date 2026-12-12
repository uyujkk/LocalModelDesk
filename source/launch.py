"""Launcher actions and availability rules shared by desktop front ends."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from controller import Controller, Profile, external_model, loaded, running_profile


@dataclass(frozen=True)
class Deployment:
    root: Path
    desktop: Path | None
    cli: Path | None
    dual: bool

    def controller(self, emit=lambda _: None):
        return Controller(self.root, emit, desktop_exe=self.desktop, dual=self.dual, cli=self.cli)


@dataclass(frozen=True)
class Operation:
    action: str
    deployment: Deployment
    profile: Profile
    expected: Profile | None
    open_desktop: bool

    def execute(self, emit, force=False, restart_service=False):
        controller = self.deployment.controller(emit)
        if self.action == "start":
            return controller.start(self.profile, force=force, restart_service=restart_service,
                                    expected=self.expected, open_desktop=self.open_desktop)
        if self.action == "plan":
            return controller.plan(self.profile)
        if self.action == "unload":
            return controller.stop(expected=self.expected)
        if self.action in ("close", "all"):
            return controller.close(force=force, stop_after=self.action == "all", expected=self.expected)
        raise ValueError(f"Unknown operation: {self.action}")


@dataclass(frozen=True)
class ServiceStatus:
    """One poll, independent of the selected profile, theme and GPU mode."""
    active: Profile | None = None
    external: dict | None = None
    ready: bool = False
    pending: bool = False
    error: str | None = None
    desktop_count: int | None = None
    has_cli: bool = True
    free_bytes: int | None = None
    version: str | None = None

    @classmethod
    def from_result(cls, result: dict) -> ServiceStatus:
        pending = bool(result.get("pending"))
        error = str(result["error"]) if "error" in result else None
        # A failed or unfinished probe cannot vouch for a cached profile.
        health = None if pending or error is not None else result.get("health")
        active = running_profile(health)
        return cls(active=active, external=None if active else external_model(health),
                   ready=active is not None and loaded(health), pending=pending, error=error,
                   desktop_count=result.get("desktop_count"), has_cli=result.get("cli_available", True),
                   free_bytes=result.get("free_bytes"), version=result.get("strata_version"))

    def for_selection(self, profile: Profile, *, linked: bool, detecting: bool) -> LaunchState:
        return LaunchState(profile, self.active, self.external, ready=self.ready, linked=linked,
                           desktop=bool(self.desktop_count), has_cli=self.has_cli, detecting=detecting,
                           pending=self.pending, failed=self.error is not None)


@dataclass(frozen=True)
class LaunchState:
    """One coherent snapshot for the action buttons and their explanations."""
    profile: Profile
    active: Profile | None
    external: dict | None
    ready: bool
    linked: bool
    desktop: bool
    has_cli: bool
    detecting: bool
    pending: bool
    failed: bool

    @property
    def reuse(self):
        return self.ready and self.active == self.profile

    @property
    def blocked(self):
        return self.external is not None or self.pending or self.failed

    def actions(self, *, busy: bool) -> ActionAvailability:
        idle = not busy
        manageable = idle and not self.blocked
        cli_ready = self.has_cli and not self.detecting
        setup = not self.has_cli and not self.reuse and not self.blocked
        # Reusing a loaded model and closing the desktop need no Strata CLI.
        return ActionAvailability(
            needs_setup=setup,
            match_visible=self.active is not None and self.active != self.profile,
            match=idle,
            plan=idle and cli_ready and not self.pending,
            close=idle and self.desktop,
            unload=manageable and cli_ready and self.active is not None,
            close_all=manageable and (self.desktop or self.active is not None)
                      and (self.active is None or cli_ready),
            start=manageable and (setup or cli_ready or self.reuse) and (self.linked or not self.reuse),
        )


@dataclass(frozen=True)
class ActionAvailability:
    """When needs_setup is set, start opens settings instead of launching."""
    needs_setup: bool
    match_visible: bool
    match: bool
    plan: bool
    close: bool
    unload: bool
    close_all: bool
    start: bool
