# SPDX-License-Identifier: AGPL-3.0-only
"""An optional measuring over days, to find a slow leak before the owner does. On until the time in
config["system"]["measure_until"], set 20 days ahead when switched on (read every round, so switching needs no
restart).

While on, a sample (sample.py) every 5 minutes, one JSON line in <data>/measure/<app version>_<OS build>.jsonl.
The newest other version's file is the baseline (analysis.py says what is found). What was already told
in the bell is a {"told": key} line in the same file: once per version, also across restarts."""

import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path

from mirrordash_core import notifications
from mirrordash_core.config import (
    get_base_dir,
    get_core_version,
    load_config,
    write_atomic,
)
from mirrordash_core.features.measure import analysis, sample
from mirrordash_core.host import installed_os_build

logger = logging.getLogger("mirrordash.core.measure")

INTERVAL = 5 * 60  # seconds between samples
LOOK_EVERY = 12  # samples between two looks for findings: reading three weeks of lines is work for a Pi 3
DURATION = 20 * analysis.DAY  # how long it stays on once switched on
KEEP = 21 * analysis.DAY  # the most a file holds
TRIM_TO = 20 * analysis.DAY  # a trim leaves this much: rewritten once a day, not every round
BASELINES = 2  # other versions' files kept beside the running one


def on_until(config: dict) -> float | None:
    """When the measuring turns itself off, or None when it is off: run out, never on, or a broken value
    (not a number, or further ahead than switching it on could have set)."""
    until = config.get("system", {}).get("measure_until")
    if type(until) not in (int, float):
        return None
    now = time.time()
    return until if now < until <= now + 2 * DURATION else None


def _folder() -> Path:
    return get_base_dir() / "measure"


def _path() -> Path:
    name = f"{get_core_version()}_{installed_os_build() or 'dev'}"
    return _folder() / f"{re.sub(r'[^A-Za-z0-9._+-]', '-', name)}.jsonl"


def _read(path: Path) -> list[dict]:
    """The file's lines; one that doesn't read (a power cut) is skipped. No file: nothing yet."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    lines = []
    for line in text.splitlines():
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict) and ("told" in value or ("t" in value and "units" in value)):
            lines.append(value)
    return lines


def _append(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as f:
        if f.seek(0, os.SEEK_END):  # a torn last line must not take this one with it
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                f.write(b"\n")
        f.write(json.dumps(value).encode() + b"\n")


def _trim(path: Path, now: int) -> None:
    with open(path, encoding="utf-8", errors="replace") as f:  # only the first sample is looked at
        for line in f:
            try:
                oldest = json.loads(line)["t"]
                break
            except (ValueError, KeyError, TypeError):
                continue
        else:
            return
    if now - oldest <= KEEP:
        return
    kept = [value for value in _read(path) if "told" in value or value["t"] >= now - TRIM_TO]
    write_atomic(path, "".join(json.dumps(value) + "\n" for value in kept))


def _others(current: Path) -> list[Path]:
    """The other versions' files, the newest first."""
    return sorted((p for p in _folder().glob("*.jsonl") if p != current), key=lambda p: p.stat().st_mtime, reverse=True)


def result() -> dict:
    """What the admin page shows: "now" is the newest sample's figures, "before" the baseline's medians.
    Reads the files: call it in a thread."""
    path = _path()
    samples = [value for value in _read(path) if "told" not in value]
    others = _others(path)
    baseline = [value for value in _read(others[0]) if "told" not in value] if others else None
    return {"version": path.stem,
            "since": samples[0]["t"] if samples else None,
            "samples": len(samples),
            "latest": samples[-1] if samples else None,
            "now": analysis.figures(samples[-1]) if samples else {},
            "before": analysis.medians(baseline or []),
            "baseline": others[0].stem if others else None,
            "findings": analysis.findings(samples, baseline),
            "ready": analysis.ready(samples)}


def _measure(look: bool) -> tuple[Path, list[dict]]:
    """One round's file work: (the file, the findings not told yet, when it is time to look for them)."""
    path = _path()
    taken = sample.take()
    _append(path, taken)
    if not look:
        return path, []
    _trim(path, taken["t"])
    for old in _others(path)[BASELINES:]:
        old.unlink(missing_ok=True)
    told = {value["told"] for value in _read(path) if "told" in value}
    return path, [finding for finding in result()["findings"] if finding["key"] not in told]


_told: set[tuple[Path, str]] = set()  # also in memory: a full card must not ring the bell every round
_failed = False
_rounds = 0


async def check() -> None:
    """One round, when the measuring is on."""
    global _failed, _rounds
    try:
        if on_until(load_config()) is None:
            return
        _rounds += 1
        path, new = await asyncio.to_thread(_measure, _rounds % LOOK_EVERY == 0)
        for finding in new:
            if (path, finding["key"]) in _told:
                continue
            notifications.add("warning", finding["text"])  # on the event loop, as its other callers
            _told.add((path, finding["key"]))
            _append(path, {"told": finding["key"]})
        _failed = False
    except Exception as e:  # a full card or a failed read: said once, the watch goes on
        if not _failed:
            logger.warning(f"Measuring the mirror failed: {e}")
        _failed = True


_task: asyncio.Task | None = None


async def _run() -> None:
    while True:
        await asyncio.sleep(INTERVAL)  # not at once: the start is busy, and isn't counted anyway
        await check()


async def start() -> None:
    global _task
    _task = asyncio.create_task(_run())


async def stop() -> None:
    global _task
    if _task:
        _task.cancel()
        _task = None
