# Release guide

Publish stable releases on [GitHub](https://github.com/franciscoiglesis/capacitor-hold-up/releases). The package version in `pyproject.toml` supplies the version shown in both interfaces. For version `1.0.0`, the annotated tag is `v1.0.0`.

## Verify the candidate

1. Update the version, changelog and installation URL. Refresh the terminal captures when the interface changes.
2. Run the [development checks](../README.md#development), review the diff and verify the numerical examples. Use a fresh checkout with a clean `dist` directory.
3. Build both distributions and validate the metadata.

```sh
python -m build
python -m twine check --strict dist/*
```

4. Inspect the wheel for the entry point, package modules, stylesheet and license. Inspect the source archive for documentation and tests. Exclude local settings, credentials, caches and unrelated files.
5. Install the wheel with pipx in an isolated environment. Check `--version`, the documented commands, both calculation modes, the pulse and bleeder settings and the [inspector](../README.md#inspect-a-voltage-dip).
6. Generate `SHA256SUMS` from the repository root. The file must contain only the wheel and source archive.

```python
from hashlib import sha256
from pathlib import Path

dist = Path("dist")
wheel, = dist.glob("*.whl")
source, = dist.glob("*.tar.gz")
lines = [f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in (wheel, source)]
(dist / "SHA256SUMS").write_bytes("".join(lines).encode("ascii"))
```

## Publish and check

Require a successful Verify run on the release commit for Python 3.11 and 3.14 on Linux, macOS and Windows. Check that the tag points to that commit. Create a stable GitHub release with the wheel, source archive, checksums, installation instructions and a link to the changelog.

Download all three assets without authentication. Verify their checksums and compare the downloads to the local artifacts. Install the public wheel using the README command in a fresh pipx environment. Confirm that the example returns 70 ms and the interactive calculator opens.
