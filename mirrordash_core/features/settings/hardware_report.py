# SPDX-License-Identifier: AGPL-3.0-only
"""The project's hardware report (a GitHub discussion form) filled in with what the mirror knows: the Pi, its
RAM, the screen, the versions, and a block of facts (power, heat, network) for the free-text field. The owner
sees it on GitHub and sends it, the mirror sends nothing. Never the network's name nor a serial number."""

import re
from pathlib import Path
from urllib.parse import urlencode

from mirrordash_core.config import get_core_version
from mirrordash_core.features.dashboard.telemetry import (
    get_cpu_temperature,
    get_undervoltage_detected,
    get_uptime_string,
)
from mirrordash_core.features.hardware import display
from mirrordash_core.features.wifi.network import get_wifi_info
from mirrordash_core.host import installed_os_build, installed_os_version, run_command

# The form's fields: .github/DISCUSSION_TEMPLATE/hardware-reports.yml in Menturan/MirrorDash. GitHub fills in
# the title and the text fields from the address, not the dropdowns (the Pi, the connection): those the owner picks.
FORM_URL = "https://github.com/Menturan/MirrorDash/discussions/new"
MODEL_FILE = Path("/proc/device-tree/model")
MEMINFO_FILE = Path("/proc/meminfo")
RAM_SIZES_GB = (0.5, 1, 2, 4, 8, 16)
# wlr-randr's Transform, as the admin page names a rotation
ROTATIONS = {"normal": "not rotated", "90": "rotated left", "180": "upside down", "270": "rotated right"}


def read(path: Path) -> str:
    try:
        return path.read_text(errors="replace").strip("\x00\n ")
    except OSError:
        return ""


def ram_size(meminfo: str) -> str:
    """The RAM the Pi is sold with: MemTotal is a little less (the firmware and the GPU keep some)."""
    found = re.search(r"^MemTotal:\s+(\d+)", meminfo, re.MULTILINE)
    if not found:
        return ""
    total_gb = int(found[1]) / 1024 / 1024
    size = next((size for size in RAM_SIZES_GB if total_gb <= size), RAM_SIZES_GB[-1])
    return "512 MB" if size == 0.5 else f"{size} GB"


def screen_info(randr: str) -> dict:
    """The first screen in use, from wlr-randr's output: name (make and model), output, mode and rotation."""
    for block in re.split(r"\n(?=\S)", randr):
        fields = dict(re.findall(r"^\s+(Make|Model|Enabled|Transform): (.*)$", block, re.MULTILINE))
        if fields.get("Enabled") == "yes":
            mode = re.search(r"^\s+(\d+x\d+) px, ([\d.]+) Hz .*current", block, re.MULTILINE)
            return {"name": f"{fields.get('Make', '')} {fields.get('Model', '')}".strip(), "output": block.split()[0],
                    "mode": f"{mode[1]} @ {round(float(mode[2]))} Hz" if mode else "",
                    "rotation": ROTATIONS.get(fields.get("Transform", ""), "")}
    return {}


def details(model: str, ram: str, screen: dict, facts: dict) -> str:
    """The block of facts for the free-text field, a line for each fact the mirror has."""
    lines = [f"Pi: {', '.join(part for part in (model, ram) if part)}" if model else "",
             "Screen: " + ", ".join(part for part in (f"{screen.get('name') or '?'} on {screen['output']}",
                                                      screen.get("mode"), screen.get("rotation")) if part)
             if screen else "", *(f"{key}: {value}" for key, value in facts.items() if value)]
    lines = [line for line in lines if line]
    return "From the mirror (Report your hardware):\n" + "\n".join(f"- {line}" for line in lines) if lines else ""


def form_url(model: str, meminfo: str, randr: str, versions: str, facts: dict) -> str:
    screen, ram = screen_info(randr), ram_size(meminfo)
    block = details(model, ram, screen, facts)
    fields = {"category": "hardware-reports",
              "title": f"[Hardware] {model or 'Raspberry Pi'}, {screen.get('name') or 'screen'}",
              "ram": ram, "screen": screen.get("name"), "version": versions,
              # Room above the block for what the owner writes
              "problems": f"\n\n{block}" if block else ""}
    return f"{FORM_URL}?{urlencode({key: value for key, value in fields.items() if value})}"


async def facts() -> dict:
    try:
        network = await get_wifi_info()
        signal = f", signal {network['signal']} %" if network["type"] == "wifi" else ""
        network = {"wifi": "Wi-Fi", "ethernet": "Ethernet", "hotspot": "setup hotspot"}.get(network["type"], "") + signal
    except Exception:
        network = ""
    temperature = get_cpu_temperature()
    supported = display.brightness_supported  # None: not tried yet
    return {"Brightness control": {True: "yes", False: "no"}.get(supported, ""),
            "Power": "under-voltage since boot" if await get_undervoltage_detected() else "no under-voltage since boot",
            "CPU temperature": f"{temperature:.0f} °C" if temperature is not None else "",
            "Network": network, "Up": get_uptime_string()}


async def report_url() -> str:
    _, randr, _ = await run_command("wlr-randr")
    system = installed_os_version() or (f"build {build}" if (build := installed_os_build()) else "")
    versions = get_core_version() + (f", system {system}" if system else "")
    return form_url(read(MODEL_FILE), read(MEMINFO_FILE), randr, versions, await facts())


if __name__ == "__main__":  # the check: python -m mirrordash_core.features.settings.hardware_report
    from urllib.parse import parse_qs, urlparse
    randr = ('DSI-1 "Unknown"\n  Enabled: no\nHDMI-A-1 "Samsung S24D300 (HDMI-A-1)"\n  Make: Samsung Electric Company\n'
             "  Model: S24D300\n  Serial: H4ZH\n  Modes:\n    1280x720 px, 60.000000 Hz\n"
             "    1920x1080 px, 60.000000 Hz (preferred, current)\n  Transform: 90\n  Enabled: yes\n")
    query = parse_qs(urlparse(form_url("Raspberry Pi 3 Model B Rev 1.2", "MemTotal:  944000 kB\n", randr, "0.21.5",
                                       {"Power": "no under-voltage since boot", "Network": ""})).query)
    assert query["title"] == ["[Hardware] Raspberry Pi 3 Model B Rev 1.2, Samsung Electric Company S24D300"]
    assert query["ram"] == ["1 GB"] and query["screen"] == ["Samsung Electric Company S24D300"]
    assert "H4ZH" not in str(query) and query["version"] == ["0.21.5"]
    assert query["problems"] == ["\n\nFrom the mirror (Report your hardware):\n- Pi: Raspberry Pi 3 Model B Rev 1.2, 1 GB\n"
                                 "- Screen: Samsung Electric Company S24D300 on HDMI-A-1, 1920x1080 @ 60 Hz, rotated left\n"
                                 "- Power: no under-voltage since boot"]
    query = parse_qs(urlparse(form_url("", "MemTotal: 3900000 kB", "", "x", {})).query)
    assert query["ram"] == ["4 GB"] and "screen" not in query and "problems" not in query
    assert query["title"] == ["[Hardware] Raspberry Pi, screen"]
    print("ok")
