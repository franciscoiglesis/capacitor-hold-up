"""Terminal discharge plot with extrema-preserving time bins."""

from itertools import groupby
from typing import NamedTuple

from rich.segment import Segment
from rich.style import Style
from textual.events import Click
from textual.geometry import Region
from textual.message import Message
from textual.strip import Strip
from textual.timer import Timer
from textual.widget import Widget

from ..model import Circuit, Result
from ..trace import Trace
from ..units import quantity


class Band(NamedTuple):
    cap_min: float
    cap_max: float
    load_min: float
    load_max: float


def bands(rail: Circuit, result: Result, columns: int) -> list[Band]:
    """Project a single physical waveform, including the worst-case phase if selected."""
    if not result.cap_f or not result.time_s:
        return []
    trace = Trace(rail, result)
    data = []
    for i in range(columns):
        left, right = result.time_s * (i / columns), result.time_s * ((i + 1) / columns)
        points = list(trace.endpoints(left, right))
        caps = [v for v, _ in points]
        loads = [rail.load_voltage(v, amps) for v, amps in points]
        if i == columns - 1:
            caps.append(result.capacitor_v)
            loads.append(result.load_v)
        data.append(Band(min(caps), max(caps), min(loads), max(loads)))
    return data


AXIS = 9
LABEL = Style(color="#a0b7cb")
GRID = Style(color="#3b5164")
CAP = Style(color="#ffc875")
LOAD = Style(color="#51e5ce")
CUTOFF = Style(color="#ff8591")
EVENT = Style(color="#ffcb80", bold=True)
GUIDE = Style(color="#b1cde0", bgcolor="#25435c")
MARK = Style(color="#101b25", bgcolor="#d0f9fa", bold=True)
DOTS = ((1, 2, 4, 64), (8, 16, 32, 128))


