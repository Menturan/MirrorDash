"""The optional measuring over days (features/measure): what counts as a leak, and what the watch keeps.
All times are made up; take() reads a made-up /proc and /sys."""
import asyncio
import json
import os
import subprocess

import pytest

from mirrordash_core import notifications
from mirrordash_core.features.measure import analysis, report, sample, watch

DAY, HOUR = analysis.DAY, analysis.HOUR
T0 = 1_766_000_000


def make(t, mem=130.0, run="a", restarts=0, boot="b1", fds=100, unit="screen"):
    return {"t": int(t), "boot": boot, "units": {unit: {"mem": mem, "cpu": 1.0, "restarts": restarts, "run": run, "fds": fds}}}


def series(days, value, step=HOUR, **kwargs):
    return [make(T0 + s, value(s), **kwargs) for s in range(0, int(days * DAY), step)]


def keys(samples, baseline=None):
    return [f["key"] for f in analysis.findings(samples, baseline)]


def test_growth():
    assert analysis.growth([1, 2, 3, 4, 5]) == 0.0  # too few
    assert analysis.growth([1, 9, 3, 9, 5, 9]) == 4.0
    assert analysis.growth([1, 9, 1, 9, 5, 9]) == 0.0  # one step only


def test_a_leak_of_60_mb_a_day_is_found():
    samples = series(3.5, lambda s: 130 + 60 * s / DAY)
    assert "growth:screen:mem" in keys(samples)
    assert analysis.ready(samples)
    text = next(f["text"] for f in analysis.findings(samples, None) if f["key"] == "growth:screen:mem")
    assert text.startswith("The screen's memory grew from 135 to ")


def test_one_leak_is_told_once():
    samples = series(3.5, lambda s: 130 + 100 * s / DAY)
    assert keys(samples, series(1.1, lambda s: 100)) == ["growth:screen:mem"]


def test_a_daily_saw_tooth_is_no_leak():
    samples = series(6, lambda s: 130 + 80 * (s % DAY) / DAY)
    assert keys(samples) == []
    assert analysis.ready(samples)


def test_nothing_is_said_before_three_days():
    samples = series(2.9, lambda s: 130 + 30 * s / DAY)
    assert keys(samples) == [] and not analysis.ready(samples)


def test_growing_open_files_are_found():
    samples = [make(T0 + h * HOUR, fds=100 + h) for h in range(4 * 24)]
    assert keys(samples) == ["growth:screen:fds"]


