"""Black-box interface checks."""

import asyncio
import json
import subprocess
import sys


def cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "capacitor_hold_up", *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


RAIL = ("--start-v", "3.3", "--cutoff-v", "2.6", "--base-ma", "10")


def test_console_output():
    assert cli("--version").returncode == 0
    result = cli("estimate", *RAIL, "--cap-uf", "1000")
    assert result.returncode == 0
    assert "70 ms" in result.stdout and "Brownout" in result.stdout
    sizing = cli(
        "size",
        *RAIL,
        "--target-ms",
        "100",
        "--pulse-ma",
        "120",
        "--width-ms",
        "5",
        "--period-ms",
        "50",
        "--esr-ohm",
        "0.15",
        "--json",
    )
    assert sizing.returncode == 0
    report = json.loads(sizing.stdout)
    assert report["mode"] == "size" and report["status"] == "sized"
    assert report["inputs"]["pulse"]["current_a"] == 0.12
    assert report["inputs"]["phase"] == "worst"
    assert report["time_s"] == 0.1 and report["cap_f"] > 0.001
    assert report["load_v"] >= 2.6 and report["capacitor_v"] > report["load_v"]


def test_cli_failures():
    for args in (
        (),
        ("estimate", *RAIL, "--cap-uf", "10", "--pulse-ma", "5"),
        ("estimate", *RAIL, "--cap-uf", "1000", "--base-ma", "1e-1000500"),
        ("size", *RAIL, "--target-ms", "nan"),
    ):
        invalid = cli(*args)
        assert invalid.returncode == 2
        assert "error" in invalid.stderr.lower() and "Traceback" not in invalid.stderr
    impossible = cli("size", *RAIL, "--target-ms", "50", "--esr-ohm", "100", "--json")
    assert impossible.returncode == 1
    assert json.loads(impossible.stdout)["status"] == "infeasible"
    overflow = cli(
        "estimate", *RAIL, "--base-ma", "1e308", "--esr-ohm", "1e308", "--cap-uf", "100", "--json"
    )
    assert overflow.returncode == 1
    assert "Calculation failed" in overflow.stderr and "Traceback" not in overflow.stderr


def test_chart_preserves_short_current_peaks():
    from capacitor_hold_up.model import Circuit, Pulse
    from capacitor_hold_up.sizing import size
    from capacitor_hold_up.solver import estimate
    from capacitor_hold_up.tui.chart import bands

    rail = Circuit(4, 3, 0, esr_ohm=0.5, pulse=Pulse(1, 1e-9, 1e-5, 3.5e-6))
    result = estimate(rail, 1, 1)
    columns = bands(rail, result, 10)
    assert len(columns) == 10
    for band in columns:
        assert band.load_min <= 3.5 and band.load_max > 3.99
        assert band.cap_min > 3.99
    assert columns[0].cap_min > columns[-1].cap_min
    rail = Circuit(3.3, 2.6, 0.01, 0.5, pulse=Pulse(0.12, 0.005, 0.05))
    # Two complete periods put the first high interval at 45 ms, not at power loss.
    assert bands(rail, size(rail, 0.1), 100)[0].load_min > 3.29

    # Switching exactly on a bin boundary still draws the entire ESR step.
    rail = Circuit(4, 2, 0, esr_ohm=0.5, pulse=Pulse(1, 0.05, 0.1))
    columns = bands(rail, estimate(rail, 1, 0.2), 4)
    assert columns[0].load_max == 3.5
    assert columns[1].load_min == 3.45 and columns[1].load_max == 3.95
    assert columns[2].load_max == 3.95


def test_chart_handles_extreme_scales():
    from capacitor_hold_up.model import Circuit, Pulse
    from capacitor_hold_up.solver import estimate
    from capacitor_hold_up.tui.chart import bands, plot_rows

    rail = Circuit(sys.float_info.max, 2.6, 0.01)
    result = estimate(rail, 0.001)
    rows = plot_rows(rail, result, bands(rail, result, 120), 10)
    assert "◆" in rows[0].text

    rail = Circuit(3.3, 2.6, 0.01, pulse=Pulse(0.12, 0.005, 0.05))
    columns = bands(rail, estimate(rail, 0.001, 1e-322), 120)
    assert len(columns) == 120 and all(c.load_min == 3.3 for c in columns)


async def wait_for_ui(pilot, ready):
    """A single idle tick can precede a widget's change event reaching the form."""
    async with asyncio.timeout(3):
        while not ready():
            await pilot.pause()


