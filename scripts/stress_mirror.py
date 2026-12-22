#!/usr/bin/env python3
"""Stress test a mirror over SSH: repeat the screen off and on (and reload its page) and look for growth.

    python3 scripts/stress_mirror.py                    # mirrordash.local, both scenarios, 10 cycles each
    python3 scripts/stress_mirror.py --only screen --cycles 30

Needs root on the mirror (RELEASING.md, "Root on your own mirror") and the dev venv (.venv).
Exit code 0: passed, 1: a fault, 2: it couldn't be done.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV_PYTHON = ROOT / ".venv" / "bin" / "python"
if __name__ == "__main__" and sys.prefix == sys.base_prefix and VENV_PYTHON.exists():  # not in a venv yet
    os.execv(VENV_PYTHON, [str(VENV_PYTHON), *sys.argv])
sys.path.insert(0, str(ROOT))
from mirrordash_core.features.measure.analysis import trend  # noqa: E402

SAMPLE_SOURCE = ROOT / "mirrordash_core" / "features" / "measure" / "sample.py"
STRESS_DIR = ROOT / "build_workspace" / "stress"
SCENARIOS = ("screen", "reload")
MIN_CYCLES = 8      # trend() needs a few samples after the warm-up
WARM_UP = 2         # cycles that don't count: caches fill
LIMIT_MB = 15       # a unit rising more than this is a fault (a sound 0.25.1 on a Pi 3: at most 4)
FDS_A_CYCLE = 0.5   # open files more for each cycle: they don't come and go like memory, one each time is a leak
# WebKit keeps one more /dev/dri/card0 open each time the screen goes off and on, and does no harm (MEASUREMENTS.md, "The
# stress test"): said, not a fault. Take KNOWN_FDS away when WebKit removes its unused display links.
KNOWN_FDS = 1.5     # open files a cycle, only the screen's own and only when it goes off and on
WORSE_SHARE = 0.6   # this much above the version before is a fault: the same screen has 95 MB fresh, 138 MB after hours
SLOWER_WAKE = 2     # seconds: a wake takes about half a second, where doubling is only noise
SETTLE = 5          # seconds after the screen changed, before the sample
RELOAD_SETTLE = 12  # seconds: a Pi 3 takes a while to load the page again
WATCHED = ("screen", "core", "modules")  # a new run of one of them during the test is a fault

# Runs on the mirror as pi (python3 -B -, the action as its argument): the app's own requests, on its loopback.
# The local token is read and used there only: the reload is the call the OS makes after a Wi-Fi change, which
# the crash guard doesn't count (a restarted screen service it would).
REMOTE = """
import json, sys, time, urllib.request
from pathlib import Path

