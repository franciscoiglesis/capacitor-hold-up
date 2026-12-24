"""Analytical discharge of a capacitor and series ESR feeding a rail."""

from collections.abc import Callable, Iterator
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from math import exp, expm1, inf, isclose, isfinite, log1p, ulp

from .model import CalculationError, Circuit, Phase, Pulse, Result, Status, validate


def constant_current(rail: Circuit) -> float | None:
    pulse = rail.pulse
    if not pulse or rail.base_a == pulse.current_a:
        return rail.base_a
    if pulse.width_s == pulse.period_s:
        return pulse.current_a
    return None


def duration_per_farad(rail: Circuit, voltage: float, current: float, threshold: float) -> float:
    """Seconds per farad from voltage to a lower internal voltage."""
    margin = voltage - threshold
    if margin <= 0:
        return 0.0
    if rail.bleeder_ohm is None:
        return margin / current if current else inf
    resistance = rail.bleeder_ohm
    duration = (resistance + rail.esr_ohm) * log1p(margin / (threshold + current * resistance))
    if not isfinite(duration) or duration == 0:
        raise CalculationError("Discharge time is out of range. Check the bleeder resistance.")
    return duration


def seconds_per_farad(rail: Circuit, current: float) -> float:
    return duration_per_farad(rail, rail.start_v, current, rail.threshold(current))


def advance(rail: Circuit, cap_f: float, voltage: float, current: float, dt: float) -> float:
    """Compute internal voltage after an uninterrupted current interval."""
    if rail.bleeder_ohm is None:
        return voltage - current * dt / cap_f
    tau = (rail.bleeder_ohm + rail.esr_ohm) * cap_f
    if not isfinite(tau) or tau == 0:
        raise CalculationError("RC time constant is outside numerical range.")
    return voltage * exp(-dt / tau) + current * rail.bleeder_ohm * expm1(-dt / tau)


def _within(hit: float, duration: float) -> bool:
    return hit <= duration or isclose(hit, duration, rel_tol=1e-14)


def switch_tolerance(time: float, period: float) -> float:
    """Allow for rounding in both the absolute time and the reconstructed phase."""
    return 4 * max(ulp(time), ulp(period))


def split_period(time: float, period: float) -> tuple[int, float]:
    # Preserve exact decimal boundaries such as 300 ms / 100 ms.
    try:
        count, remainder = divmod(Decimal(str(time)), Decimal(str(period)))
    except InvalidOperation as exc:
        raise CalculationError("Reduce the time span or increase the period.") from exc
    if count > 2**52:
        raise CalculationError("Too many periods to resolve. Reduce the time span.")
    return int(count), float(remainder)


def intervals(base: float, pulse: Pulse) -> list[tuple[float, float]]:
    """Return (end time, current) pairs, including a pulse spanning the origin."""
    start = Decimal(str(pulse.offset_s))
    stop = start + Decimal(str(pulse.width_s))
    period = Decimal(str(pulse.period_s))
    if isclose(float(stop), pulse.period_s, rel_tol=1e-15):
        stop = period
    if stop > period:
        return [
            (float(stop - period), pulse.current_a),
            (float(start), base),
            (pulse.period_s, pulse.current_a),
        ]
    segments = []
    if start:
        segments.append((pulse.offset_s, base))
    segments.append((float(stop), pulse.current_a))
    if stop < period:
        segments.append((pulse.period_s, base))
    return segments


def _first_cycle(count: int, failed: Callable[[int], bool]) -> int:
    """First complete cycle containing a crossing, or count for the final partial cycle."""
    low, high = 0, count
    while low < high:
        mid = (low + high) // 2
        if failed(mid):
            high = mid
        else:
            low = mid + 1
    return low