def test_tui_keyboard_flow():
    from textual.widgets import Checkbox, Input, Select, Static

    from capacitor_hold_up.model import Phase
    from capacitor_hold_up.tui.app import Calculator

    async def run():
        app = Calculator()
        async with app.run_test(size=(80, 24)) as pilot:
            assert "70 ms" in str(app.query_one("#value", Static).content)
            assert app.query_one("#bleed").region.bottom <= 23
            cap = app.query_one("#cap_uf", Input)
            cap.value = "0"
            await wait_for_ui(pilot, lambda: app.query_one("#calculate").disabled)
            assert app.query_one("#error-cap_uf").display
            assert "Outdated" in str(app.query_one("#status", Static).content)
            cap.value = "2 mF"
            await pilot.press("f5")
            assert "140 ms" in str(app.query_one("#value", Static).content)
            assert not app.query_one("#row-cap_uf .unit").display
            await pilot.press("f2")
            assert app.query_one("#target_ms").is_on_screen
            toggle = app.query_one("#pulsed", Checkbox)
            toggle.focus()
            await pilot.press("space", "f5")
            assert app.query_one("#phase", Select).value == Phase.WORST
            assert "Target sustained" in str(app.query_one("#status", Static).content)
            await pilot.resize_terminal(110, 36)
            app.query_one("#phase", Select).value = Phase.CONFIGURED
            offset = app.query_one("#offset_ms", Input)
            await wait_for_ui(pilot, lambda: offset.is_on_screen)
            assert offset.is_on_screen
            await pilot.press("f1", "escape", "ctrl+r")
            assert "70 ms" in str(app.query_one("#value", Static).content)

    asyncio.run(run())


def test_chart_inspection_is_interactive_and_read_only():
    from textual.widgets import Checkbox, Input, Static

    from capacitor_hold_up.tui.app import Calculator
    from capacitor_hold_up.tui.chart import Chart

    async def run():
        app = Calculator()
        async with app.run_test(size=(80, 24)) as pilot:
            form = app.screen
            await pilot.press("f3")
            assert app.screen is not form
            readings = app.screen.query_one("#cursor-values", Static)
            await pilot.press("t", "3", "5", "enter")
            assert "35 ms" in str(readings.content) and "2.95 V" in str(readings.content)
            await pilot.resize_terminal(145, 37)
            await pilot.pause(0.12)
            assert "35 ms" in str(readings.content)
            await pilot.press("home", "right")
            first = readings.content
            await pilot.press("shift+right")
            assert first != readings.content
            await pilot.press("end")
            assert "70 ms" in str(readings.content)
            await pilot.click(Chart, offset=(9, 2))
            assert "3.3 V" in str(readings.content)
            await pilot.press("v", "3", "enter")
            assert "30 ms" in str(readings.content)
            await pilot.press("v", "2", "enter")
            assert "not reached" in str(app.screen.query_one("#lookup-error", Static).content)
            await pilot.press("escape", "escape")
            assert app.screen is form
            assert "70 ms" in str(app.query_one("#value", Static).content)
            app.query_one("#cap_uf", Input).value = "4700"
            await pilot.press("f3")
            assert app.screen is form
            app.query_one("#pulsed", Checkbox).value = True
            app.query_one("#esr_ohm", Input).value = "1"
            await pilot.press("f5")
            await pilot.click(Chart, offset=(15, 2))
            assert app.screen is not form
            await pilot.press("v", "3", "enter")
            readings = app.screen.query_one("#cursor-values", Static)
            assert "50 ms" in str(readings.content) and "Pulse" in str(readings.content)
            assert "3.06659574 V → 2.95659574 V" in str(app.screen.query_one("#edge").content)
            await pilot.press("v", "3")
            await pilot.click("#use-cap")
            await pilot.click("#find")
            assert "53 ms" in str(readings.content) and "● Capacitor" in str(readings.content)
            await pilot.resize_terminal(61, 22)
            await pilot.press("ctrl+r", "escape")
            assert app.query_one("#results").region.y > app.query_one("#form").region.y
            assert app.query_one("#cap_uf", Input).value == "4700"

    asyncio.run(run())


def test_cached_plot_and_live_current(monkeypatch):
    from unittest.mock import Mock

    from textual.widgets import Checkbox, Input, Static

    from capacitor_hold_up.tui import chart
    from capacitor_hold_up.tui.app import Calculator

    sample = Mock(wraps=chart.bands)
    monkeypatch.setattr(chart, "bands", sample)

    async def run():
        app = Calculator()
        async with app.run_test(size=(110, 36)) as pilot:
            await pilot.pause()
            assert sample.call_count > 0
            graph = app.query_one(chart.Chart)
            drawing = "\n".join(graph.render_line(y).text for y in range(graph.size.height))
            for tick in ("2.95", "35", "70 ms", "◆"):
                assert tick in drawing
            sample.reset_mock()
            await pilot.press("f5")
            app.query_one("#cap_uf", Input).value = "2000"
            await wait_for_ui(
                pilot, lambda: "Outdated" in str(app.query_one("#status", Static).content)
            )
            assert sample.call_count == 0
            await pilot.press("f5")
            assert sample.call_count == 1
            await pilot.resize_terminal(110, 42)
            assert sample.call_count == 1
            app.query_one("#pulsed", Checkbox).value = True
            app.query_one("#bleed", Checkbox).value = True
            await wait_for_ui(pilot, lambda: app.query_one("#bleeder_ohm").is_on_screen)
            assert any("21 mA" in str(s.content) for s in app.query(Static))
            summary = app.query_one("#pulse-summary", Static)
            assert "10%" in str(summary.content) and "21 mA" in str(summary.content)
            previous = summary.content
            app.query_one("#width_ms", Input).value = "25"
            await wait_for_ui(pilot, lambda: summary.content != previous)
            assert "50%" in str(summary.content) and "65 mA" in str(summary.content)
            assert sample.call_count == 1

    asyncio.run(run())
