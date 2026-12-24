"""Interactive capacitor hold-up calculator."""

from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import Resize
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Footer, Input, Label, Select, Static

from .. import VERSION
from ..model import Phase, Result, Status
from ..sizing import size
from ..solver import estimate
from ..trace import Trace
from ..units import FIELDS, INFEASIBLE, STATUS_TEXT, circuit, headline, parse, quantity
from .chart import Chart
from .inspect import Inspector


class Help(ModalScreen):
    BINDINGS = (("escape", "dismiss", "Close"), ("f1", "dismiss", "Close"))

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Label("Calculator guide", classes="section")
            yield Static(
                "[b]Estimate time[/b] until the load first reaches cutoff. "
                "A > sign means the time limit was reached first.\n\n"
                "[b]Size capacitor[/b] for a target time. This is a theoretical minimum. "
                "Allow margin for bias, tolerance, temperature and aging.\n\n"
                "[b]Units[/b]  Use the indicated unit or type a suffix such as "
                "1 mF, 47 uF, 0.1 A, 20 ms, 50 mohm or 10 kohm. Use a decimal point.\n\n"
                "[b]Pulses[/b]  Base current applies between pulses. Pulse current replaces it "
                "during a pulse. A 10 mA base plus a 120 mA transmitter means 130 mA total. "
                "The displayed average excludes the bleeder. Configured phase "
                "uses the time to the next pulse start. A pulse may wrap across power loss. "
                "Worst case searches all alignments, including an active pulse at time zero.\n\n"
                "[b]Graph[/b]  The load trace includes ESR and bleeder losses. "
                "It covers the capacitor trace where the two coincide. Click the graph "
                "or press F3 to inspect. Use T for time or V for the first threshold "
                "crossing on the displayed waveform. Esc returns to the form.\n\n"
                "Tab / Shift+Tab move focus. Space toggles options. "
                "Enter or F5 calculates. F2 switches mode. Ctrl+R restores the example."
            )
            yield Button("Close  Esc", id="close")

    @on(Button.Pressed)
    def close_guide(self) -> None:
        self.dismiss()


class Parameter(Vertical):
    def __init__(self, key: str):
        super().__init__(id=f"row-{key}")
        self.key = key

    def compose(self) -> ComposeResult:
        field = FIELDS[self.key]
        tip = {
            "base_ma": "External current between pulses, or the steady load",
            "pulse_ma": "Total current during a pulse, including any base consumption",
        }.get(self.key, field.label)
        with Horizontal():
            yield Label(field.label)
            yield Input(field.example, id=self.key, compact=True, tooltip=tip)
            yield Label(field.unit, classes="unit")
        yield Static("", classes="error", id=f"error-{self.key}")

    def on_input_changed(self, event: Input.Changed) -> None:
        # An explicit unit in the input replaces the default one beside it.
        self.query_one(".unit").display = not event.value.rstrip()[-1:].isalpha()

    def on_resize(self, event: Resize) -> None:
        if self.key == "pulse_ma":
            label = "Pulse current (total)" if event.size.width >= 47 else "Pulse total"
            self.query_one(Label).update(label)


