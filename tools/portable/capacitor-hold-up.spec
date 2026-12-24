# The staging directory contains the license text and native icon resources.
from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

stage = Path(DISTPATH)
analysis = Analysis(
    [str(Path(SPECPATH) / "entry.py")],
    datas=[
        (str(stage / "LICENSES.txt"), "."),
        *collect_data_files("capacitor_hold_up"),
        *copy_metadata("capacitor-hold-up"),
        *copy_metadata("textual"),
    ],
    hiddenimports=collect_submodules("textual.widgets"),
    excludes=["PIL", "tkinter", "resvg_py"],
)
# Omit installer records, build caches and local project URLs. Licenses are bundled separately.
data = [
    item
    for item in analysis.datas
    if ".dist-info" not in item[0] or Path(item[0]).name == "METADATA"
]
resources = {}
if sys.platform == "win32":
    resources = dict(icon=str(stage / "capacitor-hold-up.ico"), version=str(stage / "version.txt"))

EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    analysis.binaries,
    data,
    [],
    name="capacitor-hold-up",
    console=True,
    upx=False,
    **resources,
)
