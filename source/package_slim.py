"""Make portable slim archives from a verified Local Model Desk release ZIP.

    python source/package_slim.py LocalModelDesk-v1.2.0-win-x64.zip --seven-zip

Place the original .zip.sha256 beside the input. By default this writes a
standard Deflate ZIP only. --seven-zip also builds a solid 7z with 7-Zip.
The input ZIP and its build directory are never modified.
"""

import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = "LocalModelDesk"
QT = "_internal/PySide6/"
# The launcher uses QWidget/Fusion, PNG and ICO, and its own translations.
# Keep unknown plugins, Windows and offscreen platforms, QtTest, and the
# network stack. Revisit these exclusions if the UI starts using Qt Quick.
OMIT = {
    "opengl32sw.dll", "Qt6Svg.dll",
    "plugins/iconengines/qsvgicon.dll", "plugins/generic/qtuiotouchplugin.dll",
    "plugins/platforms/qdirect2d.dll", "plugins/platforms/qminimal.dll",
    *(f"plugins/imageformats/q{fmt}.dll" for fmt in
      ("gif", "icns", "jpeg", "svg", "tga", "tiff", "wbmp", "webp")),
}


def omit(path: str) -> bool:
    if path.startswith(QT):
        name = path.removeprefix(QT)
        return name in OMIT or (name.startswith("translations/") and name.endswith(".qm"))
    return PurePosixPath(path).parent == PurePosixPath("docs") and path.endswith(".png")


def readme(data: bytes) -> bytes:
    # Keep captions usable offline, including for builds without a published tag.
    text = re.sub(
        r"!?\[([^\]]+)\]\((?:docs/)?([\w.-]+\.png)\)",
        r"*\1*", data.decode("utf-8"),
    )
    text = text.replace("View the 640-pixel", "Full ZIP screenshot of the 640-pixel").replace("查看 640", "完整版截图展示 640")
    text = text.replace("portable ZIP", "portable slim archive").replace("The ZIP", "The archive")
    text = text.replace("new ZIP", "new archive").replace("便携 ZIP", "精简便携包")
    text = text.replace("-win-x64.zip'", "-win-x64-slim.zip'")
    text = text.replace("将输出的哈希", "如下载了 7z 包，请把上面的 .zip 改为 .7z。将输出的哈希")
    return text.encode("utf-8")


def stage(archive: Path, version: str, folder: Path) -> None:
    with ZipFile(archive) as original:
        for item in original.infolist():
            if item.is_dir():
                continue
            name = item.filename
            if (not name.startswith(ROOT + "/") or "\\" in name or ":" in name or
                    any(p in {"", ".", ".."} or p.endswith((" ", ".")) for p in name.split("/"))):
                raise ValueError(f"Unexpected release path: {name}")
            path = name.removeprefix(ROOT + "/")
            if omit(path):
                continue
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with original.open(item) as src, dest.open("xb") as out:
                if path in {"README.md", "docs/README.zh-CN.md"}:
                    out.write(readme(src.read()))
                else:
                    shutil.copyfileobj(src, out)
    root = folder / ROOT
    for required in ("LocalModelDesk.exe", "LICENSE", "THIRD-PARTY.md", "third-party-licenses",
                     QT + "plugins/platforms/qwindows.dll", QT + "plugins/imageformats/qico.dll"):
        if not (root / required).exists():
            raise ValueError(f"Missing release component: {required}")
    with (root / "SLIM.md").open("x", encoding="utf-8") as note:
        note.write(f"""# Local Model Desk {version} Slim

完整解压到新文件夹后打开 LocalModelDesk.exe。ZIP 和 7z 包内容相同，任选一个即可。
精简包保留中英文界面。说明书的截图仅保留图注，省去了 Qt 翻译文件、部分插件和软件 OpenGL 备用库。
若出现显示问题，请改用同版本的完整 ZIP 包。

Extract either archive to a new folder and run LocalModelDesk.exe. Both formats have identical contents.
The Chinese and English interfaces are included. See the full ZIP for manual screenshots.
This edition omits Qt translations, optional plugins and the software OpenGL fallback.
If you encounter display issues, try the full ZIP for this version.
""")


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--seven-zip", action="store_true", help="also generate a solid 7z archive")
    args = parser.parse_args()
    archive = args.archive.resolve(strict=True)
    match = re.fullmatch(r"LocalModelDesk-(v\d+\.\d+\.\d+)-win-x64\.zip", archive.name)
    if not match:
        parser.error("Expected a full LocalModelDesk-vX.Y.Z-win-x64.zip release")
    expected = Path(str(archive) + ".sha256").read_text(encoding="utf-8-sig").split()[0]
    if digest(archive) != expected.lower():
        parser.error("Input SHA-256 mismatch")
    outputs = [archive.with_name(archive.stem + "-slim.zip")]
    if args.seven_zip:
        seven = shutil.which("7z") or r"C:\Program Files\7-Zip\7z.exe"
        if not Path(seven).is_file():
            parser.error("Install 7-Zip or omit --seven-zip")
        outputs.append(outputs[0].with_suffix(".7z"))
    for path in outputs:
        if path.exists() or Path(str(path) + ".sha256").exists():
            parser.error(f"Output already exists for {path.name}")
    with tempfile.TemporaryDirectory(dir=archive.parent) as tmp:
        folder = Path(tmp)
        stage(archive, match[1], folder)
        with ZipFile(folder / outputs[0].name, "x", ZIP_DEFLATED, compresslevel=9) as z:
            for path in sorted((folder / ROOT).rglob("*")):
                if path.is_file():
                    z.write(path, path.relative_to(folder))
        if args.seven_zip:
            subprocess.run([seven, "a", "-t7z", "-mx=9", "-ms=on", "-md=32m", "-mmt=2",
                            "-bsp0", outputs[1].name, ROOT], cwd=folder, check=True)
        for path in outputs:
            packaged = folder / path.name
            checksum = digest(packaged)
            packaged.rename(path)
            with Path(str(path) + ".sha256").open("x", encoding="ascii", newline="\n") as f:
                f.write(f"{checksum}  {path.name}\n")
            print(path.name, path.stat().st_size, checksum)


if __name__ == "__main__":
    main()
