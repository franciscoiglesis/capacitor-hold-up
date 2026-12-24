"""Independent reference cases for the electrical model."""

from math import exp, log

import pytest

from capacitor_hold_up.model import Circuit, Phase, Pulse, Status
from capacitor_hold_up.solver import estimate


def test_constant_load_and_closed_horizon():
    rail = Circuit(3.3, 2.6, 0.01)
    hit = estimate(rail, 0.001)
    assert hit.status == Status.BROWNOUT
    assert hit.time_s == pytest.approx(0.07)
    assert hit.load_v == pytest.approx(2.6)
    assert estimate(Circuit(4, 3, 1), 1, 1).status == Status.BROWNOUT
    assert estimate(Circuit(4, 3, 0), 1).status == Status.NO_DISCHARGE
    assert estimate(Circuit(2, 3, 0), 1).time_s == 0


@pytest.mark.parametrize(
    ("rail", "expected_s", "expected_cap_v", "expected_load_v"),
    [
        (Circuit(4, 3, 0, bleeder_ohm=1), log(4 / 3), 3, 3),
        (Circuit(4, 3, 2, esr_ohm=0.6), 0, 4, 2.8),
        (Circuit(4, 3, 0, esr_ohm=1, bleeder_ohm=3), 0, 4, 3),
        (Circuit(6, 3, 0.5, esr_ohm=1, bleeder_ohm=3), 4 * log(7.5 / 6), 4.5, 3),
        (Circuit(4, 3, 1, bleeder_ohm=1e17), 1, 3, 3),
    ],
)
def test_equivalent_circuit(rail, expected_s, expected_cap_v, expected_load_v):
    result = estimate(rail, 1)
    assert result.status == Status.BROWNOUT
    assert result.time_s == pytest.approx(expected_s)
    assert result.capacitor_v == pytest.approx(expected_cap_v)
    assert result.load_v == pytest.approx(expected_load_v)


@pytest.mark.parametrize(
    "invalid",
    [
        lambda: Circuit(float("nan"), 2, 1),
        lambda: Circuit(3, 2, -1),
        lambda: Circuit(3, 2, 1, bleeder_ohm=0),
        lambda: Circuit(3, 2, 1, esr_ohm=-1),
        lambda: Pulse(1, 0, 1),
        lambda: Pulse(1, 2, 1),
        lambda: Pulse(1, 1, 2, 2),
        lambda: estimate(Circuit(3, 2, 1), 0),
        lambda: estimate(Circuit(3, 2, 1), 1, float("inf")),
    ],
)
def test_reject_invalid_inputs(invalid):
    with pytest.raises(ValueError, match="must"):
        invalid()


@pytest.mark.parametrize(
    ("pulse", "limit", "status", "time", "voltage"),
    [
        (Pulse(2, 1, 2), 0.25, Status.HORIZON, 0.25, 3.5),
        (Pulse(0.5, 1, 2), 0.25, Status.HORIZON, 0.25, 3.875),
        (Pulse(2, 0.1, 0.3, 0.2), 2, Status.BROWNOUT, 0.8, 3),
        (Pulse(2, 0.4, 1, 0.8), 0.25, Status.HORIZON, 0.25, 3.55),
        (Pulse(2, 0.1, 0.1), 1, Status.BROWNOUT, 0.5, 3),
    ],
)
def test_pulse_boundaries(pulse, limit, status, time, voltage):
    result = estimate(Circuit(4, 3, 1, pulse=pulse), 1, limit)
    assert result.status == status
    assert result.time_s == pytest.approx(time)
    assert result.capacitor_v == pytest.approx(voltage)


