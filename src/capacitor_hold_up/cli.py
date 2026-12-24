"""Console entry point for the calculator."""

import argparse
import json
import sys
from dataclasses import asdict

from . import VERSION
from .model import Phase, Result, Status
from .sizing import size
from .solver import estimate
from .units import FIELDS, INFEASIBLE, STATUS_TEXT, circuit, headline, parse, quantity


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="capacitor-hold-up",
        description="Open the interactive calculator, or run a single calculation.",
        allow_abbrev=False,
    )
    root.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    commands = root.add_subparsers(dest="mode")
    for mode, description in (
        ("estimate", "Estimate time to brownout"),
        ("size", "Find the minimum capacitance for a target time"),
    ):
        sub = commands.add_parser(
            mode, help=description, description=description, allow_abbrev=False
        )
        sizing = mode == "size"
        required = {"start_v", "cutoff_v", "base_ma", "target_ms" if sizing else "cap_uf"}
        excluded = {"cap_uf", "max_time_s"} if sizing else {"target_ms"}
        for key, field in FIELDS.items():
            if key in excluded:
                continue
            default = field.example if key in ("esr_ohm", "max_time_s") else None
            unit = field.unit.replace("µ", "u").replace("Ω", "ohm")
            help_text = f"{field.label} [{unit}]"
            if key == "pulse_ma":
                help_text += " (total during pulse)"
            if default:
                help_text += f" (default {default})"
            sub.add_argument(
                "--" + key.replace("_", "-"),
                required=key in required,
                default=default,
                help=help_text,
                metavar="VALUE",
            )
        default_phase = Phase.WORST if sizing else Phase.CONFIGURED
        sub.add_argument(
            "--phase",
            choices=list(Phase),
            default=default_phase,
            help=f"Pulse alignment (default {default_phase})",
        )
        sub.add_argument("--json", action="store_true", help="Write one JSON report in SI units")
    return root


def _print_result(result: Result, sizing: bool, phase: Phase) -> None:
    label, value = headline(result, sizing)
    lines = [f"{label}: {value}", f"Status: {STATUS_TEXT[result.status]}"]
    if result.status == Status.INFEASIBLE:
        lines.append(INFEASIBLE)
    else:
        if sizing:
            lines.append(f"Target time: {quantity(result.time_s, 's')}")
        lines += [
            f"Capacitor voltage: {quantity(result.capacitor_v, 'V')}",
            f"Load voltage: {quantity(result.load_v, 'V')}",
        ]
        if result.offset_s is not None:
            lines.append(f"Phase: {phase} (offset {quantity(result.offset_s, 's')})")
    print("\n".join(lines).replace("µ", "u"))


def main() -> int:
    root = parser()
    args = root.parse_args()
    if not args.mode:
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            root.error("An interactive terminal is required. Use estimate or size with --help.")
        from .tui.app import Calculator

        Calculator().run()
        return 0

    texts = {k: v for k, v in vars(args).items() if k in FIELDS and v is not None}
    pulse = {"pulse_ma", "width_ms", "period_ms"}
    if (pulse | {"offset_ms"}) & texts.keys() and not pulse <= texts.keys():
        root.error("Pulses require --pulse-ma, --width-ms and --period-ms together.")
    phase = Phase(args.phase)
    if "offset_ms" in texts and phase == Phase.WORST:
        root.error("Use --phase configured to specify --offset-ms.")
    values = {}
    for key, text in texts.items():
        try:
            values[key] = parse(key, text)
        except ValueError as exc:
            root.error(f"--{key.replace('_', '-')}: {exc}")
    sizing = args.mode == "size"
    try:
        rail = circuit(values)
        if sizing:
            result = size(rail, values["target_ms"], phase)
        else:
            result = estimate(rail, values["cap_uf"], values["max_time_s"], phase)
    except ValueError as exc:
        root.error(str(exc))
    except ArithmeticError as exc:
        print(f"Calculation failed: {exc}", file=sys.stderr)
        return 1
    if args.json:
        inputs = asdict(rail) | {"phase": phase}
        if sizing:
            inputs["target_s"] = values["target_ms"]
        else:
            inputs.update(cap_f=values["cap_uf"], limit_s=values["max_time_s"])
        report = {"mode": args.mode, "inputs": inputs, **asdict(result)}
        if result.status == Status.INFEASIBLE:
            report["message"] = INFEASIBLE
        print(json.dumps(report, allow_nan=False))
    else:
        _print_result(result, sizing, phase)
    return int(result.status == Status.INFEASIBLE)
