# SPDX-License-Identifier: AGPL-3.0-only
"""What the Dashboard shows about the Pi itself: uptime, CPU temperature and load, memory, whether the
clock is set from the internet, the network it is on, undervoltage, and the updates waiting. Each value
is None (or a safe default) where the OS can't say, so the Dashboard also works on a developer's computer."""

import logging
import os

from mirrordash_core.config import get_core_version
from mirrordash_core.host import run_command

logger = logging.getLogger("mirrordash.core.dashboard")


def get_uptime_seconds() -> float:
    try:
        with open("/proc/uptime") as f:
            return float(f.readline().split()[0])
    except Exception:
        return 0.0


def get_cpu_temperature() -> float | None:
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return round(int(f.read().strip()) / 1000.0, 1)
    except Exception:
        return None


def get_cpu_load() -> float | None:
    """CPU load in percent of all cores, None where the OS has no load average."""
    # ponytail: the 1-minute load average, not an instantaneous %; it also counts processes waiting
    # on I/O. Upgrade path: the /proc/stat busy/idle delta between two dashboard polls.
    try:
        return round(min(os.getloadavg()[0] / (os.cpu_count() or 1) * 100, 100.0), 1)
    except OSError:
        return None


def get_uptime_string() -> str:
    uptime_sec = get_uptime_seconds()
    if uptime_sec == 0.0:
        return "N/A (Dev Mode)"
    
    days = int(uptime_sec // 86400)
    hours = int((uptime_sec % 86400) // 3600)
    minutes = int((uptime_sec % 3600) // 60)
    
    parts = []
    if days > 0:
        parts.append(f"{days}d")
    if hours > 0 or days > 0:
        parts.append(f"{hours}h")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def get_ram_usage() -> dict:
    try:
        meminfo = {}
        with open("/proc/meminfo") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    meminfo[parts[0].rstrip(":")] = int(parts[1])
        
        total_kb = meminfo.get("MemTotal", 0)
        free_kb = meminfo.get("MemFree", 0)
        buffers_kb = meminfo.get("Buffers", 0)
        cached_kb = meminfo.get("Cached", 0)
        available_kb = meminfo.get("MemAvailable", free_kb + buffers_kb + cached_kb)
        
        used_kb = total_kb - available_kb
        if total_kb > 0:
            percent_used = round((used_kb / total_kb) * 100, 1)
            return {
                "total_mb": round(total_kb / 1024),
                "used_mb": round(used_kb / 1024),
                "percent_used": percent_used
            }
    except Exception:
        pass
    
    # Fallback / Dev mode
    return {
        "total_mb": 4096,
        "used_mb": 1024,
        "percent_used": 25.0
    }


async def get_ntp_status() -> bool:
    """Whether the clock is set from the internet; True where timedatectl can't say (development machine),
    so no false alarm."""
    exit_code, output, _ = await run_command("timedatectl", "show", "--property=NTPSynchronized", timeout=3)
    return exit_code != 0 or "NTPSynchronized=yes" in output


# The bits of `vcgencmd get_throttled` that are about the power supply: bit 0 "under-voltage now" and bit 16
# "under-voltage since boot". Bits 2 and 18 (throttled) also come from heat, so they say nothing about the supply.
UNDERVOLTAGE_NOW_OR_SINCE_BOOT = 0x10001


async def get_undervoltage_detected() -> bool:
    """Whether the Pi's power supply has dropped too low since it started (the firmware keeps count)."""
    exit_code, output, _ = await run_command("vcgencmd", "get_throttled", timeout=3)
    if exit_code != 0 or "=" not in output:
        return False
    try:
        throttled_bits = int(output.split("=")[1].strip(), 16)  # "throttled=0x50005"
    except ValueError:
        return False
    return bool(throttled_bits & UNDERVOLTAGE_NOW_OR_SINCE_BOOT)


async def check_all_updates() -> dict:
    """MirrorDash's, the modules' and the system's updates, for the dashboard banner. The last check's
    answer (features/updates/known.py), so the banner doesn't ask PyPI and GitHub again."""
    from mirrordash_core.features.modules.service import module_title
    from mirrordash_core.features.updates.known import known_updates
    updates = {
        "core": {"update_available": False, "latest_version": get_core_version(), "current_version": get_core_version()},
        "modules": [],
        "os": {"update_available": False, "version": None},
    }
    known = await known_updates()
    if not isinstance(known["modules"], BaseException):
        updates["modules"] = [module_title(u["package_name"]) for u in known["modules"][0]]
    if isinstance(known["core"], dict):
        updates["core"] = {
            "update_available": known["core"].get("update_available", False),
            "latest_version": known["core"].get("latest_version", ""),
            "current_version": known["core"].get("current_version", "")
        }
    system = known["os"]
    if isinstance(system, dict) and system.get("supported") and system.get("update_available"):
        updates["os"] = {"update_available": True, "version": system["bundle"]["tag"]}
    return updates