def test_esr_step_at_horizon_and_many_cycles():
    rail = Circuit(4, 3, 0.1, esr_ohm=0.5, pulse=Pulse(2, 0.2, 1, 0.5))
    result = estimate(rail, 1, 0.5)
    assert result.status == Status.BROWNOUT
    assert result.time_s == 0.5
    assert result.capacitor_v == pytest.approx(3.95)
    assert result.load_v == pytest.approx(2.95)
    fast = Circuit(4, 3, 0, pulse=Pulse(0.002, 5e-10, 1e-9))
    assert estimate(fast, 1, 1200).time_s == pytest.approx(1000, abs=1e-9)


def test_worst_case_can_start_during_a_pulse():
    rail = Circuit(4, 3, 0.01, esr_ohm=0.5, pulse=Pulse(0.1, 0.002, 0.01))
    # 3 ms at 100 mA, 8 ms at 10 mA. A pulse ends at t = 11 ms.
    result = estimate(rail, 400e-6, 0.02, Phase.WORST)
    assert result.status == Status.BROWNOUT
    assert result.time_s == pytest.approx(0.011)
    assert result.offset_s == pytest.approx(0.009)
    assert result.load_v == pytest.approx(3)


def test_worst_cutoff_at_a_cycle_boundary_is_independent_of_the_time_limit():
    # A zero base reaches cutoff before the final idle interval.
    for base, width, period, cap, seconds in (
        (0.01, 0.001, 0.01, 0.01, 0.9),
        (0, 0.005, 0.01, 0.01, 0.985),
        (0, 0.003, 0.02, 0.002, 0.643),
    ):
        rail = Circuit(4, 3, base, esr_ohm=0.5, pulse=Pulse(0.02, width, period))
        assert estimate(rail, cap, seconds - 1e-6, Phase.WORST).status == Status.HORIZON
        for limit in (seconds, 120):
            result = estimate(rail, cap, limit, Phase.WORST)
            assert result.status == Status.BROWNOUT
            assert result.time_s == pytest.approx(seconds)
            assert result.load_v == pytest.approx(3)


@pytest.mark.parametrize(("base", "pulse"), [(0.1, 0.5), (0.5, 0.1)])
def test_worst_phase_against_enumeration(base, pulse):
    rail = Circuit(5, 2, base, esr_ohm=1, bleeder_ohm=10, pulse=Pulse(pulse, 0.003, 0.007))
    for duration in (1, 4, 7, 10, 15, 33):
        voltages = []
        for offset in range(7):
            v = 5
            for ms in range(duration):
                current = pulse if (ms - offset) % 7 < 3 else base
                v = (v + 10 * current) * exp(-0.001 / (11 * 0.01)) - 10 * current
            voltages.append((v - current) / 1.1)
        result = estimate(rail, 0.01, duration / 1000, Phase.WORST)
        assert result.status == Status.HORIZON
        assert result.load_v == pytest.approx(min(voltages))
        assert voltages[round(result.offset_s * 1000)] == pytest.approx(min(voltages))


def test_trace_queries_use_exact_times_and_preserve_limits():
    from capacitor_hold_up.trace import Trace

    rail = Circuit(3.3, 2.6, 0.01)
    trace = Trace(rail, estimate(rail, 0.001))
    assert trace.first_at_or_below(3.4) == trace.at(0)
    assert trace.first_at_or_below(3.4, capacitor=True) == trace.at(0)
    for ms, voltage in [(0, 3.3), (17.5, 3.125), (30, 3), (35, 2.95), (52.5, 2.775), (70, 2.6)]:
        assert trace.at(ms / 1000).load_v == pytest.approx(voltage)
        assert trace.first_at_or_below(voltage).time_s == pytest.approx(ms / 1000)
    assert trace.first_at_or_below(2.5) is None
    with pytest.raises(ValueError, match="outside"):
        trace.at(0.071)

    # Pure bleeder, tau = 4 s, load voltage starts at 6 V.
    rail = Circuit(8, 2, 0, esr_ohm=1, bleeder_ohm=3)
    trace = Trace(rail, estimate(rail, 1))
    half = 4 * log(2)
    assert trace.at(half).load_v == pytest.approx(3)
    assert trace.first_at_or_below(4, capacitor=True).time_s == pytest.approx(half)
    assert trace.first_at_or_below(3).time_s == pytest.approx(half)

    # A waveform with identical current levels needs no period arithmetic.
    rail = Circuit(4, 3, 1, pulse=Pulse(1, 1e-18, 2e-18))
    trace = Trace(rail, estimate(rail, 1))
    assert trace.at(0.5).state == "Steady"
    assert trace.first_at_or_below(3.5).time_s == pytest.approx(0.5)
    rail = Circuit(4, 3, 0.1, pulse=Pulse(1, 0.01, 0.01, 0.002))
    trace = Trace(rail, estimate(rail, 1))
    assert trace.at(0.2).current_a == 1
    assert trace.first_at_or_below(3.5).time_s == pytest.approx(0.5)


