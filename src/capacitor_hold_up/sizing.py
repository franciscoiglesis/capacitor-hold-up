"""Minimum theoretical capacitance for a specified duration."""

from dataclasses import replace
from math import inf, isfinite, nextafter

from .model import CalculationError, Circuit, Phase, Result, Status, validate
from .solver import constant_current, estimate, intervals, seconds_per_farad


def _peak(rail: Circuit, target: float, phase: Phase) -> tuple[float, bool]:
    """Peak current including the final step, and whether any charge is drawn."""
    current = constant_current(rail)
    if current is not None:
        return current, bool(current or rail.bleeder_ohm)
    pulse = rail.pulse
    assert pulse is not None
    if phase == Phase.WORST:
        return max(rail.base_a, pulse.current_a), True
    peak, drawn = 0.0, bool(rail.bleeder_ohm)
    start = 0.0
    for end, current in intervals(rail.base_a, pulse):
        if start > target:
            break
        peak = max(peak, current)
        drawn |= current > 0 and start < target
        start = end
    return peak, drawn


def size(rail: Circuit, target_s: float, phase: Phase = Phase.WORST) -> Result:
    """Return the feasible upper end of the minimum-capacitance bracket."""
    validate("Target time", target_s)
    peak, drawn = _peak(rail, target_s, phase)
    offset = rail.pulse.offset_s if rail.pulse and phase == Phase.CONFIGURED else None
    if rail.start_v <= rail.threshold(peak):
        return Result(Status.INFEASIBLE, target_s, None, None, None, offset)
    if not drawn:
        return Result(
            Status.NO_DISCHARGE,
            target_s,
            0,
            rail.start_v,
            rail.load_voltage(rail.start_v, peak),
            offset,
        )

    # A constant peak load is a conservative upper bound for every allowed waveform.
    duration = seconds_per_farad(rail, peak)
    if not isfinite(duration) or duration <= 0:
        raise CalculationError("Unable to resolve the discharge rate.")
    upper = nextafter(target_s / duration, inf)
    if not isfinite(upper) or upper <= 0:
        raise CalculationError("Capacitance is outside numerical range.")

    def feasible(cap: float) -> Result | None:
        result = estimate(rail, cap, target_s, phase)
        if result.time_s >= target_s and result.load_v >= rail.cutoff_v:
            return result
        return None

    best = feasible(upper)
    if not best:
        upper *= 1 + 1e-12
        best = feasible(upper)
    if not best:
        raise CalculationError("Could not verify a feasible upper bound.")

    if constant_current(rail) is None:
        lower = 0.0
        for _ in range(128):
            if upper - lower <= upper * 1e-9:
                break
            middle = lower + (upper - lower) / 2
            result = feasible(middle)
            if result:
                upper, best = middle, result
            else:
                lower = middle
        else:
            raise CalculationError("Sizing did not converge within numerical limits.")
    return replace(best, status=Status.SIZED)
