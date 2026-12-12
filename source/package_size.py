"""Compare portable ZIPs by component without extracting or executing them."""
import argparse
from collections import Counter
from pathlib import Path
from zipfile import ZipFile


def component(name: str) -> str:
    if name == "LocalModelDesk.exe":
        return "Executable"
    if name == "_internal/PySide6/opengl32sw.dll":
        return "Software OpenGL"
    if name.startswith("_internal/PySide6/"):
        return "Qt and PySide"
    if name.startswith("_internal/"):
        return "Other runtime"
    if name.startswith("docs/") and name.endswith(".png"):
        return "Screenshots"
    if name.startswith("source/"):
        return "Source"
    return "Other files"


def measure(path: Path) -> Counter:
    sizes = Counter()
    extracted = 0
    with ZipFile(path) as archive:
        for item in archive.infolist():
            if not item.is_dir():
                sizes[component(item.filename.removeprefix("LocalModelDesk/"))] += item.compress_size
                extracted += item.file_size
    download = path.stat().st_size
    sizes["ZIP overhead"] = download - sum(sizes.values())
    sizes["Download"] = download
    sizes["Extracted"] = extracted
    return sizes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    before, after = measure(args.baseline), measure(args.candidate)
    print(f"{'MiB':20} {'Baseline':>10} {'Candidate':>10} {'Change':>10}")
    totals = ["Download", "Extracted"]
    for key in sorted((before.keys() | after.keys()) - set(totals)) + totals:
        a, b = before[key] / 2**20, after[key] / 2**20
        print(f"{key:20} {a:10.3f} {b:10.3f} {b-a:+10.3f}")


if __name__ == "__main__":
    main()
