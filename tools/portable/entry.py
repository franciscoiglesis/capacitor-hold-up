"""Standalone launcher. The Python installation keeps its original entry point."""

import asyncio
import os
import shutil
import subprocess
import sys
from pathlib import Path

from capacitor_hold_up.cli import main, parser


def launch_terminal() -> bool:
    """Handle Linux desktop launches with both input and output attached to /dev/null."""
    if not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        return False
    if os.getenv("CAPACITOR_HOLD_UP_TERMINAL") or os.getenv("CI"):
        return False
    null = os.stat(os.devnull)
    if any(not os.path.samestat(os.fstat(fd), null) for fd in (0, 1)):
        return False

    env = os.environ.copy()
    env["CAPACITOR_HOLD_UP_TERMINAL"] = "1"
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    # Let the terminal load its own libraries after the first bootloader exits.
    env.pop("LD_LIBRARY_PATH", None)
    if "LD_LIBRARY_PATH_ORIG" in env:
        env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG")
    for name, flag in (
        ("xdg-terminal-exec", "--"),
        ("x-terminal-emulator", "-e"),
        ("gnome-terminal", "--"),
        ("konsole", "-e"),
        ("xterm", "-e"),
    ):
        terminal = shutil.which(name)
        if terminal:
            try:
                subprocess.Popen([terminal, flag, sys.executable], env=env, start_new_session=True)
                return True
            except OSError:
                continue
    return False


async def check_terminal() -> None:
    """Exercise the frozen widgets, styles and example calculations offline."""
    from textual.widgets import Static

    from capacitor_hold_up.tui.app import Calculator

    app = Calculator()
    async with app.run_test(size=(80, 24)) as pilot:

        def check(selector: str, expected: str) -> None:
            if expected not in str(app.screen.query_one(selector, Static).content):
                raise RuntimeError(f"Expected {expected} in {selector}")

        check("#value", "70 ms")
        await pilot.press("f3", "v", "3", "enter")
        check("#cursor-values", "30 ms")
        await pilot.press("t", "3", "5", "enter")
        check("#cursor-values", "2.95 V")
        await pilot.press("escape", "f2", "f5")
        check("#value", "1.42857143 mF")
    print("Calculator self-test passed.")


def run() -> int:
    args = sys.argv[1:]
    if args == ["--licenses"]:
        sys.stdout.buffer.write(Path(__file__).with_name("LICENSES.txt").read_bytes())
        return 0
    if args == ["--self-test"]:
        asyncio.run(check_terminal())
        return 0
    if args in (["-h"], ["--help"]):
        root = parser()
        root.add_argument("--licenses", action="store_true", help="Print bundled license notices.")
        root.add_argument("--self-test", action="store_true", help="Check the calculator offline.")
        root.print_help()
        return 0
    if sys.platform == "linux" and not args and launch_terminal():
        return 0
    return main()


if __name__ == "__main__":
    raise SystemExit(run())
