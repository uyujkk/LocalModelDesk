"""OpenCode 1.x and 2.x use different provider schemas and compaction keys."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path

from i18n import tr
from . import ControlError
from .json_store import atomic_write, read_object, write_json


def _save_config(path: Path, config: dict, original: bytes | None):
    # Reject an edit observed after reading the file, including a newly created config.
    try:
        current = path.read_bytes()
    except FileNotFoundError:
        current = None
    if current != original:
        raise ControlError(tr("OpenCode 配置已被其他程序更改，请检查配置后重试。"))
    if original is not None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        atomic_write(path.with_name(f"{path.name}.qwendesk-{stamp}.bak"), original)
    write_json(path, config)


def sync_legacy(path: Path, profile, *, fallback_model: str, apply=True) -> bool:
    """Update the selected model, limits, and image capability; preserve unrelated config and permissions."""
    original = path.read_bytes()
    config = json.loads(original.decode("utf-8-sig"))
    try:
        models = config["provider"]["strata"]["models"]
        template = models.get(profile.model) or models.get(fallback_model) or next(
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
    _save_config(path, config, original)
    return True


def sync_v2(profile, *, path: Path, agent: Path, plugin: Path, url: str,
            assets_dir: Path, files: tuple[str, ...], apply=True) -> bool:
    if path.exists():
        original = path.read_bytes()
        config = json.loads(original.decode("utf-8-sig"))
        if not isinstance(config, dict):
            raise ValueError(f"Expected a JSON object: {path}")
        before = deepcopy(config)
    else:
        original = before = None
        config = {"share": "disabled", "lsp": False, "formatter": False}
        legacy = agent / "config" / "opencode" / "opencode.json"
        try:
            previous = read_object(legacy)
        except (OSError, ValueError):
            previous = {}
        for key in ("permission", "permissions"):
            if key in previous:
                config[key] = previous[key]
        if "permission" not in config and "permissions" not in config:
            config["permission"] = {"*": "ask", "read": "allow", "glob": "allow",
                                    "grep": "allow", "list": "allow", "edit": "allow",
                                    "external_directory": "ask", "task": "deny",
                                    "webfetch": "deny", "websearch": "deny"}

    selected = f"strata/{profile.model}"
    strata = config.setdefault("providers", {}).setdefault("strata", {})
    strata.setdefault("name", "Strata (local)")
    strata["package"] = "@opencode/ai/providers/openai-compatible"
    settings = strata.setdefault("settings", {})
    settings["baseURL"] = url + "/v1"
    models = strata.setdefault("models", {})
    model = models.setdefault(profile.model, {})
    previous_limit = model.get("limit", {}).get("context")
    model.setdefault("name", f"{profile.title} via Strata")
    capabilities = model.setdefault("capabilities", {})
    capabilities.update(tools=True, input=["text", "image"] if profile.images else ["text"])
    capabilities.setdefault("output", ["text"])
    model.setdefault("limit", {}).update(context=profile.context, input=profile.input, output=profile.output)
    changed_profile = config.get("model") != selected or previous_limit != profile.context
    config.update(model=selected, small_model=selected)
    config.setdefault("enabled_providers", ["strata"])
    compaction = config.setdefault("compaction", {})
    compaction.setdefault("auto", True)
    if changed_profile or "buffer" not in compaction:
        compaction["buffer"] = profile.reserved
    # The V1 field has a different meaning. V2's supported setting is buffer.
    compaction.pop("reserved", None)
    plugin_path = str(plugin)
    plugins = config.setdefault("plugins", [])
    if not any((item.get("package") if isinstance(item, dict) else item) == plugin_path for item in plugins):
        plugins.append({"package": plugin_path})
    instructions = config.setdefault("instructions", [])
    instruction_path = str(plugin / "Chart-Instructions.md")
    if instruction_path not in instructions:
        instructions.append(instruction_path)

    assets = {file: (assets_dir / file).read_bytes() for file in files}
    changed_assets = {file: data for file, data in assets.items()
                      if not (plugin / file).is_file() or (plugin / file).read_bytes() != data}
    changed = before != config or bool(changed_assets)
    if apply:
        for file, data in changed_assets.items():
            atomic_write(plugin / file, data)
        if before != config:
            _save_config(path, config, original)
    return changed
