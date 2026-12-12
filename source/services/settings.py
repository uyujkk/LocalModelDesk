"""Persist only committed settings and validate saved selections against the current catalog."""
import json
from pathlib import Path

from controller import DEFAULT_PROFILE, Profile
from services.json_store import write_json


def read_settings(state_dir: Path):
    try:
        data = json.loads((state_dir / "settings.json").read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {"root": r"E:\Strata-Qwen-Test", "theme": "system"}


def save_settings(state_dir: Path, current, profile: Profile, **changes):
    settings = dict(current, **changes)
    settings["profile"] = {"family": profile.family, "quant": profile.quant,
                           "context": profile.context, "images": profile.images}
    write_json(state_dir / "settings.json", settings)
    return settings


def saved_profile(settings, catalog, *, test=False) -> Profile:
    saved = settings.get("profile")
    saved = saved if isinstance(saved, dict) else {}
    family = catalog.get(saved.get("family") or "qwen3.8-flash-next") if saved else None
    if family and family.build(str(saved.get("quant"))) and saved.get("context") in family.contexts:
        images = saved.get("images") is True and family.supports_images
        return Profile(saved["quant"], saved["context"], images, family.key)
    if test:
        return DEFAULT_PROFILE
    first = catalog.first()
    build = first.default_build().name
    return Profile(build, first.context_for(build), False, first.key)
