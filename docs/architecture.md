# Architecture

The calculator is a local Python application. The portable downloads and the installed command share one domain model, solver and terminal interface. There is no persistent application state, network service or telemetry.

```mermaid
flowchart TD
    Python[Python installation] --> Entry[Console entry point]
    Portable[Portable launcher] --> Entry
    Entry --> CLI[CLI command]
    Entry --> TUI[Textual app]
    CLI --> Units[Input conversion and presentation]
    TUI --> Units
    CLI --> Size[Capacitor sizing]
    TUI --> Size
    CLI --> Estimate[Analytical solver]
    TUI --> Estimate
    Size --> Estimate
    TUI --> Chart[Discharge chart]
    TUI --> Inspector[Discharge inspector]
    Inspector --> Chart
    Inspector --> Trace[Fixed-phase trace]
    Chart --> Trace
    Trace --> Estimate
    Units --> Model[Immutable circuit and result types]
    Estimate --> Model
    Size --> Model
```

## Boundaries

- `cli.py` owns argument parsing, terminal detection, exit codes and JSON serialization. It imports the Textual application only for interactive sessions. `__main__.py` exposes the same command through `python -m capacitor_hold_up`.
- `units.py` owns default field units, engineering suffixes and result formatting. The UI field names follow the CLI flags. Their parsed values are already in SI before constructing a circuit.
- `model.py` defines immutable `Pulse`, `Circuit` and `Result` values, physical constraints, statuses and phase selection. The circuit converts between internal and load voltages.
- `solver.py` implements constant intervals, periodic affine maps, switching events and the worst-phase envelope. `sizing.py` uses the same forward calculation for verification. Both are independent of Textual and I/O.
- `trace.py` fixes the capacitance and pulse offset of an existing result. It provides point readings, first threshold crossings and the extrema used by the chart. It has no dependency on terminal resolution.
- `tui/app.py` owns form state, focus, validation and actions. `styles.tcss` controls the responsive layout. `tui/chart.py` renders the voltage grid, curves, endpoint and optional crosshair. `tui/inspect.py` manages the read-only inspector and its time and voltage dialogs.

The installed command and its JSON report are the public interfaces. Python modules are internal implementation details.

## Portable distribution

The standalone build tools live in `tools/portable`. They adapt the [NTC LUT Generator packaging approach](https://github.com/franciscoiglesis/ntc-lut-generator/tree/v1.1.0/tools/portable) and build independently from this repository. PyInstaller collects the installed package, its distribution metadata, Textual widgets, the stylesheet and license notices. Build dependencies stay separate from the Python application's dependencies.

The portable entry point handles `--licenses`, `--self-test` and desktop launch. Windows uses the console subsystem. Linux tries a terminal emulator only for a graphical launch without arguments when both standard input and output refer to `/dev/null`. A guard prevents recursive relaunch. On macOS a Swift launcher opens the bundled command in Terminal. Scripts can invoke that command directly.

Ordinary calculations delegate to the same `cli.main` used by pipx. The self-test drives Textual in memory with the built-in circuit and checks both the inspector and sizing result. See the [download guide](downloads.md) for platform requirements.

## Runtime behavior

Each calculation starts from validated values. The solver returns a status and terminal readings for one instant. A sizing result returns the target duration and a verified capacitance. Numerical errors propagate separately from invalid inputs. The [README](../README.md) lists the public statuses and exit codes.

For $n$ periods the solver performs $O(\log(n+1))$ cycle checks and uses constant auxiliary space. A chart column needs only the boundary cycles and the first and last full cycles it covers. At the same phase, earlier cycles bound the maximum and later cycles bound the minimum. Sampling cost therefore scales with terminal width, independently of pulse frequency.

### Interactive rendering

Edits validate the active inputs and update the pulse summary. The previous result stays visible but unavailable for inspection until the inputs match it or the user calculates again. Submitting unchanged values reuses the last result. The bounded calculation runs synchronously.

Each chart caches the extrema for its circuit, result and horizontal resolution. A height change reuses those samples. A 60 ms timer coalesces consecutive size changes. The renderer batches cells with matching styles and keeps the completed rows. Cursor movements invalidate only the old and new guide rows and columns plus the numerical readout. The cursor stores time in seconds so the same reading survives resizing. There is no periodic calculation or plot refresh at idle.

Voltage queries reuse the solver's fixed-phase search with a temporary threshold. A query changes neither the original cutoff nor the result. The [electrical model](electrical-model.md#reading-a-discharge) explains how the inspector resolves switches.

## Development and verification

Run the [development checks](../README.md#development) from the repository root. Solver tests use closed forms and independent phase enumeration. Sizing tests check a feasible result and a slightly smaller capacitance. Interface tests exercise the installed command, chart extrema and a headless Textual session. See the [model](electrical-model.md) before changing the equations and the [release guide](releasing.md) before shipping changes.

For a manual rendering check, enable pulses, ESR and a bleeder. Move the cursor, resize the terminal and confirm that the selected time and numerical readings stay fixed. Treat wall-clock timings as local diagnostics, since the terminal and host affect latency.