class Waveform:
    """Repeat a piecewise current waveform by composing its affine voltage map."""

    def __init__(self, rail: Circuit, cap_f: float, pulse: Pulse):
        self.rail = rail
        self.cap_f = cap_f
        self.period = pulse.period_s
        self.offset = pulse.offset_s
        self.segments = intervals(rail.base_a, pulse)
        self.decay = 0.0
        if rail.bleeder_ohm:
            self.decay = self.period / ((rail.bleeder_ohm + rail.esr_ohm) * cap_f)
        self.bias = self.partial(0.0, self.period)

    def partial(self, voltage: float, duration: float) -> float:
        start = 0.0
        for end, current in self.segments:
            voltage = advance(self.rail, self.cap_f, voltage, current, min(end, duration) - start)
            if duration <= end:
                break
            start = end
        return voltage

    def cycle_map(self, count: int) -> tuple[float, float]:
        """Coefficients a, b in V(nP) = a V(0) + b, without iterating n times."""
        if not count:
            return 1.0, 0.0
        if not self.decay:
            return 1.0, self.bias * count
        scale = expm1(-count * self.decay) / expm1(-self.decay)
        return exp(-count * self.decay), self.bias * scale

    def start_voltage(self, index: int) -> float:
        a, b = self.cycle_map(index)
        return a * self.rail.start_v + b

    def endpoints(self, left: float, right: float) -> Iterator[tuple[float, float]]:
        """Yield capacitor voltage and current at candidate extrema for a display bin."""
        first, begin = split_period(left, self.period)
        last, finish = split_period(right, self.period)
        # Both voltages decrease at a given phase. Only the first and last
        # complete cycles can contribute extrema between the partial cycles.
        for index in {first, first + 1, last - 1, last}:
            if not first <= index <= last:
                continue
            initial = self.start_voltage(index)
            # A switch on the left boundary belongs to this bin. Include the
            # outgoing voltage, even when the switch starts a new period.
            if index == first and left and not begin:
                yield initial, self.segments[-1][1]
            start = 0.0
            for end, current in self.segments:
                lo = max(start, begin) if index == first else start
                hi = min(end, finish) if index == last else end
                if lo < hi:
                    yield self.partial(initial, lo), current
                    yield self.partial(initial, hi), current
                elif index == first and end == begin:
                    yield self.partial(initial, end), current
                start = end

    def first_crossing(self, limit_s: float, *, capacitor: bool = False) -> Result:
        """Search this fixed phase against the load or internal voltage cutoff."""
        count, tail = split_period(limit_s, self.period)
        index = _first_cycle(
            count, lambda i: self.scan(i, self.period, capacitor).status == Status.BROWNOUT
        )
        result = self.scan(index, self.period if index < count else tail, capacitor)
        time = limit_s if result.status == Status.HORIZON else min(limit_s, result.time_s)
        return replace(result, time_s=time)

    def scan(self, index: int, duration: float, capacitor: bool = False) -> Result:
        voltage = self.start_voltage(index)
        start = 0.0
        for end, current in self.segments:
            dt = min(duration, end) - start
            required = self.rail.cutoff_v if capacitor else self.rail.threshold(current)
            hit = self.cap_f * duration_per_farad(self.rail, voltage, current, required)
            # A reconstructed phase can shift a switching edge by a few ulps.
            # Resolve near ties in voltage too, especially on a short last interval.
            final = advance(self.rail, self.cap_f, voltage, current, dt)
            if _within(hit, dt) or (
                dt and isfinite(hit) and isclose(final, required, rel_tol=4e-15)
            ):
                time = index * self.period + start + min(hit, dt)
                voltage = min(voltage, required)
                load = self.rail.load_voltage(voltage, current)
                return Result(Status.BROWNOUT, time, self.cap_f, voltage, load, self.offset)
            voltage = final
            if duration < end:
                break
            start = end
        load = self.rail.load_voltage(voltage, current)
        time = index * self.period + duration
        return Result(Status.HORIZON, time, self.cap_f, voltage, load, self.offset)


