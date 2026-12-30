<img align="right" src="tools/portable/icon.svg" width="88" height="88" alt="">

# Capacitor Hold-Up Calculator

[![Verify](https://github.com/franciscoiglesis/capacitor-hold-up/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/franciscoiglesis/capacitor-hold-up/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/franciscoiglesis/capacitor-hold-up)](https://github.com/franciscoiglesis/capacitor-hold-up/releases/latest)
[![Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-297b70)](LICENSE)

How long will a supply rail stay above its cutoff after power loss? How much capacitance will keep it alive for a given time?

Explore both questions in a terminal or automate the calculations with JSON. The calculator models steady and pulsed loads, capacitor equivalent series resistance (ESR) and an optional parallel bleeder. It runs offline on Linux, macOS and Windows.

## Download v1.1.0

**Choose one portable download.** Python is included. Keep the file wherever you like and delete it to remove the app. Use a Unicode terminal of at least 80 × 24 characters.

| System | Processor | Download | Start the calculator |
| --- | --- | --- | --- |
| Windows | Intel / AMD x64 | [EXE](https://github.com/franciscoiglesis/capacitor-hold-up/releases/download/v1.1.0/capacitor-hold-up-1.1.0-windows-x64.exe) | Double-click the executable |
| Linux | Intel / AMD x86-64 | [ELF](https://github.com/franciscoiglesis/capacitor-hold-up/releases/download/v1.1.0/capacitor-hold-up-1.1.0-linux-x86_64) | Grant execute permission and run in a terminal |
| Linux | ARM64 / aarch64 | [ELF](https://github.com/franciscoiglesis/capacitor-hold-up/releases/download/v1.1.0/capacitor-hold-up-1.1.0-linux-arm64) | Grant execute permission and run in a terminal |
| macOS 15+ | Apple silicon | [ZIP](https://github.com/franciscoiglesis/capacitor-hold-up/releases/download/v1.1.0/capacitor-hold-up-1.1.0-macos-arm64.zip) | Unzip and open the app in Finder |
| macOS 15+ | Intel | [ZIP](https://github.com/franciscoiglesis/capacitor-hold-up/releases/download/v1.1.0/capacitor-hold-up-1.1.0-macos-x86_64.zip) | Unzip and open the app in Finder |

Check the file against [SHA256SUMS](https://github.com/franciscoiglesis/capacitor-hold-up/releases/download/v1.1.0/SHA256SUMS) before opening it. Windows builds are unsigned. macOS builds use an ad hoc signature without Apple notarization. Both systems may warn or block launch. Linux requires glibc 2.28+, zlib and a temporary directory that permits execution.

On Linux, run the following from the download directory. Replace `x86_64` with `arm64` on ARM systems.

```sh
chmod +x capacitor-hold-up-1.1.0-linux-x86_64
./capacitor-hold-up-1.1.0-linux-x86_64
```

[Checksum commands, security prompts and troubleshooting](docs/downloads.md) · [Python packages](#python-packages) · [Release notes](https://github.com/franciscoiglesis/capacitor-hold-up/releases/tag/v1.1.0)

![Sizing a capacitor for 100 ms with a 30 mA base load and 180 mA pulses. The worst-case minimum is about 11.02 mF.](docs/terminal.png)

## Quick start

1. The calculator opens with **1,000 µF**, a **10 mA** load and zero ESR. Discharging from 3.3 V to 2.6 V takes **70 ms**.
2. Press **F3**, then **V**, type `3` and press **Enter**. The load first reaches 3 V at **30 ms**.
3. Press **T**, type `35` and press **Enter**. At 35 ms both voltages are **2.95 V**.
4. Press **Esc**, **F2**, then **F5**. Sustaining the same load for 100 ms requires about **1.429 mF** before adding design margin.

| Control | Action |
| --- | --- |
| Tab / Shift+Tab · Space | Move between fields and toggle options |
| Enter / F5 | Submit a field or calculate after editing |
| F2 | Switch between time estimation and capacitor sizing |
| F3 or click the plot | Open the discharge inspector |
| F1 · Esc | Show the guide or return to the previous view |
| Ctrl+R · Ctrl+Q | Restore the example or quit |

## Set up a pulsed load

**Base current** flows between pulses. **Pulse current (total)** replaces it during the pulse. If a radio draws an extra 120 mA while the rest of the board draws 10 mA, enter **130 mA** for the pulse total.

With a 10 mA base and **120 mA total** for 5 ms every 50 ms, the duty cycle is 10% and the mean external load is 21 mA. The displayed mean excludes the bleeder. The solver uses each current level to capture short voltage dips.

| Phase | When to use it |
| --- | --- |
| Configured | You know the time to the next pulse start. Set the offset from zero up to one period, excluding the endpoint. A previous pulse can still be active at power loss. |
| Worst case | Power can fail at any point in a cycle. The calculator considers every alignment and reports a limiting offset for a varying load. |

### Inspect a voltage dip

![At 46 ms the current rises to 180 mA and the load drops from 3.084 V to 2.912 V while the capacitor remains at 3.119 V.](docs/inspector.png)

The **gold** curve shows the internal capacitor voltage. The **green** curve shows the load voltage, which determines brownout. The traces overlap when ESR is zero. The dashed line marks the cutoff and **◆** marks the reported endpoint.

Click to position the cursor. Use **← / →** to move one column, hold **Shift** to move ten, or press **Home / End** for the endpoints. **T** evaluates a time in milliseconds or an explicit unit. **V** finds the first reading at or below a threshold on the load or capacitor. A sudden drop may skip the requested voltage. The inspector shows both sides of the step and keeps the same pulse alignment throughout.

## Command line

The examples use `capacitor-hold-up` as shorthand. For a portable download, substitute the [path to your executable](docs/downloads.md#run-from-a-terminal). Run `--self-test` to check a portable build offline or `--licenses` to read its dependency notices.

A plain number uses the unit in the flag name. Explicit units override it. For example, `--cap-uf "1 mF"` equals `--cap-uf 1000`. Use a decimal point. The interactive fields accept the same notation.

Estimate the time to cutoff, with a default search limit of 120 seconds.

```sh
capacitor-hold-up estimate --cap-uf 1000 --start-v 3.3 --cutoff-v 2.6 --base-ma 10
```

```text
Hold-up time: 70 ms
Status: Brownout
Capacitor voltage: 2.6 V
Load voltage: 2.6 V
```

Size a capacitor for an 11 ms target. A configured offset of 5 ms requires about **291.46 µF**. The worst alignment requires **400 µF**. See the [worked example](docs/electrical-model.md#worked-pulse-example) for the calculation.

```sh
capacitor-hold-up size --target-ms 11 --start-v 4 --cutoff-v 3 --base-ma 10 --pulse-ma 100 --width-ms 2 --period-ms 10 --esr-ohm 0.5 --phase configured --offset-ms 5
capacitor-hold-up size --target-ms 11 --start-v 4 --cutoff-v 3 --base-ma 10 --pulse-ma 100 --width-ms 2 --period-ms 10 --esr-ohm 0.5 --phase worst --json
```

`estimate` defaults to configured phase and `size` defaults to worst case. Use `--bleeder-ohm` for a parallel resistor and `--max-time-s` to change the estimation limit. Run either subcommand with `--help` for all options.

### Automation

Add `--json` for a single report on standard output. It contains `mode`, normalized `inputs`, `status`, `time_s`, `cap_f`, `capacitor_v`, `load_v` and `offset_s`. Values use SI units. Unavailable quantities are `null`. An infeasible result also includes `message`.

| Status | Meaning |
| --- | --- |
| `brownout` | First cutoff, including an instantaneous drop or a hit exactly at the limit |
| `horizon` | The load stayed above cutoff through the reported time |
| `no_discharge` | No charge drawn over the relevant interval |
| `sized` | The capacitance sustains the target interval |
| `infeasible` | Insufficient voltage headroom for a finite solution |

Exit codes are `0` for a valid calculation, `1` for an infeasible target or numerical failure, and `2` for invalid arguments. Check the exit code and standard error before parsing output. Input and numerical errors can produce diagnostics without a JSON report.

## Engineering limits

Use the result as a theoretical minimum. The [electrical model](docs/electrical-model.md) assumes fixed capacitance, fixed ESR and prescribed current. It excludes regulator behavior, constant-power loads, component variation, temperature, DC bias, aging and unmodeled leakage. Allow margin and verify the design on hardware.

## Python packages

To get a `capacitor-hold-up` command through [pipx](https://pipx.pypa.io/stable/how-to/install-pipx.html), use Python 3.11 or later and the [wheel](https://github.com/franciscoiglesis/capacitor-hold-up/releases/download/v1.1.0/capacitor_hold_up-1.1.0-py3-none-any.whl). A [source distribution](https://github.com/franciscoiglesis/capacitor-hold-up/releases/download/v1.1.0/capacitor_hold_up-1.1.0.tar.gz) is also available.

```sh
pipx install https://github.com/franciscoiglesis/capacitor-hold-up/releases/download/v1.1.0/capacitor_hold_up-1.1.0-py3-none-any.whl
capacitor-hold-up
```

Add `--force` after `install` to replace an earlier pipx installation. If the command is missing, run `pipx ensurepath` and reopen your terminal.

## Development

From a checkout with a fresh Python virtual environment activated, run the following checks.

```sh
python -m pip install -e ".[dev]"
python -m ruff check src tests tools/portable
python -m ruff format --check src tests tools/portable
python -m pytest -q
```

For a bug report, [open an issue](https://github.com/franciscoiglesis/capacitor-hold-up/issues) with the command or input values, expected and actual results, operating system and `capacitor-hold-up --version`. For a fix, include a focused regression test and update the relevant documentation.

[Architecture](docs/architecture.md) · [Release guide](docs/releasing.md) · [Changelog](CHANGELOG.md)

Copyright 2026 Francisco Iglesis.

## License

Unless otherwise stated, this project is licensed under
Apache-2.0 for software and firmware, and CERN-OHL-P-2.0
for hardware designs and associated manufacturing files,
where applicable.

Third-party materials retain their respective licenses.

## Disclaimer

This project and its accompanying materials are provided “as is”, without warranties of any kind, express or implied, including warranties of accuracy, reliability, safety, or fitness for a particular purpose.

You are responsible for assessing whether the project is suitable for your intended use, testing it under the expected conditions, and putting appropriate safeguards in place. Consider the consequences of failure or misuse, especially where people, property, or data could be at risk.

To the fullest extent permitted by applicable law, the authors and contributors disclaim liability for any loss, injury, or damage arising from the use, misuse, modification, distribution, or inability to use this project or anything derived from it. This includes personal injury, property damage, data loss, and financial loss.

This notice does not modify the applicable license terms, override separate written agreements, or limit any rights or obligations that cannot be waived by law.
