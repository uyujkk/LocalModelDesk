"""Read-only scenarios for measuring front ends against the real launch rules."""
import argparse
import json
import sys

from catalog import catalog, context_name
from controller import DEFAULT_PROFILE, Profile
from launch import ServiceStatus


def scenarios(profile):
    health = dict(service="strata", model=profile.model, max_context=profile.context,
                  loaded=True, images=profile.images)
    responses = {
        "offline": {"health": None},
        "ready": {"health": health},
        "unloaded": {"health": dict(health, loaded=False)},
        "external": {"health": dict(health, model="outside-catalog")},
        "error": {"error": "timeout"},
        "pending": {"pending": True},
    }
    flags = {}
    for name, result in responses.items():
        status = ServiceStatus.from_result(result)
        state = status.for_selection(profile, linked=False, detecting=False)
        actions = state.actions(busy=False)
        linked = status.for_selection(profile, linked=True, detecting=False)
        flags[name] = dict(start=actions.start, linked=linked.actions(busy=False).start,
                           unload=actions.unload, reuse=state.reuse, blocked=state.blocked)
    return flags


def snapshot():
    families = []
    for family in catalog().families:
        builds = []
        for build in family.builds:
            options = []
            for size in family.contexts:
                profile = Profile(build.name, size, False, family.key)
                options.append(dict(
                    tokens=size, label=context_name(size), usable=profile.input - profile.reserved,
                    reserved=profile.reserved, output=profile.output,
                    warnings=family.warning_texts(build.name, size, False),
                    states=scenarios(profile),
                ))
            builds.append(dict(name=build.name, model=family.model_id(build.name),
                               gb=build.download_gb, note=build.note_text,
                               default=family.context_for(build.name), contexts=options))
        families.append(dict(title=family.title, default=family.default_build().name, builds=builds))
    return {"schema": 1, "simulated": True, "families": families}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", action="store_true", help="emit the simulated catalog as JSON")
    args = parser.parse_args()
    state = scenarios(DEFAULT_PROFILE)
    if not state["offline"]["start"] or state["offline"]["unload"] or not state["ready"]["reuse"]:
        raise RuntimeError("Unexpected launch state")
    if any(name.startswith("PySide6") for name in sys.modules):
        raise RuntimeError("Qt loaded in the headless probe")
    if args.snapshot:
        print(json.dumps(snapshot(), separators=(",", ":"), allow_nan=False))
    else:
        print(f"model={DEFAULT_PROFILE.model} start=True unload=False Qt=False")


if __name__ == "__main__":
    main()
