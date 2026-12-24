"""Immutable circuit inputs and results, expressed in SI units."""

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite


def validate(name: str, value: float, *, zero: bool = False) -> None:
    if not isfinite(value) or value < 0 or (value == 0 and not zero):
        bound = "non-negative" if zero else "positive"
        raise ValueError(f"{name} must be finite and {bound}.")


class CalculationError(ArithmeticError):
    """The requested solution exceeds numerical limits."""


class Phase(StrEnum):
    CONFIGURED = "configured"
    WORST = "worst"


class Status(StrEnum):
    BROWNOUT = "brownout"
    HORIZON = "horizon"
    NO_DISCHARGE = "no_discharge"
    SIZED = "sized"
    INFEASIBLE = "infeasible"


@dataclass(frozen=True)
class Pulse:
    current_a: float
    width_s: float
    period_s: float
    offset_s: float = 0.0

    def __post_init__(self) -> None:
        validate("Pulse current", self.current_a, zero=True)
        validate("Pulse width", self.width_s)
        validate("Pulse period", self.period_s)
        validate("Offset", self.offset_s, zero=True)
        if self.width_s > self.period_s:
            raise ValueError("Pulse width must not exceed the period.")
        if self.offset_s >= self.period_s:
            raise ValueError("Offset must be shorter than the period.")


@dataclass(frozen=True)
class Circuit:
    start_v: float
    cutoff_v: float
    base_a: float
    esr_ohm: float = 0.0
    bleeder_ohm: float | None = None
    pulse: Pulse | None = None

    def __post_init__(self) -> None:
        validate("Initial voltage", self.start_v)
        validate("Cutoff voltage", self.cutoff_v)
        validate("Base current", self.base_a, zero=True)
        validate("ESR", self.esr_ohm, zero=True)
        if self.bleeder_ohm is not None:
            validate("Bleeder resistance", self.bleeder_ohm)

    def threshold(self, current: float) -> float:
        """Internal voltage needed to sustain the cutoff at the load."""
        bleed = self.cutoff_v / self.bleeder_ohm if self.bleeder_ohm else 0
        threshold = self.cutoff_v + self.esr_ohm * (current + bleed)
        if not isfinite(threshold):
            raise CalculationError("Voltage drop is out of range. Check ESR and load current.")
        return threshold

    def load_voltage(self, voltage: float, current: float) -> float:
        ratio = self.esr_ohm / self.bleeder_ohm if self.bleeder_ohm else 0
        return (voltage - self.esr_ohm * current) / (1 + ratio)


@dataclass(frozen=True)
class Result:
    status: Status
    time_s: float
    cap_f: float | None
    capacitor_v: float | None
    load_v: float | None
    offset_s: float | None = None

    def __post_init__(self) -> None:
        values = (self.time_s, self.cap_f, self.capacitor_v, self.load_v, self.offset_s)
        if any(v is not None and not isfinite(v) for v in values):
            raise CalculationError(
                "Result is outside numerical range. Check units and input values."
            )
