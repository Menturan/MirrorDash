"""Measuring on the admin page: the switch under Settings → Developer and the part under Logs → Diagnostics.
All times are made up."""
import json
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from mirrordash_core.admin import hash_password
from mirrordash_core.app import app
from mirrordash_core.config import invalidate_config_cache, load_config, save_config
from mirrordash_core.features.logs import diagnostics
from mirrordash_core.features.measure import analysis, watch

DAY, HOUR = analysis.DAY, analysis.HOUR
T0 = 1_766_000_000  # Dec 2025
KEY = {"X-API-Key": "secret"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    """The admin page with its own config and measure folder, at a made-up time."""
    monkeypatch.setenv("MIRRORDASH_CONFIG_PATH", str(tmp_path / "config.json"))
    invalidate_config_cache()
    save_config({"admin_auth": {"hash": hash_password("secret", "ab"), "salt": "ab"},
                 "system": {"volume": 70}, "modules": {}})
    monkeypatch.setattr(watch, "get_base_dir", lambda: tmp_path)
    monkeypatch.setattr(watch, "get_core_version", lambda: "1.1.0")
    monkeypatch.setattr(watch, "installed_os_build", lambda: None)
    monkeypatch.setattr(watch.time, "time", lambda: T0)
    yield TestClient(app)
    invalidate_config_cache()


def switch(client, on):
    return client.post("/admin/panels/system/measure", data={"on": ["false", "true"] if on else "false"}, headers=KEY)


def panel(client):
    response = client.get("/admin/panels/logs/measuring", headers=KEY)
    assert response.status_code == 200
    return response.text


def save(tmp_path, name, days, mem=130.0, **extra):
    """An hourly sample for `days` days, ending at T0, in the file of version `name`."""
    lines = [{"t": T0 - int(days * DAY) + s, "boot": "b", "units": {"screen": {"mem": mem, "run": "a"}}, **extra}
             for s in range(0, int(days * DAY) + 1, HOUR)]
    (tmp_path / "measure").mkdir(exist_ok=True)
    (tmp_path / "measure" / f"{name}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))


def test_the_switch_keeps_the_other_settings(client):
    page = switch(client, True).text
    assert "checked" in page and "On until" in page
    assert load_config()["system"] == {"volume": 70, "measure_until": T0 + 20 * DAY}
    page = switch(client, False).text
    assert "checked" not in page and "On until" not in page
    assert load_config()["system"] == {"volume": 70}


def test_saving_the_system_settings_keeps_it(client, monkeypatch):
    from mirrordash_core.features.settings import system_settings
    monkeypatch.setattr(system_settings, "run_in_background", lambda work: work.close())
    switch(client, True)
    assert client.post("/admin/panels/system/save", data={"volume": "40"}, headers=KEY).status_code == 200
    assert load_config()["system"]["measure_until"] == T0 + 20 * DAY
    assert load_config()["system"]["volume"] == 40


def test_the_settings_tab_shows_the_switch(client):
    page = client.get("/admin/panels/config", headers=KEY).text
    assert "Measure this mirror" in page and 'id="sys-measure" name="on" value="true" >' in page


def test_hidden_when_off_and_nothing_is_saved(client):
    assert panel(client) == ""
    assert diagnostics.measuring_text() == "Off, nothing saved."


def test_waiting_for_the_first_figures(client):
    switch(client, True)
    page = panel(client)
    assert "The first figures come within 5 minutes." in page and "<table" not in page


def test_not_ready_yet(client, tmp_path):
    switch(client, True)
    save(tmp_path, "1.1.0_dev", 1, temp=54.4)
    page = panel(client)
    assert "Measuring since Dec" in page and "Slow growth shows after 3 days without a restart." in page
    assert '<th scope="row">Screen</th><td>130 MB</td>' in page and '<td>54 °C</td>' in page
    assert "Matter" not in page and "1.1.0, measured for 1 day." in page


def test_nothing_unusual(client, tmp_path):
    switch(client, True)
    save(tmp_path, "1.1.0_dev", 4)
    assert "Nothing unusual in 4 days." in panel(client)


def test_a_finding_against_the_version_before(client, tmp_path):
    switch(client, True)
    save(tmp_path, "1.0.0_dev", 2, mem=100.0, available=170)
    save(tmp_path, "1.1.0_dev", 2, mem=200.0)
    page = panel(client)
    assert "The screen&#39;s memory is 200 MB, against 100 MB with the version before." in page
    assert '<th scope="col">Now</th><th scope="col">1.0.0</th>' in page
    assert '<th scope="row">Screen</th><td>200 MB</td><td>100 MB</td>' in page
    assert '<th scope="row">Free memory</th><td>-</td><td>170 MB</td>' in page


def test_the_same_app_on_another_system_is_told_by_its_build(client, tmp_path):
    save(tmp_path, "1.1.0_20251201-0300", 1)
    save(tmp_path, "1.1.0_dev", 1)
    assert '<th scope="col">20251201-0300</th>' in panel(client)


def test_off_keeps_the_figures(client, tmp_path):
    save(tmp_path, "1.1.0_dev", 4)
    page = panel(client)
    assert "Measuring is off. The figures are the last ones, from Dec" in page
    assert "<td>130 MB</td>" in page and "Nothing unusual" not in page


def test_the_download_has_the_measuring(client, tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "run", AsyncMock(return_value="ok"))
    monkeypatch.setattr(diagnostics, "get_wifi_info", AsyncMock(return_value={"signal": 1, "type": "wifi"}))
    monkeypatch.setattr(diagnostics.module_host, "diagnose", AsyncMock(side_effect=ConnectionError("x")))
    switch(client, True)
    save(tmp_path, "1.1.0_dev", 4)
    text = client.get("/admin/logs/diagnostics.txt", headers=KEY).text
    section = text.split("=== Measuring ===")[1].split("===")[0]
    assert "Nothing unusual in 4 days." in section and "Screen" in section and "130 MB" in section
