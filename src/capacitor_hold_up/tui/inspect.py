"""Keyboard and pointer interaction with a calculated discharge."""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Footer, Input, Static

from ..model import Phase
from ..trace import Reading, Trace
from ..units import STATUS_TEXT, Field, parse_field, quantity
from .chart import Chart


class Lookup(ModalScreen):
    BINDINGS = (("escape", "dismiss", "Cancel"),)

    def __init__(self, trace: Trace, voltage: bool):
        super().__init__()
        self.trace = trace
        self.voltage = voltage
        self.field = Field("Voltage", "V", "") if voltage else Field("Time", "ms", "", True)

    def compose(self) -> ComposeResult:
        with Vertical(id="lookup"):
            end = quantity(self.trace.result.time_s, "s")
            title = "First voltage at or below" if self.voltage else f"Go to time  ·  0 to {end}"
            yield Static(title, classes="section")
            yield Input(placeholder=f"{self.field.label} in {self.field.unit}", id="lookup-input")
            if self.voltage:
                yield Checkbox("Search capacitor instead of load", id="use-cap", compact=True)
            yield Static(id="lookup-error")
            with Horizontal():
                yield Button("Cancel  Esc", id="cancel")
                yield Button("Find  Enter", id="find")

    def on_mount(self) -> None:
        self.query_one(Input).focus()

    @on(Button.Pressed, "#cancel")
    def cancel(self) -> None:
        self.dismiss()

    @on(Input.Submitted)
    @on(Button.Pressed, "#find")
    def find(self) -> None:
        field = self.query_one(Input)
        try:
            value = parse_field(self.field, field.value)
            capacitor = self.voltage and self.query_one("#use-cap", Checkbox).value
            if self.voltage:
                point = self.trace.first_at_or_below(value, capacitor=capacitor)
                if point is None:
                    result = self.trace.result
                    final = result.capacitor_v if capacitor else result.load_v
                    if final > value and quantity(final, "V") == quantity(value, "V"):
                        raise ValueError(
                            "Final voltage rounds to the target but stays slightly above it."
                        )
                    raise ValueError("Voltage not reached within this interval.")
            else:
                point = self.trace.at(value)
        except (ValueError, ArithmeticError) as exc:
            self.query_one("#lookup-error", Static).update(str(exc))
            field.focus()
            return
        self.dismiss((point, capacitor))


class Inspector(ModalScreen):
    BINDINGS = (
        ("t", "lookup_time", "Time"),
        ("v", "lookup_voltage", "Voltage"),
        ("escape", "dismiss", "Back"),
        ("left", "move(-1)", "Left"),
        ("right", "move(1)", "Right"),
        Binding("shift+left", "move(-10)", show=False),
        Binding("shift+right", "move(10)", show=False),
        ("home", "jump(0)", "Start"),
        ("end", "jump(1)", "End"),
    )

    def __init__(self, trace: Trace, phase: Phase, time_s: float | None):
        super().__init__()
        self.trace = trace
        self.phase = phase
        self.duration = trace.result.time_s
        self.point = trace.at(self.duration / 2 if time_s is None else time_s)
        self.capacitor = False
        self.chart = Chart()
        self.chart.data = trace.rail, trace.result

    def compose(self) -> ComposeResult:
        result = self.trace.result
        event = STATUS_TEXT[result.status]
        with Horizontal(id="inspect-heading"):
            yield Static("Discharge inspector  /  V", id="inspect-title")
            yield Static(f"◆ {event}  ·  {quantity(self.duration, 's')}", id="event")
        with Vertical(id="plot"):
            yield self.chart
            legend = "[#ffc875]─ Capacitor[/]   [#51e5ce]─ Load[/]   [#ff8591]┄ Cutoff[/]"
            legend += f" {quantity(self.trace.rail.cutoff_v, 'V')}"
            if result.offset_s is not None:
                phase = "Worst case" if self.phase == Phase.WORST else "Configured"
                legend += f"   {phase} · {quantity(result.offset_s, 's')}"
            yield Static(legend, id="inspect-legend")
        yield Static(id="cursor-values")
        yield Static(id="edge")
        yield Footer()

    def on_mount(self) -> None:
        self.show_reading(self.point)

    def show_reading(self, point: Reading) -> None:
        self.point = point
        self.chart.mark(point.time_s, point.capacitor_v if self.capacitor else point.load_v)
        load, cap = (" ", "●") if self.capacitor else ("●", " ")
        self.query_one("#cursor-values", Static).update(
            f"[b]{quantity(point.time_s, 's')}[/b]    {point.state}  "
            f"{point.current_a * 1000:.7g} mA\n"
            f"[#51e5ce]{load} Load  {quantity(point.load_v, 'V')}[/]    "
            f"[#ffc875]{cap} Capacitor  {quantity(point.capacitor_v, 'V')}[/]",
            layout=False,
        )
        text = "Click to position   ·   Shift + arrows move 10 columns"
        if point.step:
            before, after = point.step
            text = f"ESR step   {quantity(before, 'V')} → {quantity(after, 'V')}"
        edge = self.query_one("#edge", Static)
        if edge.content != text:
            edge.update(text, layout=False)

    @on(Chart.Selected)
    def select_time(self, event: Chart.Selected) -> None:
        event.stop()
        self.show_reading(self.trace.at(event.time_s))

    def action_move(self, delta: int) -> None:
        last = self.chart.last_column
        column = round(self.point.time_s / self.duration * last)
        self.action_jump(max(0, min(last, column + delta)) / last)

    def action_jump(self, fraction: float) -> None:
        self.show_reading(self.trace.at(self.duration * fraction))

    def action_lookup_time(self) -> None:
        self.app.push_screen(Lookup(self.trace, False), self._found)

    def action_lookup_voltage(self) -> None:
        self.app.push_screen(Lookup(self.trace, True), self._found)

    def _found(self, result: tuple[Reading, bool] | None) -> None:
        if result:
            point, self.capacitor = result
            self.show_reading(point)
