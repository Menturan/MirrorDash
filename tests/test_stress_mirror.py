"""scripts/stress_mirror.py (the verdict, the screen put back) and release.py's line about its result.
No SSH and no waiting: samples are made up and the mirror is a fake."""
import importlib.util
import json
from pathlib import Path

import pytest


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).parent.parent / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stress = load("stress_mirror")
release = load("release")


def sample(mem=100.0, run="a", health=True):
    return {"units": {"screen": {"mem": mem, "fds": 130, "run": run}}, "health": health,
            "available": 170, "swap": 200, "cma_free": 24}


def cycles(mems, **last):
    rows = [{**sample(mem), "scenario": "screen", "cycle": i, "wake": 2.0} for i, mem in enumerate(mems)]
    rows[-1] = {**rows[-1], **last}
    return rows


def test_a_leak_is_a_fault():
    assert stress.verdict(cycles([100 + 60 * i for i in range(11)])) == ["screen: screen grew by 420 MB of memory in 8 cycles"]


@pytest.mark.parametrize("mems", [[100] * 11, [100, 180, 100, 180, 100, 180, 100, 180, 100, 180, 100]])
def test_level_and_saw_tooth_are_no_fault(mems):
    assert stress.verdict(cycles(mems)) == []


def test_a_leak_that_jumps_up_and_down_is_a_fault():
    """What a Pi 3 with the variable font measured (2026-12-22): WebKit frees some when memory is short."""
    assert stress.verdict(cycles([215, 278, 214, 253, 298, 236, 297, 263, 322])) == ["screen: screen grew by 62 MB of memory in 6 cycles"]


def test_more_open_files_each_cycle():
    """One more of the screen's each time it goes off and on is WebKit's, and known; anything else is a fault."""
    rows = cycles([100] * 11)
    for i, row in enumerate(rows):
        row["units"]["screen"]["fds"] = 150 + 2 * i
    assert stress.verdict(rows) == ["screen: screen keeps 2.0 more files open after each cycle"]
    assert stress.known(rows) is None
    for i, row in enumerate(rows):
        row["units"] = {"screen": {"mem": 100, "fds": 150, "run": "a"}, "core": {"mem": 60, "fds": 45 + i, "run": "a"}}
    assert stress.verdict(rows) == ["screen: core keeps 1.0 more files open after each cycle"]
    reloads = [{**row, "scenario": "reload", "units": {"screen": {"mem": 100, "fds": 150 + i, "run": "a"}}} for i, row in enumerate(rows)]
    assert stress.verdict(reloads) == ["reload: screen keeps 1.0 more files open after each cycle"]
    rows = cycles([100] * 11)
    for row, fds in zip(rows[:9], (72, 149, 150, 152, 153, 154, 155, 154, 155), strict=True):  # a Pi 3, 2026-12-22
        row["units"]["screen"]["fds"] = fds
    assert stress.verdict(rows[:9]) == [] and "0.6 more files" in stress.known(rows[:9])


def test_more_memory_than_the_version_before_is_a_fault():
    earlier = {"app": "0.4.0", "os": "20261101-1200", "samples": cycles([137] * 11)}
    assert stress.verdict(cycles([200] * 11), earlier) == []
    assert stress.verdict(cycles([280] * 11), earlier) == ["screen: screen uses 280 MB, against 137 MB with 0.4.0 (OS 20261101-1200)"]


def test_restarted_screen_unhealthy_app_and_slow_wake_are_faults():
    assert stress.verdict(cycles([100] * 11, units=sample(run="b")["units"])) == ["screen: screen restarted (or stopped) during the test"]
    assert stress.verdict(cycles([100] * 11, health=False)) == ["screen: the app's /health wasn't ok"]
    rows = cycles([100] * 11)
    for row in rows[-3:]:
        row["wake"] = 5.0
    assert "longer to wake" in stress.verdict(rows)[0]


def test_too_few_cycles_are_refused():
    with pytest.raises(SystemExit) as refused:
        stress.main(["--cycles", "7"])
    assert refused.value.code == 2


class FakeMirror:
    def __init__(self, fail=None):
        self.actions, self.fail = [], fail

    def versions(self):
        return "0.5.0rc1", "20261201-1200"

    def act(self, action):
        self.actions.append(action)
        if self.fail and action == "off" and len(self.actions) > 3:
            fail, self.fail = self.fail, None
            raise fail
        return {"ok": True, "on": False, "seconds": 2.0}

    def sample(self):
        return sample()


@pytest.mark.parametrize(("fail", "code"), [(None, 0), (KeyboardInterrupt(), 2), (stress.Couldnt("gone"), 2)])
def test_the_screen_is_put_back(tmp_path, monkeypatch, fail, code):
    monkeypatch.setattr(stress.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(stress, "STRESS_DIR", tmp_path)
    mirror = FakeMirror(fail)
    assert stress.test(mirror, ("screen",), 8) == code
    assert mirror.actions[-1] == "off"  # it was off before
    assert (tmp_path / "0.5.0rc1_20261201-1200.json").exists() == (code == 0)


def test_release_line(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "STRESS_DIR", tmp_path)

    def line():
        return release.stress_line("MirrorDash 0.5.0", lambda r: r["app"].split("rc")[0] == "0.5.0")

    assert "not run" in line()
    result = {"app": "0.5.0rc1", "os": "20261201-1200", "finished": "2026-12-01T12:00:00+01:00", "faults": [],
              "scenarios": ["screen", "reload"]}
    (tmp_path / "a.json").write_text(json.dumps(result))
    assert line().endswith("passed.") and "0.5.0rc1" in line()
    (tmp_path / "a.json").write_text(json.dumps({**result, "scenarios": ["screen"]}))
    assert line().endswith('passed, but only "screen" was run.')
    (tmp_path / "b.json").write_text(json.dumps({**result, "app": "0.5.0rc2", "finished": "2026-12-02T12:00:00+01:00",
                                                 "faults": ["screen: screen grew by 300 MB of memory in 8 cycles"]}))
    assert "faults:\n    screen: screen grew" in line()
