"""Engineering notation at the UI boundary. Domain values are always SI."""

import re
from dataclasses import dataclass
from decimal import Decimal

from .model import Circuit, Pulse, Result, Status, validate


@dataclass(frozen=True)
class Field:
    label: str
    unit: str
    example: str
    zero: bool = False


FIELDS = {
    "cap_uf": Field("Capacitance", "µF", "1000"),
    "target_ms": Field("Target time", "ms", "100"),
    "start_v": Field("Initial voltage", "V", "3.3"),
    "cutoff_v": Field("Cutoff voltage", "V", "2.6"),
    "base_ma": Field("Base current", "mA", "10", True),
    "esr_ohm": Field("ESR", "Ω", "0", True),
    "max_time_s": Field("Time limit", "s", "120"),
    "pulse_ma": Field("Pulse current", "mA", "120", True),
    "width_ms": Field("Pulse width", "ms", "5"),
    "period_ms": Field("Pulse period", "ms", "50"),
    "offset_ms": Field("Offset", "ms", "0", True),
    "bleeder_ohm": Field("Bleeder", "Ω", "10000"),
}
PREFIXES = {"n": -9, "µ": -6, "m": -3, "": 0, "k": 3, "M": 6}
NUMBER = re.compile(r"([+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)\s*(\S*)")


def parse(key: str, text: str) -> float:
    return parse_field(FIELDS[key], text)


def parse_field(field: Field, text: str) -> float:
    """Read a decimal number in the field's default unit or an explicit SI unit."""
    match = NUMBER.fullmatch(text.strip())
    if not match:
        raise ValueError(f"Enter a number in {field.unit}.")
    number, suffix = match.groups()
    unit = (suffix or field.unit).replace("u", "µ").replace("μ", "µ").replace("ohm", "Ω")
    if not unit.endswith(field.unit[-1]) or unit[:-1] not in PREFIXES:
        raise ValueError(f"Expected a value in {field.unit}.")
    try:
        original = Decimal(number)
        value = float(original.scaleb(PREFIXES[unit[:-1]]))
    except ArithmeticError as exc:
        raise ValueError("Number is outside the supported range.") from exc
    if not value and original:
        raise ValueError("Number is too small.")
    validate(field.label, value, zero=field.zero)
    return value


def circuit(values: dict[str, float]) -> Circuit:
    pulse = None
    if "pulse_ma" in values:
        pulse = Pulse(
            values["pulse_ma"],
            values["width_ms"],
            values["period_ms"],
            values.get("offset_ms", 0.0),
        )
    return Circuit(
        values["start_v"],
        values["cutoff_v"],
        values["base_ma"],
        values["esr_ohm"],
        values.get("bleeder_ohm"),
        pulse,
    )


def quantity(value: float, unit: str) -> str:
    """Readable SI quantities for terminal output."""
    if unit in ("s", "F") and 0 < abs(value) < 1:
        for prefix, scale in (("m", 1e3), ("µ", 1e6), ("n", 1e9)):
            if abs(value) * scale >= 1 - 1e-12:
                return f"{value * scale:.9g} {prefix}{unit}"
    return f"{value:.9g} {unit}"


STATUS_TEXT = {
    Status.BROWNOUT: "Brownout",
    Status.HORIZON: "Time limit reached",
    Status.NO_DISCHARGE: "No discharge",
    Status.SIZED: "Target sustained",
    Status.INFEASIBLE: "Infeasible",
}


def headline(result: Result, sizing: bool) -> tuple[str, str]:
    if result.status == Status.INFEASIBLE:
        return "Minimum capacitance", "No finite value"
    if result.status == Status.NO_DISCHARGE:
        return ("Minimum capacitance", "None required") if sizing else ("Hold-up time", "Unlimited")
    if sizing:
        return "Minimum capacitance", quantity(result.cap_f, "F")
    prefix = "> " if result.status == Status.HORIZON else ""
    return "Hold-up time", prefix + quantity(result.time_s, "s")


INFEASIBLE = "Insufficient voltage headroom. Check initial voltage, cutoff, peak load and ESR."
