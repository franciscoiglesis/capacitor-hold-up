# Release guide

The version in `pyproject.toml` drives the CLI, TUI, package metadata, portable filenames and release checks. The [Portable release workflow](https://github.com/franciscoiglesis/capacitor-hold-up/actions/workflows/release.yml) builds five native downloads. The reusable [Verify workflow](https://github.com/franciscoiglesis/capacitor-hold-up/actions/workflows/ci.yml) tests Python 3.11 and 3.14 on Linux, macOS and Windows and provides the verified Linux-built wheel and source archive.

## Prepare the candidate

1. Update the version, download links, examples and [changelog](../CHANGELOG.md). Use a heading such as `## [1.1.0](https://github.com/franciscoiglesis/capacitor-hold-up/releases/tag/v1.1.0) — 2026-12-24`. Its body becomes the release notes.
2. Run the [development checks](../README.md#development) from a clean checkout. Inspect the full diff and refresh the terminal captures if the interface changed.
3. Build and check the Python packages in an empty output directory.

```sh
python -m build --outdir dist/python
python -m twine check --strict dist/python/*
```

Inspect the wheel for the entry point, modules, stylesheet and Apache license. The source archive should also contain the documentation, tests and portable build sources. Exclude machine paths, credentials, private instructions and build caches. Test the wheel with pipx in an isolated environment.

## Build a native download locally

Use uv 0.14.0 with the pinned packaging dependencies. Run on the target system and architecture. macOS also needs the Xcode command-line tools.

```sh
uv run --no-project --isolated --managed-python --python 3.13.18 --with-requirements tools/portable/requirements.txt --with . python tools/portable/build.py
python tools/portable/verify.py dist/portable/capacitor-hold-up-1.1.0-linux-x86_64
```

Replace the example filename with the generated EXE, ELF or ZIP. The verifier uses a temporary directory with spaces and Unicode characters and removes Python from the executable's PATH. It checks diagnostics, the built-in example, pulse sizing, JSON and exit codes. The macOS test extracts and verifies the app signature. Release builds use native runners and a manylinux 2.28 container for each Linux architecture. The Linux job also runs the packaged self-test offline on AlmaLinux 8 minimal.

## Validate before tagging

Push the reviewed candidate to `main`. Run **Actions → Portable release → Run workflow** on that commit, or use `gh workflow run release.yml --ref main`. The manual run creates temporary Actions artifacts and checksums. It cannot publish. Require green results for all six Python combinations, all five native builds and assembly on the candidate commit.

Check desktop behavior where a graphical session is available. Record the OS, architecture and observed result. Identify any steps that require another machine.

| Check | Expected result |
| --- | --- |
| Open the Windows EXE in Explorer | A console opens with the calculator |
| Grant execute permission and open the ELF in a supporting Linux file manager | A compatible terminal opens once |
| Unzip and open the Mac app in Finder | Terminal opens the embedded calculator |
| Start the [example](../README.md#quick-start) and press F3, V, 3, Enter | The 70 ms example reaches 3 V at 30 ms |
| Resize and query 35 ms with T | The inspector displays 2.95 V |
| Press Esc, F2, F5, then Ctrl+Q | Sizing returns about 1.429 mF and the app exits |

Follow the [platform notes](downloads.md) when an operating system blocks a download. A headless self-test covers the interface and calculation only. It cannot verify desktop launch or approval prompts.

## Publish and verify

Tag the exact validated commit with an annotated stable tag. For example, after confirming the local HEAD matches the successful manual run, use the following commands.

```sh
git tag -a v1.1.0 -m "Release Capacitor Hold-Up Calculator 1.1.0"
git push origin refs/tags/v1.1.0
```

The tag workflow repeats validation and generates `SHA256SUMS` for the five portable downloads, one wheel and one source archive. Only the publication job has write access. It checks the tag, creates a draft, downloads all eight files and compares them before making the release public.

If a job fails, inspect its logs. Retry transient build failures on the same commit. An existing release or draft blocks replacement. If a draft remains, compare it with the successful build artifacts and resolve the failure before publishing. Never move a published tag.

Confirm the latest stable release, download all eight files without authentication, verify every checksum and try the README links. Run the downloaded native application on a compatible host and install the public wheel in a fresh pipx environment.
