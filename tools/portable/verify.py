"""Exercise the exact portable download outside the checkout, without Python on PATH."""

import json
import math
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path


def unpack(asset: Path, folder: Path, version: str) -> Path:
    if sys.platform == "darwin":
        subprocess.run(["ditto", "-x", "-k", asset, folder], check=True)
        app = folder / "Capacitor Hold-Up Calculator.app"
        subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
        contents = app / "Contents"
        info = plistlib.loads((contents / "Info.plist").read_bytes())
        assert info["CFBundleShortVersionString"] == version
        assert (contents / "Resources" / info["CFBundleIconFile"]).is_file()
        assert os.access(contents / "MacOS" / info["CFBundleExecutable"], os.X_OK)
        return contents / "MacOS/capacitor-hold-up"

    binary = folder / asset.name
    shutil.copyfile(asset, binary)
    binary.chmod(0o755)
    return binary


def verify(asset: Path, folder: Path) -> None:
    with Path("pyproject.toml").open("rb") as project:
        version = tomllib.load(project)["project"]["version"]
    binary = unpack(asset, folder, version)
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("PYTHON", "VIRTUAL_ENV", "CONDA"))
    }
    # Windows environment lookups are case insensitive until copied into a plain dict.
    env["PATH"] = str(Path(os.environ["SYSTEMROOT"]) / "System32" if os.name == "nt" else folder)

    def run(*args: str, status: int = 0) -> str:
        result = subprocess.run(
            [binary, *args],
            cwd=folder,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        if result.returncode != status or "Traceback" in result.stderr:
            raise RuntimeError(f"{args} exited {result.returncode}\n{result.stderr}")
        return result.stdout

    assert run("--version").strip() == f"capacitor-hold-up {version}"
    help_text = run("--help")
    assert all(flag in help_text for flag in ("estimate", "size", "--licenses", "--self-test"))
    run(status=2)  # Redirected input and output must never start a terminal.
    rail = ["--start-v", "3.3", "--cutoff-v", "2.6", "--base-ma", "10"]
    assert "70 ms" in run("estimate", *rail, "--cap-uf", "1000")
    run("estimate", *rail, "--cap-uf", "0", status=2)
    invalid = run("size", *rail, "--target-ms", "50", "--esr-ohm", "100", "--json", status=1)
    assert json.loads(invalid)["status"] == "infeasible"
    pulsed = (
        "size --target-ms 11 --start-v 4 --cutoff-v 3 --base-ma 10 --pulse-ma 100 "
        "--width-ms 2 --period-ms 10 --esr-ohm 0.5 --phase worst --json"
    )
    report = json.loads(run(*pulsed.split()))
    assert report["status"] == "sized" and math.isclose(report["cap_f"], 400e-6)
    notices = run("--licenses")
    assert all(name in notices for name in ("Apache License", "Python 3.13", "textual", "rich"))
    assert run("--self-test").strip() == "Calculator self-test passed."
    print(f"Portable checks passed for {asset.name}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Capacitor Ω ") as directory:
        verify(Path(sys.argv[1]).resolve(), Path(directory))
