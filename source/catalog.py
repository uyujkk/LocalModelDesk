"""Data-driven model catalog: which Strata families, builds and contexts this desk can launch.

The built-in catalog lives in assets/models.json. A user file (models.json in the state directory)
may add families or replace a built-in family by key, so a new Strata model needs no code change.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re

from i18n import current_language

ASSETS = Path(__file__).resolve().parent / "assets"
BUILTIN = ASSETS / "models.json"
SAFE = re.compile(r"[A-Za-z0-9._=-]+")
#: the Strata `launch --vision` words that turn pictures on; "none" means the family reads no images
VISION_MODES = ("cpu", "gpu", "on")


class CatalogError(ValueError):
    pass


def localized(value, fallback: str = "") -> str:
    """Pick the interface language from {"zh": ..., "en": ...}; plain strings pass through."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return str(value.get(current_language()) or value.get("en") or value.get("zh") or fallback)
    return fallback


def context_name(tokens: int) -> str:
    return f"{tokens // 1024}K" if tokens < 1048576 else f"{tokens // 1048576}M"


@dataclass(frozen=True)
class Build:
    name: str
    arg: str
    download_gb: float | None = None
    quality: str = ""
    recommended: bool = False
    default_context: int | None = None
    note: object = ""

    @property
    def note_text(self) -> str:
        return localized(self.note)


@dataclass(frozen=True)
class Warning:
    text: object
    build: str | None = None
    min_context: int = 0
    images: bool | None = None

    def applies(self, build: str, context: int, images: bool) -> bool:
        return ((self.build is None or self.build == build) and context >= self.min_context
                and (self.images is None or self.images == images))


@dataclass(frozen=True)
class Family:
    key: str
    title: str
    strata_family: str
    model_prefix: str
    preset_prefix: str
    builds: tuple[Build, ...]
    contexts: tuple[int, ...]
    default_context: int
    vision: str = "none"
    tag: object = ""
    description: object = ""
    vision_note: object = ""
    min_strata: str = ""
    launch_extra: tuple[str, ...] = ()
    legacy_presets: tuple[tuple[str, str], ...] = ()
    warnings: tuple[Warning, ...] = ()
    source: str = "builtin"

    @property
    def supports_images(self) -> bool:
        return self.vision in VISION_MODES

    def build(self, name: str) -> Build | None:
        return next((item for item in self.builds if item.name == name), None)

    def default_build(self) -> Build:
        return next((item for item in self.builds if item.recommended), self.builds[0])

    def context_for(self, build: str) -> int:
        item = self.build(build)
        value = item.default_context if item and item.default_context else self.default_context
        return value if value in self.contexts else self.contexts[-1]

    def model_id(self, build: str) -> str:
        item = self.build(build)
        return self.model_prefix + (item.arg if item else build.lower())

    def legacy_preset(self, build: str, context: int) -> str | None:
        return dict(self.legacy_presets).get(f"{build}@{context}")

    def warning_texts(self, build: str, context: int, images: bool) -> list[str]:
        return [localized(item.text) for item in self.warnings if item.applies(build, context, images)]


def _family(data: dict, source: str) -> Family:
    def need(key, kind):
        value = data.get(key)
        if not isinstance(value, kind) or (isinstance(value, (str, list)) and not value):
            raise CatalogError(f"{data.get('key', '?')}: '{key}' is missing or invalid")
        return value

    key = need("key", str)
    builds = []
    for raw in need("builds", list):
        if not isinstance(raw, dict) or not isinstance(raw.get("name"), str):
            raise CatalogError(f"{key}: every build needs a name")
        arg = str(raw.get("arg") or raw["name"].lower())
        default_context = raw.get("default_context")
        builds.append(Build(raw["name"], arg, raw.get("download_gb"), str(raw.get("quality", "")),
                            raw.get("recommended") is True,
                            default_context if type(default_context) is int else None, raw.get("note", "")))
    contexts = tuple(sorted({value for value in need("contexts", list) if type(value) is int and value >= 4096}))
    if not contexts:
        raise CatalogError(f"{key}: no usable contexts")
    extra = tuple(str(value) for value in data.get("launch_extra", []))
    names = [key, data.get("strata_family", ""), data.get("model_prefix", ""), data.get("preset_prefix", ""),
             *[item.arg for item in builds], *extra]
    for value in names:
        if value and not SAFE.fullmatch(value):
            raise CatalogError(f"{key}: unsafe value {value!r}")
    default_context = data.get("default_context")
    warnings = tuple(Warning(item.get("text", ""), item.get("build"), int(item.get("min_context", 0) or 0),
                             item.get("images") if isinstance(item.get("images"), bool) else None)
                     for item in data.get("warnings", []) if isinstance(item, dict))
    legacy = tuple((str(k), str(v)) for k, v in dict(data.get("legacy_presets", {})).items() if SAFE.fullmatch(str(v)))
    vision = data.get("vision", "none")
    return Family(
        key=key, title=str(data.get("title", key)), strata_family=need("strata_family", str),
        model_prefix=need("model_prefix", str), preset_prefix=str(data.get("preset_prefix") or key),
        builds=tuple(builds), contexts=contexts,
        default_context=default_context if default_context in contexts else contexts[-1],
        vision=vision if vision in VISION_MODES else "none",
        tag=data.get("tag", ""), description=data.get("description", ""), vision_note=data.get("vision_note", ""),
        min_strata=str(data.get("min_strata", "")), launch_extra=extra, legacy_presets=legacy,
        warnings=warnings, source=source)


def parse(text: str, source: str) -> list[Family]:
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("families"), list):
        raise CatalogError("models.json needs a 'families' list")
    return [_family(item, source) for item in data["families"] if isinstance(item, dict)]


class Catalog:
    def __init__(self, families: list[Family], problems: list[str] | None = None):
        self.families = families
        self.problems = problems or []

    @classmethod
    def load(cls, user_file: Path | None = None) -> "Catalog":
        families = parse(BUILTIN.read_text(encoding="utf-8"), "builtin")
        problems = []
        if user_file and user_file.is_file():
            try:
                for item in parse(user_file.read_text(encoding="utf-8-sig"), "user"):
                    index = next((i for i, f in enumerate(families) if f.key == item.key), None)
                    if index is None:
                        families.append(item)
                    else:
                        families[index] = item
            except (OSError, ValueError) as exc:
                problems.append(f"{user_file}: {exc}")
        return cls(families, problems)

    def get(self, key: str) -> Family | None:
        return next((item for item in self.families if item.key == key), None)

    def first(self) -> Family:
        return self.families[0]

    def find_model(self, model_id: str) -> tuple[Family, Build] | None:
        for family in self.families:
            for build in family.builds:
                if family.model_id(build.name) == model_id:
                    return family, build
        return None


_catalog: Catalog | None = None


def catalog() -> Catalog:
    global _catalog
    if _catalog is None:
        _catalog = Catalog.load()
    return _catalog


def use_catalog(user_file: Path | None) -> Catalog:
    global _catalog
    _catalog = Catalog.load(user_file)
    return _catalog
