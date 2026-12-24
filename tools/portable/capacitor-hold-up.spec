# The staging directory contains the license text and native icon resources.
import sys
from importlib import import_module
from pathlib import Path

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

# uv embeds its absolute installation path in POSIX sysconfig. Resolve those
# paths against the bundled interpreter instead. A fresh module list makes
# PyInstaller compile the staged copy instead of reusing the analysis cache.
modules = []
for name, source, kind in analysis.pure:
    if name.startswith("_sysconfigdata_"):
        source = str(stage / f"{name}.py")
        with open(source, "w", encoding="utf-8") as output:
            print("import sys\nbuild_time_vars = {", file=output)
            for key, value in import_module(name).build_time_vars.items():
                parts = value.split(sys.base_prefix) if isinstance(value, str) else [value]
                expression = " + sys.base_prefix + ".join(map(repr, parts))
                print(f"    {key!r}: {expression},", file=output)
            print("}", file=output)
    modules.append((name, source, kind))

resources = {}
if sys.platform == "win32":
    resources = dict(icon=str(stage / "capacitor-hold-up.ico"), version=str(stage / "version.txt"))

EXE(
    PYZ(modules),
    analysis.scripts,
    analysis.binaries,
    data,
    [],
    name="capacitor-hold-up",
    console=True,
    upx=False,
    **resources,
)
