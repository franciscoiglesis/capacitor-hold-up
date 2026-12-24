"""Analytical readings on a single discharge, including a fixed worst-case alignment."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from math import isclose

from .model import Circuit, Result, Status, validate
from .solver import (
    Waveform,
    advance,
    constant_current,
    duration_per_farad,
    split_period,
    switch_tolerance,
)


@dataclass(frozen=True)
class Reading:
    time_s: float
    capacitor_v: float
    load_v: float
    current_a: float
    state: str
    step: tuple[float, float] | None = None


class Trace:
    """Query the physical waveform already chosen by an estimate or sizing result."""

    def __init__(self, rail: Circuit, result: Result):
        if not result.cap_f:
            raise ValueError("This result has no discharge curve.")
        if rail.pulse and result.offset_s is not None:
            rail = replace(rail, pulse=replace(rail.pulse, offset_s=result.offset_s))
        self.rail = rail
        self.result = result
        self.cap = result.cap_f
        self.current = constant_current(rail)
        self.wave = Waveform(rail, self.cap, rail.pulse) if self.current is None else None

    def at(self, time_s: float) -> Reading:
        """Use the incoming current at a switch, except when the result ended on its left."""
        return self._reading(time_s)

    def endpoints(self, left: float, right: float) -> Iterator[tuple[float, float]]:
        """Yield candidate voltage and current extrema over a display interval."""
        if left == right:
            # Adjacent bin edges can round to the same representable time.
            point = self.at(left)
            yield point.capacitor_v, point.current_a
        elif self.wave:
            yield from self.wave.endpoints(left, right)
        else:
            for time in (left, right):
                yield (
                    advance(self.rail, self.cap, self.rail.start_v, self.current, time),
                    self.current,
                )

    def _reading(self, time: float, event: Result | None = None) -> Reading:
        validate("Time", time, zero=True)
        if isclose(time, self.result.time_s, rel_tol=1e-14):
            time = self.result.time_s
            event = event or self.result
        if time > self.result.time_s:
            raise ValueError("Time is outside the displayed interval.")

        rail = self.rail
        step = None
        if self.wave:
            index, pos = split_period(time, self.wave.period)
            # Offsets reconstructed by the worst-case solver may differ by a few ulps.
            tol = switch_tolerance(time, self.wave.period)
            if self.wave.period - pos <= tol:
                index, pos = index + 1, 0.0
            elif pos <= tol:
                pos = 0.0
            previous = self.wave.segments[-1][1]
            start = 0.0
            for end, amps in self.wave.segments:
                if pos < end - tol or end == self.wave.period:
                    break
                previous, start = amps, end
            if abs(pos - start) <= tol:
                pos = start
            voltage = self.wave.partial(self.wave.start_voltage(index), pos)
            if time and pos == start and previous != amps:
                before = rail.load_voltage(voltage, previous)
                after = rail.load_voltage(voltage, amps)
                if before != after:
                    step = before, after
                if event and (
                    abs(event.load_v - before) < abs(event.load_v - after)
                    or (before == after and event.status == Status.BROWNOUT)
                ):
                    amps = previous
            state = "Pulse" if amps == rail.pulse.current_a else "Base"
        else:
            amps = self.current
            state = "Steady" if amps == rail.base_a else "Pulse"
            voltage = advance(rail, self.cap, rail.start_v, amps, time)
        load = rail.load_voltage(voltage, amps)
        if event:
            voltage, load = event.capacitor_v, event.load_v
        return Reading(time, voltage, load, amps, state, step)

    def first_at_or_below(self, voltage: float, *, capacitor: bool = False) -> Reading | None:
        """Find the first threshold event without changing phase or the original cutoff."""
        validate("Voltage", voltage)
        if voltage >= self.rail.start_v:
            return self.at(0.0)
        rail = replace(self.rail, cutoff_v=voltage)
        if self.wave:
            hit = Waveform(rail, self.cap, rail.pulse).first_crossing(
                self.result.time_s, capacitor=capacitor
            )
            if hit.status == Status.BROWNOUT:
                return self._reading(hit.time_s, None if capacitor else hit)
            # Splitting a rounded final time may stop just before its ESR step.
            # The original solver already evaluated that endpoint on the correct side.
            final = self.result.capacitor_v if capacitor else self.result.load_v
            return self.at(self.result.time_s) if final <= voltage else None

        threshold = voltage if capacitor else rail.threshold(self.current)
        time = self.cap * duration_per_farad(rail, rail.start_v, self.current, threshold)
        if time > self.result.time_s and not isclose(time, self.result.time_s, rel_tol=1e-14):
            return None
        return self.at(time)