def test_trace_reports_first_crossing_and_both_sides_of_esr_step():
    from capacitor_hold_up.trace import Trace

    rail = Circuit(3.3, 2.6, 0.01, 1, pulse=Pulse(0.12, 0.005, 0.05))
    trace = Trace(rail, estimate(rail, 0.0047))
    # The load rises back above 3.1 V after the first pulse.
    assert trace.first_at_or_below(3.1).time_s == pytest.approx(0.0047 * 0.08 / 0.12)
    assert trace.at(0.005).state == "Base"
    assert trace.at(0.005).load_v > 3.1
    hit = trace.first_at_or_below(3)
    assert hit.time_s == pytest.approx(0.05)
    assert hit.current_a == 0.12 and hit.state == "Pulse"
    assert hit.step == pytest.approx((3.06659574468, 2.95659574468))
    assert hit.load_v == pytest.approx(hit.step[1])
    assert trace.first_at_or_below(3, capacitor=True).time_s == pytest.approx(0.053)
    assert trace.at(0.15).load_v == pytest.approx(trace.result.load_v)

    # Cutoff at the very end of a pulse belongs to the outgoing interval.
    rail = Circuit(4, 3, 0, pulse=Pulse(1, 0.1, 1))
    trace = Trace(rail, estimate(rail, 0.1))
    assert trace.at(0.1).state == "Pulse"

    # The solver's 30 ms + 5 ms can round just below the final switch.
    rail = Circuit(3.3, 2.6, 0.01, 1, pulse=Pulse(0.12, 0.005, 0.01, 0.005))
    trace = Trace(rail, estimate(rail, 0.0034))
    assert trace.first_at_or_below(2.6) == trace.at(0.035)


def test_trace_keeps_the_worst_case_phase_for_all_queries():
    from capacitor_hold_up.sizing import size
    from capacitor_hold_up.trace import Trace

    rail = Circuit(4, 3, 0.01, 0.5, pulse=Pulse(0.1, 0.002, 0.01, 0.005))
    result = size(rail, 0.011)
    trace = Trace(rail, result)
    assert result.offset_s == pytest.approx(0.009)
    assert trace.at(0).state == "Pulse"
    assert trace.first_at_or_below(3.5).time_s == pytest.approx(0.009)
    assert trace.at(0.011).load_v == pytest.approx(result.load_v)
    assert rail.pulse.offset_s == 0.005

    # Complete cycles end on the high-current side of the final ESR step.
    rail = Circuit(4, 3, 0.01, 0.5, pulse=Pulse(0.1, 0.001, 0.01))
    for cap, time in [(0.002, 0.1), (0.01, 0.5)]:
        trace = Trace(rail, estimate(rail, cap, phase=Phase.WORST))
        for point in (trace.at(time), trace.first_at_or_below(3)):
            assert point.time_s == pytest.approx(time)
            assert point.state == "Pulse" and point.current_a == 0.1
            assert point.step == pytest.approx((3, 3.045))
            expected = rail.load_voltage(point.capacitor_v, point.current_a)
            assert point.load_v == pytest.approx(expected)