def _worst(rail: Circuit, cap_f: float, limit: float, pulse: Pulse) -> Result:
    """Invert the minimum-voltage envelope, looking backwards from a high-current edge."""
    period = pulse.period_s
    high, low = max(rail.base_a, pulse.current_a), min(rail.base_a, pulse.current_a)
    pulse_high = high == pulse.current_a
    gap = float(Decimal(str(period)) - Decimal(str(pulse.width_s)))
    width = pulse.width_s if pulse_high else gap
    required = rail.threshold(high)
    if rail.start_v <= required:
        return Result(
            Status.BROWNOUT,
            0,
            cap_f,
            rail.start_v,
            rail.load_voltage(rail.start_v, high),
            0.0 if pulse_high else gap,
        )

    # The final n cycles each end with high current. The remaining prefix
    # consists of up to one low interval followed by up to one high interval.
    canonical = replace(pulse, offset_s=gap if pulse_high else 0.0)
    wave = Waveform(rail, cap_f, canonical)
    count, tail = split_period(limit, period)

    def reached(voltage: float) -> bool:
        return voltage <= required or isclose(voltage, required, rel_tol=4e-15)

    index = _first_cycle(count, lambda i: reached(wave.start_voltage(i + 1)))
    duration = period if index < count else tail
    a, b = wave.cycle_map(index)
    high_time = min(duration, width)
    high_end = a * advance(rail, cap_f, rail.start_v, high, high_time) + b
    final = high_end
    if duration > width and not reached(high_end):
        prefix = advance(rail, cap_f, rail.start_v, low, duration - width)
        final = a * advance(rail, cap_f, prefix, high, width) + b

    # Decide which interval contains the hit in volts, just as in the cycle
    # search. Inverting a nearly exact tie first can round the hit past the
    # interval, or even produce infinity when the lower current is zero.
    if index < count or reached(final):
        target = (required - b) / a
        if reached(high_end):
            hit = cap_f * duration_per_farad(rail, rail.start_v, high, target)
            elapsed = min(hit, high_time)
        else:
            gain = exp(-width / period * wave.decay)
            before = (target - advance(rail, cap_f, 0, high, width)) / gain
            hit = width + cap_f * duration_per_farad(rail, rail.start_v, low, before)
            elapsed = min(hit, duration)
        status = Status.BROWNOUT
        voltage = required
        time = min(limit, index * period + elapsed)
    else:
        status = Status.HORIZON
        elapsed = duration
        voltage = final
        time = limit
    offset = (elapsed - width if pulse_high else elapsed) % period
    # Inversion can put a complete cycle a few ulps short of its endpoint.
    # Keep the canonical phase so replay does not invent a tiny extra interval.
    if elapsed == 0 or period - elapsed <= switch_tolerance(time, period):
        offset = canonical.offset_s
    if time <= width:
        # Any phase holding high for the whole interval is optimal. Starting
        # high avoids subtracting a short discharge time from a long period.
        offset = 0.0 if pulse_high else gap
    elif isclose(offset, period, rel_tol=1e-14):
        offset = 0.0
    return Result(status, time, cap_f, voltage, rail.load_voltage(voltage, high), offset)


def estimate(
    rail: Circuit, cap_f: float, limit_s: float = 120, phase: Phase = Phase.CONFIGURED
) -> Result:
    validate("Capacitance", cap_f)
    validate("Time limit", limit_s)
    current = constant_current(rail)
    if current is not None:
        hit = cap_f * seconds_per_farad(rail, current)
        status = Status.NO_DISCHARGE if current == 0 and not rail.bleeder_ohm else Status.HORIZON
        if _within(hit, limit_s):
            status = Status.BROWNOUT
        time = min(hit, limit_s)
        voltage = advance(rail, cap_f, rail.start_v, current, time)
        return Result(status, time, cap_f, voltage, rail.load_voltage(voltage, current))

    pulse = rail.pulse
    assert pulse is not None
    if phase == Phase.WORST:
        return _worst(rail, cap_f, limit_s, pulse)
    return Waveform(rail, cap_f, pulse).first_crossing(limit_s)
