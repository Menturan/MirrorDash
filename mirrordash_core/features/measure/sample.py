# SPDX-License-Identifier: AGPL-3.0-only
"""One look at the mirror: memory, CPU, restarts and open files of its services, and the Pi's free memory
and temperature. Takes no root, and what isn't there (a development machine) is None or left out.

Stdlib only and no mirrordash_core imports: scripts/stress_mirror.py pipes this file over SSH into python3."""

import json
import os
import subprocess
import time
from pathlib import Path

UNITS = {"screen": "screen-kiosk.service", "core": "mirrordash.service",
         "modules": "mirrordash-modules.service", "matter": "mirrordash-matter.service"}
MB = 1048576


def _read(path: Path) -> str | None:
    try:
        return path.read_text()
    except (OSError, UnicodeDecodeError):
        return None


def _fields(text: str | None) -> dict[str, int]:
    """The "name value" lines of memory.stat, cpu.stat and /proc/meminfo ("Name: value kB")."""
    fields = {}
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].isdigit():
            fields[parts[0].rstrip(":")] = int(parts[1])
    return fields


def _number(text: str | None) -> int | None:
    try:
        return int(text.strip())
    except (AttributeError, ValueError):
        return None


def _shown_units() -> dict[str, dict[str, str]]:
    """{"mirrordash.service": {"ActiveState": ..., "NRestarts": ..., "InvocationID": ...}}, one call for all."""
    try:
        output = subprocess.run(["systemctl", "show", *UNITS.values(), "--property=Id,ActiveState,NRestarts,InvocationID"],
                                capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    blocks = [dict(line.split("=", 1) for line in block.splitlines() if "=" in line) for block in output.split("\n\n")]
    return {block["Id"]: block for block in blocks if "Id" in block}


def _open_files(proc: Path, pids: str | None) -> int | None:
    """Open files of all these processes; None when one of them may not be looked into."""
    if pids is None:
        return None
    total = 0
    for pid in pids.split():
        try:
            total += len(os.listdir(proc / pid / "fd"))
        except (FileNotFoundError, ProcessLookupError):
            continue  # ended while being read
        except OSError:
            return None
    return total


def _unit(cgroup: Path, proc: Path, shown: dict[str, str]) -> dict:
    anon = _fields(_read(cgroup / "memory.stat")).get("anon")
    swap = _number(_read(cgroup / "memory.swap.current"))
    usage = _fields(_read(cgroup / "cpu.stat")).get("usage_usec")
    return {"mem": None if anon is None or swap is None else round((anon + swap) / MB, 1),
            "cpu": None if usage is None else round(usage / 1_000_000, 1),
            "restarts": _number(shown.get("NRestarts")),
            "run": shown.get("InvocationID") or None,
            "fds": _open_files(proc, _read(cgroup / "cgroup.procs"))}


def take(root: Path | str = "/") -> dict:
    """The sample. root is where /proc and /sys are looked for (tests)."""
    root = Path(root)
    proc = root / "proc"
    shown = _shown_units()
    meminfo = _fields(_read(proc / "meminfo"))  # kB
    temp = _number(_read(root / "sys/class/thermal/thermal_zone0/temp"))
    boot = _read(proc / "sys/kernel/random/boot_id")
    swap = None
    if "SwapTotal" in meminfo and "SwapFree" in meminfo:
        swap = round((meminfo["SwapTotal"] - meminfo["SwapFree"]) / 1024)
    return {"t": int(time.time()),
            "boot": boot.strip() if boot else None,
            "units": {name: _unit(root / "sys/fs/cgroup/system.slice" / unit, proc, shown[unit])
                      for name, unit in UNITS.items() if shown.get(unit, {}).get("ActiveState") == "active"},
            "available": round(meminfo["MemAvailable"] / 1024) if "MemAvailable" in meminfo else None,
            "swap": swap,
            "cma_free": round(meminfo["CmaFree"] / 1024) if "CmaFree" in meminfo else None,
            "temp": None if temp is None else round(temp / 1000, 1)}


if __name__ == "__main__":
    print(json.dumps(take()))
