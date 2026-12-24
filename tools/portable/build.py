"""Build one native portable artifact from an installed wheel and pinned dependencies."""

import platform
import plistlib
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import tomllib
from importlib.metadata import distribution, version
from io import BytesIO
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
VERSION = PROJECT["version"]
PRODUCT = "Capacitor Hold-Up Calculator"
AUTHOR = PROJECT["authors"][0]["name"]
OUTPUT = ROOT / "dist" / "portable"


def notices(destination: Path) -> None:
    python_license = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if not python_license.exists():
        python_license = Path(sys.base_prefix) / "LICENSE.txt"
    sections = [f"Python {platform.python_version()}", python_license.read_text(encoding="utf-8")]
    # Include the runtime and bootloader notices even when the metadata is stripped.
    names = [PROJECT["name"], "pyinstaller", "packaging", "setuptools"]
    runtime = (HERE / "requirements.txt").read_text().split("# Build tools")[0]
    names.extend(line.split("==")[0] for line in runtime.splitlines() if "==" in line)
    for name in names:
        package = distribution(name)
        files = [
            f
            for f in package.files
            if f.parts[0].endswith(".dist-info")
            and (
                f.parts[1] == "licenses"
                or f.name.lower().startswith(("license", "copying", "notice"))
            )
        ]
        if not files:
            raise RuntimeError(f"Missing license for {name}")
        sections.append(f"{package.name} {package.version}")
        for path in sorted(files):
            sections.extend(
                [str(path), path.locate().read_text(encoding="utf-8", errors="replace")]
            )
    destination.write_text("\n\n".join(sections) + "\n", encoding="utf-8")


def icon(destination: Path) -> None:
    from PIL import Image
    from resvg_py import svg_to_bytes

    image = Image.open(BytesIO(svg_to_bytes(svg_path=str(HERE / "icon.svg"))))
    image.save(destination)


def windows_resources(work: Path) -> None:
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    numbers = (*map(int, VERSION.split(".")), 0)
    fields = {
        "CompanyName": AUTHOR,
        "ProductName": PRODUCT,
        "FileDescription": PROJECT["description"],
        "FileVersion": VERSION,
        "ProductVersion": VERSION,
        "InternalName": "capacitor-hold-up",
        "OriginalFilename": "capacitor-hold-up.exe",
        "LegalCopyright": f"{AUTHOR} · Apache-2.0",
    }
    strings = [StringStruct(key, value) for key, value in fields.items()]
    resource = VSVersionInfo(
        FixedFileInfo(filevers=numbers, prodvers=numbers),
        [
            StringFileInfo([StringTable("040904B0", strings)]),
            VarFileInfo([VarStruct("Translation", [1033, 1200])]),
        ],
    )
    info = work / "version.txt"
    info.write_text(str(resource), encoding="utf-8")
    artwork = work / "capacitor-hold-up.ico"
    icon(artwork)


def mac_app(binary: Path, archive: Path) -> None:
    app = binary.parent / f"{PRODUCT}.app"
    contents = app / "Contents"
    programs = contents / "MacOS"
    programs.mkdir(parents=True)
    (contents / "Resources").mkdir()
    icon(contents / "Resources" / "capacitor-hold-up.icns")
    info = {
        "CFBundleIdentifier": "com.github.franciscoiglesis.capacitor-hold-up",
        "CFBundleVersion": VERSION,
        "CFBundleShortVersionString": VERSION,
        "CFBundleExecutable": "Launcher",
        "CFBundleIconFile": "capacitor-hold-up.icns",
        "LSMinimumSystemVersion": "15.0",
        "CFBundleName": PRODUCT,
        "CFBundlePackageType": "APPL",
        "NSHumanReadableCopyright": f"{AUTHOR} · Apache-2.0",
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    cli = binary.rename(programs / "capacitor-hold-up")
    # Keep the launcher deployment target independent of the hosted runner's OS.
    target = f"{platform.machine()}-apple-macosx15.0"
    subprocess.run(
        [
            "xcrun",
            "swiftc",
            "-target",
            target,
            HERE / "launcher.swift",
            "-o",
            programs / "Launcher",
        ],
        check=True,
    )
    for item in (cli, app):
        subprocess.run(["codesign", "--force", "--sign", "-", item], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    subprocess.run(["ditto", "-c", "-k", "--keepParent", app, archive], check=True)


def build(work: Path) -> None:
    if version(PROJECT["name"]) != VERSION:
        raise RuntimeError("Reinstall the project before packaging this version.")
    system = {"win32": "windows", "linux": "linux", "darwin": "macos"}[sys.platform]
    arch = {"amd64": "x64", "x86_64": "x86_64", "aarch64": "arm64", "arm64": "arm64"}[
        platform.machine().lower()
    ]
    filename = f"capacitor-hold-up-{VERSION}-{system}-{arch}"
    licenses = work / "LICENSES.txt"
    notices(licenses)
    if system == "windows":
        windows_resources(work)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--workpath",
            work / "build",
            "--distpath",
            work,
            HERE / "capacitor-hold-up.spec",
        ],
        check=True,
    )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if system == "macos":
        mac_app(work / "capacitor-hold-up", OUTPUT / f"{filename}.zip")
    else:
        suffix = ".exe" if system == "windows" else ""
        shutil.copy2(work / f"capacitor-hold-up{suffix}", OUTPUT / f"{filename}{suffix}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        build(Path(directory))
