# Changelog

## 1.1.1 — Unreleased

Add licensing details and a disclaimer to the README.

## [1.1.0](https://github.com/franciscoiglesis/capacitor-hold-up/releases/tag/v1.1.0) — 2026-12-24

Download one portable app for your system. Python is included. The calculations, keyboard shortcuts, CLI commands and JSON reports are unchanged.

- **Windows x64** — Double-click the EXE or use PowerShell. The executable is unsigned.
- **Linux x86-64 and ARM64** — Run `chmod +x` on the ELF, then start it in a terminal. Requires glibc 2.28+, zlib and a temporary directory that permits execution.
- **macOS 15+ on Apple silicon and Intel** — Unzip and open the app in Finder to launch Terminal. The app is signed ad hoc without Apple notarization.

Check your download against `SHA256SUMS` before opening it. The portable builds include `--self-test` and `--licenses`. The wheel and source distribution remain available for Python 3.11+.

[Quick start](https://github.com/franciscoiglesis/capacitor-hold-up/blob/v1.1.0/README.md#quick-start) · [Commands, verification and security prompts](https://github.com/franciscoiglesis/capacitor-hold-up/blob/v1.1.0/docs/downloads.md)

## [1.0.0](https://github.com/franciscoiglesis/capacitor-hold-up/releases/tag/v1.0.0) — 2026-12-24

First public release of Capacitor Hold-Up Calculator.

- Estimate hold-up time or size a capacitor for a target duration.
- Model steady or pulsed loads, series resistance and a parallel bleeder.
- Specify a pulse offset or find the worst alignment across all phases.
- Inspect both voltages, current and switching steps at a selected time or threshold.
- Automate calculations using the command line and JSON reports in SI units.
- Install the Python wheel with pipx on Linux, macOS or Windows.