def test_a_new_run_starts_the_growth_over():
    samples = series(3.5, lambda s: 130 + 30 * s / DAY)
    for s in samples[len(samples) // 2:]:
        s["units"]["screen"]["run"] = "b"
    assert keys(samples) == []


def test_fast_growth_needs_three_samples_in_a_row():
    samples = series(0.25, lambda s: 130 if s < 3 * HOUR else 300, step=300)
    assert keys(samples) == ["fast:screen"]
    samples[-2]["units"]["screen"]["mem"] = 130
    assert keys(samples) == []


def test_more_memory_than_the_version_before():
    before = series(1.1, lambda s: 100)
    assert keys(series(1.1, lambda s: 140), before) == ["worse:screen"]
    assert keys(series(1.1, lambda s: 118), before) == []  # under 25 % and 20 MB
    assert keys(series(1.1, lambda s: 140), series(0.5, lambda s: 100)) == []  # too short a baseline


def test_a_screen_restart_is_a_finding_and_a_module_restart_is_not():
    assert keys([make(T0, restarts=0), make(T0 + 300, restarts=1)]) == ["restart:screen"]
    assert keys([make(T0, restarts=0), make(T0 + 300, restarts=1, boot="b2")]) == []
    assert keys([make(T0, unit="modules"), make(T0 + 300, restarts=5, unit="modules")]) == []


@pytest.fixture
def mirror(monkeypatch, tmp_path):
    """The watch on a made-up mirror: its own folder, switched on, and samples the test sets."""
    state = {"until": T0 + DAY, "sample": make(T0)}
    monkeypatch.setattr(watch, "get_base_dir", lambda: tmp_path)
    monkeypatch.setattr(watch, "get_core_version", lambda: "1.0.0")
    monkeypatch.setattr(watch, "installed_os_build", lambda: None)
    monkeypatch.setattr(watch, "load_config", lambda: {"system": {"measure_until": state["until"]}})
    monkeypatch.setattr(watch.time, "time", lambda: T0)
    monkeypatch.setattr(watch.sample, "take", lambda: state["sample"])
    monkeypatch.setattr(watch, "_told", set())
    monkeypatch.setattr(watch, "_failed", False)
    monkeypatch.setattr(watch, "_rounds", 0)
    monkeypatch.setattr(watch, "LOOK_EVERY", 1)
    state["file"] = tmp_path / "measure" / "1.0.0_dev.jsonl"
    return state


@pytest.mark.parametrize("until", [None, T0 - 1, "soon", True, float("nan"), float("inf"), 10 * T0])
def test_off_writes_nothing(mirror, until):
    mirror["until"] = until
    asyncio.run(watch.check())
    assert not mirror["file"].parent.exists()


def test_it_turns_itself_off_at_its_time(mirror, monkeypatch):
    mirror["until"] = T0 + watch.DURATION
    monkeypatch.setattr(watch.time, "time", lambda: T0 + watch.DURATION - 1)
    asyncio.run(watch.check())
    monkeypatch.setattr(watch.time, "time", lambda: T0 + watch.DURATION + 1)
    mirror["sample"] = make(T0 + 300)
    asyncio.run(watch.check())
    assert watch.result()["samples"] == 1


def test_a_broken_last_line_is_skipped_and_the_next_one_kept(mirror):
    asyncio.run(watch.check())
    with open(mirror["file"], "a") as f:
        f.write('{"t": 1766')
    mirror["sample"] = make(T0 + 300)
    asyncio.run(watch.check())
    assert watch.result()["samples"] == 2
    assert watch.result()["latest"]["t"] == T0 + 300
    assert watch.result()["since"] == T0


def test_old_lines_are_trimmed_and_old_versions_dropped(mirror):
    mirror["file"].parent.mkdir(parents=True)
    for age, name in enumerate(("0.9", "0.8", "0.7")):
        other = mirror["file"].parent / f"{name}_dev.jsonl"
        other.write_text(json.dumps(make(T0)) + "\n")
        os.utime(other, (T0 - age, T0 - age))
    mirror["file"].write_text("".join(json.dumps(make(T0 - d * DAY)) + "\n" for d in (22, 21, 19, 1)))
    asyncio.run(watch.check())
    assert [s["t"] for s in report.read(mirror["file"])] == [T0 - 19 * DAY, T0 - DAY, T0]
    assert sorted(p.name for p in mirror["file"].parent.iterdir()) == ["0.8_dev.jsonl", "0.9_dev.jsonl", "1.0.0_dev.jsonl"]
    assert watch.result()["baseline"] == "0.9_dev"


def test_the_bell_hears_of_a_finding_once_also_after_a_restart(mirror, monkeypatch):
    asyncio.run(watch.check())
    mirror["sample"] = make(T0 + 300, restarts=1)
    asyncio.run(watch.check())
    monkeypatch.setattr(watch, "_told", set())  # the app restarted
    mirror["sample"] = make(T0 + 600, restarts=2)  # other numbers, same key
    asyncio.run(watch.check())
    assert [n["level"] for n in notifications.items()] == ["warning"]


def test_findings_are_looked_for_now_and_then(mirror, monkeypatch):
    monkeypatch.setattr(watch, "LOOK_EVERY", 3)
    for n in range(3):
        assert notifications.items() == []
        mirror["sample"] = make(T0 + n * 300, restarts=n)
        asyncio.run(watch.check())
    assert len(notifications.items()) == 1
    assert watch.result()["samples"] == 3  # every round is kept


def test_the_saved_lines_are_not_read_inside_the_app(mirror, monkeypatch):
    """Read in the app's own process, the growing file made the app's memory grow with it."""
    def read_here(*args):
        raise AssertionError("read in the app's process")
    monkeypatch.setattr(report, "read", read_here)
    mirror["sample"] = make(T0, restarts=0)
    asyncio.run(watch.check())
    mirror["sample"] = make(T0 + 300, restarts=1)
    asyncio.run(watch.check())
    assert watch.result()["samples"] == 2
    assert len(notifications.items()) == 1


def test_a_report_that_fails_says_why(mirror, monkeypatch, caplog):
    monkeypatch.setattr(watch.sys, "executable", "false")
    asyncio.run(watch.check())
    assert "the report failed" in caplog.text
    assert len(report.read(mirror["file"])) == 1  # the sample is kept


def test_a_full_card_is_logged_once(mirror, monkeypatch, caplog):
    def full(*args):
        raise OSError("No space left on device")
    monkeypatch.setattr(watch, "_append", full)
    asyncio.run(watch.check())
    asyncio.run(watch.check())
    assert caplog.text.count("No space left") == 1


def test_take_without_any_source(monkeypatch, tmp_path):
    def missing(*args, **kwargs):
        raise FileNotFoundError("systemctl")
    monkeypatch.setattr(subprocess, "run", missing)
    monkeypatch.setattr(sample.time, "time", lambda: T0 + 0.5)
    assert sample.take(tmp_path) == {"t": T0, "boot": None, "units": {}, "available": None, "swap": None,
                                     "cma_free": None, "temp": None}


def test_take_on_a_made_up_mirror(monkeypatch, tmp_path):
    def put(path, text):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text)
    shown = ("Id=screen-kiosk.service\nActiveState=active\nNRestarts=2\nInvocationID=abc\n\n"
             "Id=mirrordash.service\nActiveState=inactive\nNRestarts=0\nInvocationID=\n")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=shown))
    monkeypatch.setattr(sample.time, "time", lambda: T0)
    cgroup = "sys/fs/cgroup/system.slice/screen-kiosk.service"
    put(f"{cgroup}/memory.stat", "anon 104857600\nfile 5\n")
    put(f"{cgroup}/memory.swap.current", "1048576\n")
    put(f"{cgroup}/cpu.stat", "usage_usec 621400000\n")
    put(f"{cgroup}/cgroup.procs", "10\n11\n")  # 11 ended while being read
    for fd in "012":
        put(f"proc/10/fd/{fd}", "")
    put("proc/meminfo", "MemAvailable:  177152 kB\nSwapTotal: 524288 kB\nSwapFree: 300032 kB\nCmaFree: 24576 kB\n")
    put("proc/sys/kernel/random/boot_id", "boot-1\n")
    put("sys/class/thermal/thermal_zone0/temp", "51200\n")
    assert sample.take(tmp_path) == {
        "t": T0, "boot": "boot-1", "available": 173, "swap": 219, "cma_free": 24, "temp": 51.2,
        "units": {"screen": {"mem": 101.0, "cpu": 621.4, "restarts": 2, "run": "abc", "fds": 3}}}


def test_the_figures_and_their_medians():
    samples = [make(T0, mem=100.0), make(T0 + 300, mem=300.0), make(T0 + 600, mem=110.0)]
    samples[0]["temp"] = 50.0
    assert analysis.figures(samples[0]) == {"screen": 100.0, "core": None, "modules": None, "matter": None,
                                            "available": None, "temp": 50.0}
    assert analysis.medians(samples)["screen"] == 110.0 and analysis.medians(samples)["temp"] == 50.0
    assert analysis.medians(samples)["core"] is None and analysis.medians([]) == {}