def call(path, body=None, headers={}):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request("http://127.0.0.1:8000" + path, data, {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(request, timeout=10) as answer:
        return json.load(answer)

def is_on(health):
    return health["screen_seen_seconds_ago"] is not None  # null while the screen is off

action = sys.argv[1]
if action == "health":
    health = call("/health")
    print(json.dumps({"ok": health["status"] == "ok", "on": is_on(health)}))
elif action == "reload":
    token = Path("/storage/mirrordash/data/local-token").read_text().strip()
    call("/api/wifi/changed", {}, {"X-MirrorDash-Local": token})
    print("{}")
else:
    started = time.monotonic()
    call("/admin/screen", {"state": action, **({"timeout_minutes": 10} if action == "on" else {})})
    while is_on(call("/health")) != (action == "on"):
        if time.monotonic() - started > 60:
            sys.exit(f"the screen didn't go {action} within 60 seconds")
        time.sleep(0.25)
    print(json.dumps({"seconds": round(time.monotonic() - started, 1)}))
"""


class Couldnt(Exception):
    """The test couldn't be done (no SSH, the mirror didn't answer)."""


class Mirror:
    def __init__(self, host: str, key: str, control_dir: str):
        self.ssh = ["ssh", "-i", os.path.expanduser(key), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
                    "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15", "-o", "ControlMaster=auto",
                    "-o", f"ControlPath={control_dir}/ssh", "-o", "ControlPersist=120", f"root@{host}"]

    def run(self, command: str, source: str = "") -> str:
        try:
            result = subprocess.run([*self.ssh, command], input=source, capture_output=True, text=True, timeout=120)
        except (subprocess.TimeoutExpired, OSError) as e:
            raise Couldnt(f"ssh: {e}") from e
        if result.returncode != 0:
            raise Couldnt((result.stderr.strip() or f"`{command}` failed").splitlines()[-1])
        return result.stdout

    def close(self) -> None:
        subprocess.run([*self.ssh[:-1], "-O", "exit", self.ssh[-1]], capture_output=True)

    def act(self, action: str) -> dict:
        return json.loads(self.run(f"cd / && sudo -u pi python3 -I -B - {action}", REMOTE))

    def sample(self) -> dict:
        sample = json.loads(self.run("python3 -B -", SAMPLE_SOURCE.read_text()))
        try:
            sample["health"] = self.act("health")["ok"]
        except Couldnt:
            sample["health"] = False
        return sample

    def versions(self) -> tuple[str, str]:
        app = self.run("cd / && sudo -u pi /home/pi/mirrordash/.venv/bin/python -B -c "
                       "'import importlib.metadata as m; print(m.version(\"mirrordash\"))'").strip()
        return app, self.run("cat /etc/mirrordash-os-build 2>/dev/null || echo dev").strip() or "dev"


def level(samples: list[dict], scenario: str, unit: str) -> float | None:
    """A unit's usual memory in a scenario, after the warm-up."""
    values = [s["units"][unit]["mem"] for s in samples if s["scenario"] == scenario and s["cycle"] > WARM_UP
              and s["units"].get(unit, {}).get("mem") is not None]
    return statistics.median(values) if values else None


def before(app: str, os_build: str) -> dict | None:
    """The newest saved result of another version, to compare with."""
    results = [json.loads(path.read_text()) for path in STRESS_DIR.glob("*.json")]
    return max((r for r in results if (r["app"], r["os"]) != (app, os_build)), key=lambda r: r["finished"], default=None)


def fds_a_cycle(samples: list[dict], scenario: str, unit: str) -> float:
    """How many more files a unit has open after each cycle, after the warm-up."""
    values = [s["units"][unit]["fds"] for s in samples if s["scenario"] == scenario and s["cycle"] > WARM_UP
              and s["units"].get(unit, {}).get("fds") is not None]
    return trend(values) / (len(values) - 1) if len(values) > 1 else 0.0


def known(samples: list[dict]) -> str | None:
    """The leak we know of and live with, when it shows."""
    rise = fds_a_cycle(samples, "screen", "screen")
    if FDS_A_CYCLE < rise <= KNOWN_FDS:
        return f"the screen keeps about {rise:.1f} more files open each time it goes off and on (WebKit's display links)"
    return None


def verdict(samples: list[dict], earlier: dict | None = None) -> list[str]:
    """The faults in a test's samples. Each sample has its "scenario" and "cycle" (0: the baseline).
    earlier: another version's result; clearly more memory than it had is a fault too."""
    faults = []
    for scenario in SCENARIOS:
        rows = [s for s in samples if s["scenario"] == scenario]
        if not rows:
            continue
        if not all(s["health"] for s in rows):
            faults.append(f"{scenario}: the app's /health wasn't ok")
        for unit in WATCHED:
            runs = {s["units"].get(unit, {}).get("run") for s in rows}
            if len(runs) > 1:
                faults.append(f"{scenario}: {unit} restarted (or stopped) during the test")
        counted = [s for s in rows if s["cycle"] > WARM_UP]
        for unit in sorted({u for s in counted for u in s["units"]}):
            values = [s["units"][unit]["mem"] for s in counted if s["units"].get(unit, {}).get("mem") is not None]
            if (rise := trend(values)) > LIMIT_MB:
                faults.append(f"{scenario}: {unit} grew by {rise:.0f} MB of memory in {len(values)} cycles")
            files = fds_a_cycle(samples, scenario, unit)
            if files > (KNOWN_FDS if (scenario, unit) == ("screen", "screen") else FDS_A_CYCLE):
                faults.append(f"{scenario}: {unit} keeps {files:.1f} more files open after each cycle")
            now, old = level(samples, scenario, unit), level(earlier["samples"], scenario, unit) if earlier else None
            if now and old and now > (1 + WORSE_SHARE) * old:
                faults.append(f"{scenario}: {unit} uses {now:.0f} MB, against {old:.0f} MB with {earlier['app']} (OS {earlier['os']})")
        wakes = [s["wake"] for s in rows if s.get("wake") is not None]
        if len(wakes) >= 6:
            first, last = statistics.median(wakes[:3]), statistics.median(wakes[-3:])
            if last > 2 * first and last - first > SLOWER_WAKE:
                faults.append(f"{scenario}: the screen takes longer to wake, {first:.1f} s at first and {last:.1f} s at the end")
    return faults


def table_line(sample: dict) -> str:
    units = "  ".join(f"{name} {u['mem']:.0f} MB/{u['fds'] if u['fds'] is not None else '?'} fds"
                      for name, u in sample["units"].items() if u.get("mem") is not None)
    wake = f"  wake {sample['wake']:.1f} s" if sample.get("wake") is not None else ""
    return (f"  {sample['scenario']:6} {sample['cycle']:3}  {units}  available {sample['available']}  "
            f"swap {sample['swap']}  cma {sample['cma_free']}{wake}")


def run_scenario(mirror: Mirror, scenario: str, cycles: int, samples: list[dict]) -> None:
    print(f"\n{scenario}: a baseline and {cycles} cycles (the first {WARM_UP} are warm-up)")
    mirror.act("on")
    time.sleep(SETTLE)
    for cycle in range(cycles + 1):
        extra = {"scenario": scenario, "cycle": cycle}
        if cycle and scenario == "screen":
            mirror.act("off")
            time.sleep(SETTLE)
            extra["wake"] = mirror.act("on")["seconds"]
            time.sleep(SETTLE)
        elif cycle:
            mirror.act("on")  # again: a wake runs out, and a page on a dark screen draws nothing
            mirror.act("reload")
            time.sleep(RELOAD_SETTLE)
        samples.append({**mirror.sample(), **extra})
        print(table_line(samples[-1]), flush=True)


def test(mirror: Mirror, scenarios: tuple[str, ...], cycles: int) -> int:
    """The whole test against a mirror; returns the exit code. The screen is left as it was, on or off."""
    samples: list[dict] = []
    try:
        app, os_build = mirror.versions()
        was_on = mirror.act("health")["on"]
    except (Couldnt, ValueError) as e:
        print(f"Couldn't test: {e}")
        return 2
    print(f"MirrorDash {app}, OS {os_build}")
    stopped = ""
    try:
        for scenario in scenarios:
            run_scenario(mirror, scenario, cycles, samples)
    except (Couldnt, ValueError) as e:
        stopped = str(e)
        try:  # did it stop because something on the mirror broke?
            samples.append({**mirror.sample(), "scenario": samples[-1]["scenario"], "cycle": samples[-1]["cycle"] + 1})
        except (Couldnt, ValueError, IndexError):
            pass
    except KeyboardInterrupt:
        print("\nStopped.")
        return 2
    finally:
        try:
            mirror.act("on" if was_on else "off")
        except (Couldnt, ValueError) as e:
            print(f"Couldn't turn the screen {'on' if was_on else 'off'} again: {e}")

    faults = verdict(samples, before(app, os_build))
    if stopped:
        print(f"\nStopped before the end: {stopped}")
        if not faults:
            return 2
        faults.append(f"the test stopped before the end: {stopped}")
    STRESS_DIR.mkdir(parents=True, exist_ok=True)
    path = STRESS_DIR / (re.sub(r"[^\w.+-]", "-", f"{app}_{os_build}") + ".json")
    path.write_text(json.dumps({"app": app, "os": os_build, "finished": datetime.now().astimezone().isoformat(),
                                "scenarios": scenarios, "cycles": cycles, "faults": faults, "samples": samples}, indent=1))
    if note := known(samples):
        print(f"\nKnown, not a fault: {note}")
    print("\n" + ("Faults:\n" + "\n".join(f"  {f}" for f in faults) if faults else "Passed.") + f"\nSaved in {path}")
    return 1 if faults else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stress test a mirror over SSH and look for growth.")
    parser.add_argument("--host", default="mirrordash.local")
    parser.add_argument("--key", default="~/.ssh/mirrordash_debug")
    parser.add_argument("--cycles", type=int, default=10)
    parser.add_argument("--only", choices=SCENARIOS)
    args = parser.parse_args(argv)
    if args.cycles < MIN_CYCLES:
        parser.error(f"--cycles must be at least {MIN_CYCLES}")
    with tempfile.TemporaryDirectory() as control_dir:
        mirror = Mirror(args.host, args.key, control_dir)
        try:
            return test(mirror, (args.only,) if args.only else SCENARIOS, args.cycles)
        finally:
            mirror.close()


if __name__ == "__main__":
    sys.exit(main())