def time_ticks(width: int, duration: float) -> tuple[set[int], str]:
    """Choose a single time unit and the densest set of non-overlapping labels."""
    unit = quantity(duration, "s").split()[-1]
    scale = {"s": 1, "ms": 1e3, "µs": 1e6, "ns": 1e9}[unit]
    for divisions in (8, 4, 2, 1):
        if divisions > 1 and width < divisions * 8:
            continue
        positions = {round(i * (width - 1) / divisions) for i in range(divisions + 1)}
        line = ""
        for i, x in enumerate(sorted(positions)):
            text = f"{duration * scale * (i / divisions):.4g}"
            if i == divisions:
                text += f" {unit}"
            left = min(max(0, x - len(text) // 2), width - len(text))
            if i and left < len(line) + 1:
                break
            line = line.ljust(left) + text
        else:
            return positions, line
    return set(), quantity(duration, "s")[:width].rjust(width)


def dot_row(value: float, high: float, low: float, height: int) -> int:
    last = 4 * height - 1
    return max(0, min(last, round((high - value) / (high - low) * last)))


def voltage_label(volts: float) -> str:
    """Keep as many significant digits as fit beside the vertical axis."""
    precision = AXIS - 2
    while True:
        label = f"{volts:.{precision}g}".replace("e+", "e").replace("e-0", "e-")
        if len(label) < AXIS or precision == 1:
            return label
        precision -= 1


def plot_rows(rail: Circuit, result: Result, samples: list[Band], height: int) -> list[Strip]:
    """Rasterize the two voltage envelopes once, grouping adjacent cells by style."""
    width = len(samples) // 2
    low = min(rail.cutoff_v, result.load_v)
    span = rail.start_v - low

    def row(v: float) -> int:
        return dot_row(v, rail.start_v, low, height)

    ticks, times = time_ticks(width, result.time_s)
    divisions = 8 if height >= 17 else 4 if height >= 5 else 2
    labels = {}
    for i in range(divisions + 1):
        value = low if i == divisions else rail.start_v - span * (i / divisions)
        labels[row(value) // 4] = voltage_label(value)
    cutoff = row(rail.cutoff_v) // 4
    endpoint = row(result.load_v) // 4
    dots = [bytearray(width) for _ in range(height)]
    colors = [[CAP] * width for _ in range(height)]
    for x, band in enumerate(samples):
        for color, (minimum, maximum) in ((CAP, band[:2]), (LOAD, band[2:])):
            for y in range(row(maximum), row(minimum) + 1):
                dots[y // 4][x // 2] |= DOTS[x % 2][y % 4]
                colors[y // 4][x // 2] = color

    rows = []
    for y, masks in enumerate(dots):
        label = labels.get(y, "").rjust(AXIS - 2).ljust(AXIS - 1)
        segments = [Segment(label + "┤", LABEL)]
        line = "┄" if y == cutoff else "┈" if y in labels else " "
        chars = [line] * width
        styles = [CUTOFF if y == cutoff else GRID] * width
        for x in ticks:
            chars[x] = "┼" if y in labels else "┊"
        for x, mask in enumerate(masks):
            if mask:
                chars[x], styles[x] = chr(0x2800 + mask), colors[y][x]
        if y == endpoint:
            chars[-1], styles[-1] = "◆", EVENT
        for style, group in groupby(range(width), key=styles.__getitem__):
            segments.append(Segment("".join(chars[x] for x in group), style))
        rows.append(Strip(segments, width + AXIS))
    rows.append(Strip([Segment(" " * AXIS + times, LABEL)], width + AXIS))
    return rows


def crosshair(row: Strip, x: int, selected: bool) -> Strip:
    """Split one segment in a row of single-cell glyphs, reusing all others."""
    segments = list(row)
    for i, segment in enumerate(segments):
        text, style, _ = segment
        if x < len(text):
            cell = "┊" if text[x] in " ┊┈┼┄" else text[x]
            symbol = Segment("●", MARK) if selected else Segment(cell, GUIDE)
            segments[i : i + 1] = [Segment(text[:x], style), symbol, Segment(text[x + 1 :], style)]
            break
        x -= len(text)
    return Strip(segments, row.cell_length)


class Chart(Widget):
    """Keep physical samples, rasterized rows and transient overlays independent."""

    data: tuple[Circuit, Result] | None = None
    _sample_key = None
    _frame_key = None
    _resize_timer: Timer | None = None
    _cursor: tuple[float, float] | None = None

    class Selected(Message):
        def __init__(self, time_s: float):
            super().__init__()
            self.time_s = time_s

    @property
    def last_column(self) -> int:
        return max(1, self.content_size.width - AXIS - 1)

    def on_click(self, event: Click) -> None:
        offset = event.get_content_offset(self)
        if self.data and offset:
            column = max(0, min(self.last_column, offset.x - AXIS))
            self.post_message(self.Selected(self.data[1].time_s * (column / self.last_column)))

    def _position(self) -> tuple[int, int]:
        time, voltage = self._cursor
        rail, result = self.data
        low = min(rail.cutoff_v, result.load_v)
        y = dot_row(voltage, rail.start_v, low, max(1, self.content_size.height - 1))
        return AXIS + round(time / result.time_s * self.last_column), y // 4

    def mark(self, time_s: float, voltage: float) -> None:
        """Invalidate only the old and new crosshair rows and columns."""
        positions = [self._position()] if self._cursor else []
        self._cursor = time_s, voltage
        positions.append(self._position())
        width, height = self.content_size
        self.refresh(
            *(Region(x, 0, 1, height) for x, _ in positions),
            *(Region(0, y, width, 1) for _, y in positions),
        )

    def samples(self, columns: int) -> list[Band]:
        key = self.data, columns
        if self._sample_key != key:
            self._samples = bands(*self.data, columns)
            self._sample_key = key
        return self._samples

    def on_resize(self) -> None:
        if self._resize_timer:
            self._resize_timer.stop()
        if self._frame_key and self._frame_key[1] != self.content_size:
            self._resize_timer = self.set_timer(0.06, self._finish_resize)

    def _finish_resize(self) -> None:
        self._resize_timer = None
        self._frame_key = None
        self.refresh()

    def _draw(self) -> list[Strip]:
        width, height = self.content_size
        if not self.data:
            message = "Calculate to plot the discharge."
        elif not self.data[1].cap_f:
            message = "No discharge curve for this result."
        elif not self.data[1].time_s:
            message = "Cutoff reached immediately at power loss."
        elif width < AXIS + 8 or height < 4:
            message = "Enlarge the terminal."
        else:
            samples = self.samples(2 * (width - AXIS))
            return plot_rows(*self.data, samples, height - 1)
        return [Strip([Segment(message, LABEL)])]

    def render_line(self, y: int) -> Strip:
        if self._frame_key is None or self.data != self._frame_key[0]:
            self._rows = self._draw()
            self._frame_key = self.data, self.content_size
        width = self.content_size.width
        if y >= len(self._rows):
            return Strip.blank(width, self.rich_style)
        row = self._rows[y].adjust_cell_length(width)
        if self._cursor and width >= AXIS + 8 and y < self.content_size.height - 1:
            x, cy = self._position()
            return crosshair(row.apply_style(GUIDE if y == cy else self.rich_style), x, y == cy)
        return row.apply_style(self.rich_style)
