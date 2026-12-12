"""Compare two Windows builds with the isolated --benchmark entry point."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time


def run(exe):
    env = dict(os.environ, QT_QPA_PLATFORM="windows:dpiawareness=2")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "sample.json"
        start = time.perf_counter_ns()
        subprocess.run([str(exe), "--benchmark", str(out)], env=env, check=True, timeout=60)
        data = json.loads(out.read_text(encoding="utf-8"))
        data["startup_ms"] = (data.pop("shown_ns") - start) / 1e6
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--samples", type=int, default=5)
    args = parser.parse_args()
    if args.samples < 1 or args.output.exists():
        parser.error("Choose a positive sample count and a new output file")
    builds = {key: getattr(args, key).resolve(strict=True) for key in ("baseline", "candidate")}
    results = {key: [] for key in builds}
    for cycle in range(args.samples + 1):
        for key in (list(builds) if cycle % 2 == 0 else list(reversed(builds))):
            sample = run(builds[key])
            if cycle:
                results[key].append(sample)
                print(key, cycle, round(sample["startup_ms"]), "ms", flush=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(results, stream, indent=2)


if __name__ == "__main__":
    main()
