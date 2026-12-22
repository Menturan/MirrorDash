# SPDX-License-Identifier: AGPL-3.0-only
"""What the samples (sample.py) say: growth that doesn't come back down, more memory than the version
before, a screen that restarted. Pure functions, stdlib only.

The limits are first guesses, to be tuned from measurements."""

from itertools import combinations, pairwise
from statistics import median

HOUR = 3600
DAY = 24 * HOUR
SETTLE = 2 * HOUR  # a fresh start fills its caches: not counted as growth
GROWTH_SPAN = 3 * DAY  # so each third holds a whole day, with its quiet night
MEM_GROWTH_MB = 20  # the floor must rise more than this...
MEM_GROWTH_SHARE = 0.15  # ...and more than this share of the first floor
FDS_GROWTH = 30  # open files
FAST_MB = 150  # this far above the run's third hour needs no three days
FAST_SAMPLES = 3  # in a row
WORSE_SHARE = 0.25  # median memory this much above the baseline's...
WORSE_MB = 20  # ...and at least this much
WORSE_SPAN = DAY  # samples needed, of the baseline and of this version

NAMES = {"screen": "The screen's", "core": "MirrorDash's", "modules": "The modules'", "matter": "Matter's"}


def growth(values: list[float]) -> float:
    """How much the floor rises: the lowest value of each of three equal parts, in order. The last floor minus the
    first when both steps go up, else 0.0 (also with fewer than 6 values)."""
    n = len(values)
    if n < 6:
        return 0.0
    first, middle, last = (min(values[i * n // 3:(i + 1) * n // 3]) for i in range(3))
    return float(last - first) if first < middle < last else 0.0


def trend(values: list[float]) -> float:
    """How much a short, evenly spaced series rises from end to end: the median slope between all its pairs
    (Theil-Sen), times its length. For the stress test: a leaking screen jumps up and down once memory is short
    and WebKit throws things away, so its floor needn't rise (Pi 3, 2026-12-22: 253 298 236 297 263 322 MB)."""
    if len(values) < 2:
        return 0.0
    return median((b - a) / (j - i) for (i, a), (j, b) in combinations(enumerate(values), 2)) * (len(values) - 1)


def _points(samples: list[dict], unit: str, key: str) -> list[tuple[int, str, float]]:
    """(time, run, value) of one unit, where it has the value."""
    return [(s["t"], u.get("run"), u[key]) for s in samples
            if (u := s["units"].get(unit)) and u.get(key) is not None]


def figures(sample: dict) -> dict:
    """One sample's numbers for the admin page: each unit's memory, the free memory and the temperature."""
    return {**{unit: sample["units"].get(unit, {}).get("mem") for unit in NAMES},
            "available": sample.get("available"), "temp": sample.get("temp")}


def medians(samples: list[dict]) -> dict:
    """The median of each of figures() over the samples that have it; {} without samples."""
    each = [figures(s) for s in samples]
    return {key: median(values) if (values := [f[key] for f in each if f[key] is not None]) else None
            for key in (each[0] if each else [])}


def _newest_run(samples: list[dict], unit: str, key: str) -> list[tuple[int, float]]:
    points = _points(samples, unit, key)
    return [(t, value) for t, run, value in points if run == points[-1][1]]


def _settled(samples: list[dict], unit: str, key: str) -> list[tuple[int, float]]:
    """The newest run without its first hours; empty until it spans GROWTH_SPAN."""
    points = _newest_run(samples, unit, key)
    points = [(t, value) for t, value in points if t >= points[0][0] + SETTLE]
    return points if points and points[-1][0] - points[0][0] >= GROWTH_SPAN else []


def ready(samples: list[dict]) -> bool:
    """Whether any unit has been followed long enough to judge growth."""
    return any(_settled(samples, unit, "mem") for unit in NAMES)


def _grown(samples: list[dict], unit: str, key: str) -> tuple[float, float, float, int]:
    """(growth, first floor, the value now, whole days) of the settled run; zeros until there is one."""
    points = _settled(samples, unit, key)
    if not points:
        return 0.0, 0.0, 0.0, 0
    values = [value for _, value in points]
    return growth(values), min(values[:len(values) // 3]), values[-1], (points[-1][0] - points[0][0]) // DAY


def _unit_findings(samples: list[dict], baseline: list[dict], unit: str) -> list[dict]:
    """At most one about its memory, the most telling first: one leak would show in all three ways."""
    name = NAMES[unit]
    found, files = [], []
    rise, floor, now, days = _grown(samples, unit, "mem")
    if rise > max(MEM_GROWTH_MB, MEM_GROWTH_SHARE * floor):
        found.append({"key": f"growth:{unit}:mem",
                      "text": f"{name} memory grew from {floor:.0f} to {now:.0f} MB in {days} days."})
    rise, floor, now, days = _grown(samples, unit, "fds")
    if rise > FDS_GROWTH:
        files.append({"key": f"growth:{unit}:fds",
                      "text": f"{name} open files grew from {floor:.0f} to {now:.0f} in {days} days."})

    run = _newest_run(samples, unit, "mem")
    if run:
        start = run[0][0]
        early = [value for t, value in run if start + SETTLE <= t < start + SETTLE + HOUR]
        last = [value for t, value in run if t >= start + SETTLE + HOUR][-FAST_SAMPLES:]
        if early and len(last) == FAST_SAMPLES and min(last) > median(early) + FAST_MB:
            found.append({"key": f"fast:{unit}", "text": f"{name} memory is {last[-1]:.0f} MB, up from "
                                                         f"{median(early):.0f} MB a few hours after it started."})

    now, before = _points(samples, unit, "mem"), _points(baseline, unit, "mem")
    if now and before and all(p[-1][0] - p[0][0] >= WORSE_SPAN for p in (now, before)):
        current = median(value for t, _, value in now if t >= now[-1][0] - DAY)
        old = median(value for _, _, value in before)
        if current > old * (1 + WORSE_SHARE) and current - old > WORSE_MB:
            found.append({"key": f"worse:{unit}", "text": f"{name} memory is {current:.0f} MB, against "
                                                          f"{old:.0f} MB with the version before."})
    return found[:1] + files


def _screen_restarts(samples: list[dict]) -> int:
    """Restarts of the screen by itself, between samples of the same boot (a reboot starts the count over)."""
    seen = [(s.get("boot"), s["units"]["screen"].get("restarts")) for s in samples if s["units"].get("screen")]
    return sum(max(0, after - before) for (boot, before), (next_boot, after) in pairwise(seen)
               if boot == next_boot and before is not None and after is not None)


def findings(samples: list[dict], baseline: list[dict] | None) -> list[dict]:
    """[{"key", "text"}] for this version's samples, oldest first; baseline is the version before's, or None."""
    found = [finding for unit in NAMES for finding in _unit_findings(samples, baseline or [], unit)]
    if restarts := _screen_restarts(samples):
        times = "once" if restarts == 1 else f"{restarts} times"
        found.append({"key": "restart:screen", "text": f"The screen restarted by itself {times} while it was measured."})
    return found