class Calculator(App):
    TITLE = "Capacitor Hold-Up Calculator"
    CSS_PATH = "styles.tcss"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = (
        ("f1", "help", "Help"),
        ("f2", "mode", "Mode"),
        ("f3", "inspect", "Inspect"),
        ("f5", "calculate", "Calculate"),
        ("ctrl+r", "reset", "Reset"),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    )

    def __init__(self):
        super().__init__()
        self.sizing = False
        self.phases = {False: Phase.CONFIGURED, True: Phase.WORST}
        self.saved = None
        self._options = None
        self._errors = {}

    def compose(self) -> ComposeResult:
        with Horizontal(id="banner"):
            yield Label(self.TITLE, id="title")
            yield Label(f"v{VERSION}", id="version")
        with Horizontal(id="toolbar"):
            yield Button("Estimate time", id="estimate")
            yield Button("Size capacitor", id="size")
            yield Button("Calculate  F5", id="calculate")
        with Horizontal(id="workspace"):
            with VerticalScroll(id="form"):
                yield Label("Supply & load", classes="section")
                for key in (
                    "cap_uf",
                    "target_ms",
                    "start_v",
                    "cutoff_v",
                    "base_ma",
                    "esr_ohm",
                    "max_time_s",
                ):
                    yield Parameter(key)
                yield Checkbox("Pulsed load", id="pulsed", compact=True)
                with Vertical(id="pulse-options"):
                    yield Select(
                        [("Configured phase", Phase.CONFIGURED), ("Worst case", Phase.WORST)],
                        allow_blank=False,
                        value=Phase.CONFIGURED,
                        id="phase",
                        compact=True,
                    )
                    for key in ("pulse_ma", "width_ms", "period_ms", "offset_ms"):
                        yield Parameter(key)
                    yield Static(id="pulse-summary")
                yield Checkbox("Bleeder resistor", id="bleed", compact=True)
                yield Parameter("bleeder_ohm")
            with VerticalScroll(id="results"):
                yield Static(id="caption", classes="section")
                yield Static(id="value")
                yield Static(id="status")
                yield Static(id="readings")
                yield Label("Discharge  /  V      F3 Inspect", classes="section")
                yield Chart()
                yield Static(
                    "[#ffc875]─ Capacitor[/]  [#51e5ce]─ Load[/]  [#ff8591]┄ Cutoff[/]", id="legend"
                )
                yield Static(id="note")
        yield Footer()

    def on_mount(self) -> None:
        self.action_reset()

    def on_resize(self, event: Resize) -> None:
        # The form may be behind the inspector when the terminal changes size.
        form = self.screen_stack[0]
        form.set_class(event.size.width < 76, "narrow")
        form.set_class(event.size.height < 30, "compact")

    def action_help(self) -> None:
        self.push_screen(Help())

    @on(Chart.Selected)
    def open_at(self, event: Chart.Selected) -> None:
        self.action_inspect(event.time_s)

    def action_inspect(self, time_s: float | None = None) -> None:
        data = self.query_one(Chart).data
        if not data or self.query_one("#results").has_class("outdated"):
            self.notify("Calculate the current inputs with F5 before inspecting.")
        elif not data[1].time_s or not data[1].cap_f:
            self.notify("There is no discharge interval to inspect.")
        else:
            self.push_screen(Inspector(Trace(*data), self.phases[self.sizing], time_s))

    def action_reset(self) -> None:
        self.sizing = False
        self.phases = {False: Phase.CONFIGURED, True: Phase.WORST}
        for key, field in FIELDS.items():
            self.query_one(f"#{key}", Input).value = field.example
        self.query_one("#pulsed", Checkbox).value = False
        self.query_one("#bleed", Checkbox).value = False
        self.query_one("#phase", Select).value = Phase.CONFIGURED
        self.query_one("#form").scroll_home(animate=False)
        self.query_one("#cap_uf").focus()
        self.action_calculate()

    def action_mode(self) -> None:
        self.sizing = not self.sizing
        self.query_one("#phase", Select).value = self.phases[self.sizing]
        self.refresh_form()
        self.query_one("#target_ms" if self.sizing else "#cap_uf").focus()

    @on(Button.Pressed)
    def button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "calculate":
            self.action_calculate()
        elif (event.button.id == "size") != self.sizing:
            self.action_mode()

    def configure_form(self, pulsed: bool, bleed: bool, phase: Phase) -> None:
        self.query_one("#pulse-options").display = pulsed
        self.query_one("#form").set_class(pulsed, "expanded")
        for key, text, active in (
            ("size", "Size capacitor", self.sizing),
            ("estimate", "Estimate time", not self.sizing),
        ):
            button = self.query_one(f"#{key}", Button)
            button.set_class(active, "active")
            button.label = ("● " if active else "○ ") + text
        hidden = {"cap_uf", "max_time_s"} if self.sizing else {"target_ms"}
        if not bleed:
            hidden.add("bleeder_ohm")
        if not pulsed:
            hidden.update({"pulse_ma", "width_ms", "period_ms", "offset_ms"})
        if phase == Phase.WORST:
            hidden.add("offset_ms")
        self._fields = {}
        for key in FIELDS:
            self.query_one(f"#row-{key}").display = key not in hidden
            if key not in hidden:
                self._fields[key] = self.query_one(f"#{key}", Input)

    def update_pulse_summary(self, values: dict[str, float]) -> None:
        summary = self.query_one("#pulse-summary", Static)
        text = "Duty —    Mean load —"
        if {"base_ma", "pulse_ma", "width_ms", "period_ms"} <= values.keys():
            duty = values["width_ms"] / values["period_ms"]
            if duty <= 1:
                mean = values["base_ma"] * (1 - duty) + values["pulse_ma"] * duty
                text = f"Duty {duty * 100:.5g}%"
                text += f"    Mean load {mean * 1000:.6g} mA"
        if summary.content != text:
            summary.update(text)

    @on(Input.Changed)
    @on(Checkbox.Changed)
    @on(Select.Changed)
    def refresh_form(self) -> dict[str, float]:
        pulsed = self.query_one("#pulsed", Checkbox).value
        bleed = self.query_one("#bleed", Checkbox).value
        phase = self.query_one("#phase", Select).value
        self.phases[self.sizing] = phase
        options = self.sizing, pulsed, bleed, phase
        if options != self._options:
            self.configure_form(pulsed, bleed, phase)
            self._options = options

        values, errors = {}, {}
        for key, field in self._fields.items():
            try:
                values[key] = parse(key, field.value)
            except ValueError as exc:
                errors[key] = str(exc)
        if pulsed:
            self.update_pulse_summary(values)
        if not errors:
            try:
                circuit(values)
            except ValueError as exc:
                errors["offset_ms" if str(exc).startswith("Offset") else "width_ms"] = str(exc)
        for key in self._errors.keys() | errors.keys():
            if errors.get(key) == self._errors.get(key):
                continue
            error = self.query_one(f"#error-{key}", Static)
            error.display = key in errors
            if key in errors:
                error.update(errors[key])
            self.query_one(f"#{key}").set_class(key in errors, "invalid")
        self._errors = errors
        self.query_one("#calculate").disabled = bool(errors)
        stale = bool(errors) or self.saved != (self.sizing, phase, values)
        results = self.query_one("#results")
        if stale != results.has_class("outdated"):
            results.set_class(stale, "outdated")
            message = "Outdated  ·  Press F5 to calculate" if stale else self._last_status
            self.query_one("#status", Static).update(message)
        return {} if errors else values

    @on(Input.Submitted)
    def action_calculate(self) -> None:
        values = self.refresh_form()
        if not values:
            self.query_one(".invalid").focus()
            return
        phase = self.phases[self.sizing]
        if self.saved == (self.sizing, phase, values):
            return
        rail = circuit(values)
        try:
            if self.sizing:
                result = size(rail, values["target_ms"], phase)
            else:
                result = estimate(rail, values["cap_uf"], values["max_time_s"], phase)
        except ArithmeticError as exc:
            self.query_one("#status", Static).update(f"Calculation failed. {exc}")
            return
        self.saved = (self.sizing, phase, values)
        self.query_one("#results").remove_class("outdated")
        self.show_result(result, phase)
        chart = self.query_one(Chart)
        chart.data = (rail, result)
        chart.refresh()
        self.query_one("#results").scroll_home(animate=False)

    def show_result(self, result: Result, phase: Phase) -> None:
        label, value = headline(result, self.sizing)
        self.query_one("#caption", Static).update(label)
        self.query_one("#value", Static).update(value)
        self._last_status = "◆ " + STATUS_TEXT[result.status]
        self.query_one("#status", Static).update(self._last_status)
        readings = []
        if result.capacitor_v is not None:
            readings += [
                ("Capacitor voltage", quantity(result.capacitor_v, "V")),
                ("Load voltage", quantity(result.load_v, "V")),
            ]
        if result.offset_s is not None:
            name = "Worst case" if phase == Phase.WORST else "Configured"
            readings.append((f"{name} offset", quantity(result.offset_s, "s")))
        lines = [f"{label:<18} {value:>15}" for label, value in readings]
        self.query_one("#readings", Static).update("\n".join(lines))
        note = "Theoretical minimum. Allow design margin." if self.sizing else ""
        if result.status == Status.INFEASIBLE:
            note = INFEASIBLE
        elif result.status == Status.HORIZON:
            note = "Increase the time limit to find the cutoff."
        self.query_one("#note", Static).update(note)
