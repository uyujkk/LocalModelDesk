"""Package a fresh Build.ps1 output and matching notices from a Git checkout."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile, ZIP_DEFLATED

REPO = Path(__file__).resolve().parents[1]
ROOT = "LocalModelDesk"


def files(folder):
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            if path.is_symlink() or not path.resolve().is_relative_to(folder):
                raise ValueError(f"Unexpected linked file {path}")
            yield path


def package(build, licenses, output):
    manifest = ElementTree.parse(REPO / "source/app.manifest")
    version = manifest.find("{*}assemblyIdentity").get("version").rsplit(".", 1)[0]
    path = output / f"{ROOT}-v{version}-win-x64.zip"
    checksum = path.with_suffix(".zip.sha256")
    if path.exists() or checksum.exists():
        raise FileExistsError(path)
    build = build.resolve(strict=True)
    licenses = licenses.resolve(strict=True)
    # Only version-controlled source and manuals. Exclude unrelated experiments,
    # local configuration, measurements and the build workspace.
    tracked = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "source", "docs", "tools", "LICENSE", "README.md", "THIRD-PARTY.md"],
        cwd=REPO).decode("utf-8").split("\0")
    entries = {name: REPO / name for name in tracked if name}
    entries[ROOT + ".exe"] = build / (ROOT + ".exe")
    for folder, prefix in [(build / "_internal", "_internal"), (licenses, "third-party-licenses")]:
        for item in files(folder):
            entries[prefix + "/" + item.relative_to(folder).as_posix()] = item
    required = {"source/app.py", "source/strata_overview/LICENSE.txt", "LICENSE", "README.md",
                "THIRD-PARTY.md", "docs/README.zh-CN.md", "_internal/assets/models.json",
                "_internal/PySide6/plugins/platforms/qwindows.dll",
                "third-party-licenses/GPL-3.0-only.txt", "third-party-licenses/LGPL-3.0-only.txt"}
    if required - entries.keys():
        raise ValueError(f"Missing files: {required - entries.keys()}")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        archive = Path(tmp) / path.name
        with ZipFile(archive, "x", ZIP_DEFLATED, compresslevel=9) as z:
            for name, item in sorted(entries.items()):
                if (item.name in {"settings.json", ".env"} or "__pycache__" in item.parts or
                        item.suffix.lower() in {".log", ".pyc", ".gguf", ".safetensors"} or item.is_symlink()):
                    raise ValueError(f"Unexpected archive member {name}")
                z.write(item, ROOT + "/" + name)
        with archive.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        archive.rename(path)
        with checksum.open("x", encoding="ascii", newline="\n") as f:
            f.write(f"{digest}  {path.name}\n")
    print(path.name, path.stat().st_size, digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, help="clean folder containing LocalModelDesk.exe and _internal")
    parser.add_argument("licenses", type=Path, help="third-party-licenses folder matching THIRD-PARTY.md")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    package(args.build, args.licenses, args.output)
