"""Verify inverse solutions against independent values and the forward calculation."""

from math import log

import pytest

from capacitor_hold_up.model import Circuit, Phase, Pulse, Status
from capacitor_hold_up.sizing import size
from capacitor_hold_up.solver import estimate


@pytest.mark.parametrize(
    ("rail", "seconds", "expected"),
    [
        (Circuit(3.3, 2.6, 0.01), 0.07, 0.001),
        (Circuit(4, 3, 0, bleeder_ohm=2), 1, 1 / (2 * log(4 / 3))),
        (Circuit(6, 3, 0.5, esr_ohm=1, bleeder_ohm=3), 4 * log(7.5 / 6), 1),
        (Circuit(4, 3, 0.01, esr_ohm=0.5, pulse=Pulse(0.1, 0.002, 0.01)), 0.011, 400e-6),
    ],
)
def test_known_minimum(rail, seconds, expected):
    result = size(rail, seconds)
    assert result.status == Status.SIZED
    assert result.cap_f == pytest.approx(expected, rel=1e-6)
    assert result.load_v == pytest.approx(rail.cutoff_v)


@pytest.mark.parametrize("phase", list(Phase))
def test_pulsed_sizing_is_tight_and_sustainable(phase):
    rail = Circuit(3.3, 2.6, 0.01, 0.5, 150, Pulse(0.1, 0.002, 0.01, 0.005))
    target = 0.021
    result = size(rail, target, phase)
    assert result.status == Status.SIZED
    assert (result.cap_f == size(rail, target, Phase.WORST).cap_f) == (phase == Phase.WORST)
    assert estimate(rail, result.cap_f, target, phase).time_s >= target
    assert estimate(rail, result.cap_f * 0.999999, target, phase).time_s < target
    assert result.load_v >= rail.cutoff_v


def test_unsatisfiable_and_unloaded_targets():
    rail = Circuit(4, 3, 0, esr_ohm=1, pulse=Pulse(2, 0.1, 1, 0.5))
    assert size(rail, 0.25).status == Status.INFEASIBLE
    assert size(rail, 0.25, Phase.CONFIGURED).status == Status.NO_DISCHARGE
    assert size(rail, 0.5, Phase.CONFIGURED).status == Status.INFEASIBLE
    assert size(Circuit(4, 3, 0), 1).cap_f == 0
    with pytest.raises(ValueError, match="Target"):
        size(rail, 0)
