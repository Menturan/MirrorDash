import asyncio
import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from conftest import call
from fastapi.testclient import TestClient

from mirrordash_core.admin import BOOT_ID, hash_password
from mirrordash_core.app import app
from mirrordash_core.features.modules.service import install_module, uninstall_module
from mirrordash_core.features.settings.globals_schema import get_globals_schema
from mirrordash_core.features.updates.service import (
    check_core_update,
    rebuild_venv,
    update_core,
)
from mirrordash_core.host import get_disk_usage

# Setup config fixtures for test cases
mock_salt = "0123456789abcdef"
# Password 'secret' hashed with salt '0123456789abcdef'
mock_hash = hash_password("secret", mock_salt)

MOCK_CONFIG = {
    "admin_auth": {
        "hash": mock_hash,
        "salt": mock_salt
    },
    "system": {
        "rotation": "normal",
        "resolution": "auto",
        "brightness": 100,
        "volume": 80
    },
    "modules": {
        "mirrordash-clock": {
            "enabled": True,
            "position": "top_left"
        }
    }
}

@pytest.fixture
def client():
    return TestClient(app)

@pytest.fixture(autouse=True)
def mock_admin_shared_load_config():
    with patch("mirrordash_core.admin.load_config", return_value=MOCK_CONFIG):
        yield


@pytest.fixture(autouse=True)
def no_clock_download():
    """The venv tests here don't fetch the clock module (tests/test_clock_carried.py does)."""
    with patch("mirrordash_core.features.updates.service.carry_clock", new_callable=AsyncMock):
        yield


@pytest.fixture(autouse=True)
def clear_config_cache():
    """Invalidate the in-memory config cache before each test to prevent test pollution."""
    from mirrordash_core.config import invalidate_config_cache
    invalidate_config_cache()
    yield
    invalidate_config_cache()


@patch("mirrordash_core.features.auth.routes.load_config")
@patch("mirrordash_core.features.auth.routes.save_config")
@patch("mirrordash_core.features.auth.routes.is_wifi_hotspot_active", new_callable=AsyncMock)
def test_auth_status_setup_required(mock_hotspot, mock_save, mock_load, client):
    # Setup not complete: "admin_auth" not in config
    mock_load.return_value = {}
    mock_hotspot.return_value = True

    response = client.get("/admin/auth/status")
    assert response.status_code == 200
    data = response.json()
    assert data["setup_required"] is True
    assert data["auth_corrupt"] is False
    assert data["wifi_hotspot_active"] is True


@patch("mirrordash_core.features.auth.routes.load_config")
@patch("mirrordash_core.features.auth.routes.is_wifi_hotspot_active", new_callable=AsyncMock)
def test_auth_status_corrupt_entry(mock_hotspot, mock_load, client):
    """Corrupt admin_auth must surface as auth_corrupt=True, NOT setup_required."""
    mock_hotspot.return_value = False

    for corrupt in [
        {"admin_auth": {}},                        # both keys missing
        {"admin_auth": {"hash": "abc"}},            # salt missing
        {"admin_auth": {"salt": "xyz"}},            # hash missing
        {"admin_auth": {"hash": "", "salt": "x"}},  # hash empty
        {"admin_auth": {"hash": "x", "salt": ""}},  # salt empty
    ]:
        mock_load.return_value = corrupt
        response = client.get("/admin/auth/status")
        assert response.status_code == 200
        data = response.json()
        assert data["setup_required"] is False, f"setup_required must be False for corrupt: {corrupt}"
        assert data["auth_corrupt"] is True, f"auth_corrupt must be True for: {corrupt}"


@patch("mirrordash_core.features.auth.routes.load_config")
@patch("mirrordash_core.features.auth.routes.save_config")
def test_auth_setup_success(mock_save, mock_load, client):
    mock_load.return_value = {}

    response = client.post("/admin/auth/setup", json={"password": "my_new_password"})
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    mock_save.assert_called_once()
    saved_config = mock_save.call_args[0][0]
    assert "admin_auth" in saved_config
    assert "hash" in saved_config["admin_auth"]
    assert "salt" in saved_config["admin_auth"]


@patch("mirrordash_core.features.auth.routes.load_config")
@patch("mirrordash_core.features.auth.routes.save_config")
def test_auth_setup_failures(mock_save, mock_load, client):
    # Password too short
    response = client.post("/admin/auth/setup", json={"password": "123"})
    assert response.status_code == 400
    assert "must be at least 8 characters" in response.json()["detail"]

    # Password already set (valid entry) — blocked
    mock_load.return_value = {"admin_auth": {"hash": "abc", "salt": "123"}}
    response = client.post("/admin/auth/setup", json={"password": "validpassword"})
    assert response.status_code == 400
    assert "is already set" in response.json()["detail"]

    # Corrupt entry — also blocked by setup; must use change-password instead
    mock_load.return_value = {"admin_auth": {}}
    response = client.post("/admin/auth/setup", json={"password": "validpassword"})
    assert response.status_code == 400
    assert "is already set" in response.json()["detail"]


@patch("mirrordash_core.admin.load_config")
def test_require_api_key_returns_403_on_corrupt_auth(mock_load, client):
    """require_api_key must return 403 (not 500) when auth config is corrupt."""
    for corrupt in [
        {"admin_auth": {"hash": "", "salt": "x"}},
        {"admin_auth": {"hash": "x", "salt": ""}},
        {"admin_auth": {}},
    ]:
        mock_load.return_value = corrupt
        response = client.get("/admin/system", headers={"X-API-Key": "anykey"})
        assert response.status_code == 403, f"Expected 403 for corrupt: {corrupt}"


@patch("mirrordash_core.features.auth.routes.load_config")
@patch("mirrordash_core.features.auth.routes.save_config")
def test_change_password_success(mock_save, mock_auth_load, client):
    """change-password requires the current valid password and updates it.
    The autouse fixture already patches admin_shared.load_config with MOCK_CONFIG.
    Use side_effect so the endpoint gets a fresh copy and cannot mutate MOCK_CONFIG.
    """
    import copy
    mock_auth_load.side_effect = lambda: copy.deepcopy(MOCK_CONFIG)

    response = client.post(
        "/admin/auth/change-password",
        json={"current_password": "secret", "new_password": "brand_new_password"},
        headers={"X-API-Key": "secret"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    saved = mock_save.call_args[0][0]
    assert saved["admin_auth"]["hash"] != mock_hash  # new hash stored
    assert "salt" in saved["admin_auth"]


@patch("mirrordash_core.features.auth.routes.load_config")
def test_change_password_requires_auth(mock_auth_load, client):
    """change-password must be rejected without a valid current password.
    Use side_effect to return a fresh copy so MOCK_CONFIG cannot be mutated.
    """
    import copy
    mock_auth_load.side_effect = lambda: copy.deepcopy(MOCK_CONFIG)

    # No header
    response = client.post("/admin/auth/change-password", json={"new_password": "newpass"})
    assert response.status_code == 401

    # Wrong password
    response = client.post(
        "/admin/auth/change-password",
        json={"new_password": "newpass"},
        headers={"X-API-Key": "wrongpassword"}
    )
    assert response.status_code == 401


def test_the_recovery_code_resets_the_password_once(client):
    """Setup shows a recovery code (stored only as a hash); it sets a new password and is then
    used up, replaced by a new one. A wrong code changes nothing."""
    store = {}
    with patch("mirrordash_core.features.auth.routes.load_config", side_effect=lambda: json.loads(json.dumps(store))), \
         patch("mirrordash_core.features.auth.routes.save_config", side_effect=lambda c: store.update(c)):
        code = client.post("/admin/auth/setup", json={"password": "first-one"}).json()["recovery_code"]
        assert len(code) == 14 and code.count("-") == 2
        assert code.replace("-", "") not in json.dumps(store)

        r = client.post("/admin/auth/recover", json={"code": "AAAA-AAAA-AAAA", "new_password": "second-one"})
        assert r.status_code == 401 and store["admin_auth"]["hash"] == hash_password("first-one", store["admin_auth"]["salt"])

        # Typed back in lower case without dashes still works
        r = client.post("/admin/auth/recover", json={"code": code.replace("-", "").lower(), "new_password": "second-one"})
        assert r.status_code == 200 and r.json()["recovery_code"] != code
        assert store["admin_auth"]["hash"] == hash_password("second-one", store["admin_auth"]["salt"])

        r = client.post("/admin/auth/recover", json={"code": code, "new_password": "third-one"})
        assert r.status_code == 401


def test_recovery_without_a_code_on_file_is_refused(client):
    for config in ({}, {"admin_auth": {}}, MOCK_CONFIG):
        with patch("mirrordash_core.features.auth.routes.load_config", return_value=config):
            r = client.post("/admin/auth/recover", json={"code": "ABCD-EFGH-JKMN", "new_password": "new-password"})
        assert r.status_code == 401


@patch("mirrordash_core.features.auth.routes.save_config")
def test_change_password_keeps_the_recovery_code(mock_save, client):
    recovery = {"hash": "h", "salt": "s"}
    config = {"admin_auth": {"hash": mock_hash, "salt": mock_salt, "recovery": recovery}}
    with patch("mirrordash_core.features.auth.routes.load_config", return_value=config):
        r = client.post("/admin/auth/change-password", json={"current_password": "secret", "new_password": "new-password"},
                        headers={"X-API-Key": "secret"})
    assert r.status_code == 200
    assert mock_save.call_args[0][0]["admin_auth"]["recovery"] == recovery



@patch("mirrordash_core.admin.load_config")
def test_auth_headers_required(mock_load, client):
    mock_load.return_value = MOCK_CONFIG
    
    # Missing header -> 401
    response = client.get("/admin/system")
    assert response.status_code == 401
    
    # Invalid password -> 401
    response = client.get("/admin/system", headers={"X-API-Key": "wrongpassword"})
    assert response.status_code == 401
    
    # Correct password -> 200
    with patch("mirrordash_core.features.settings.system_settings.get_available_resolutions", new_callable=AsyncMock) as mock_res:
        mock_res.return_value = ["1920x1080"]
        response = client.get("/admin/system", headers={"X-API-Key": "secret"})
        assert response.status_code == 200

@patch("mirrordash_core.features.settings.system_settings.save_config")
@patch("mirrordash_core.features.settings.system_settings.apply_system_settings", new_callable=AsyncMock)
@patch("mirrordash_core.features.settings.ssh.set_ssh_status", new_callable=AsyncMock)
def test_update_system_settings_success(mock_set_ssh, mock_apply, mock_save, client):
    
    payload = {
        "rotation": "left",
        "resolution": "1080p",
        "brightness": 75,
        "volume": 50,
        "ssh": False,  # explicitly disable SSH so no password is required
        "display_control": {
            "mode": "manual",
            "interval": {"start": "07:00", "end": "22:00"},
            "pir": {"pin": 18, "timeout_minutes": 5},
            "button": {"pin": 23}
        }
    }
    
    response = client.post("/admin/system", json=payload, headers={"X-API-Key": "secret"})
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    
    mock_save.assert_called_once()
    saved_cfg = mock_save.call_args[0][0]
    assert saved_cfg["system"]["rotation"] == "left"
    assert saved_cfg["system"]["brightness"] == 75

def test_update_system_settings_invalid_inputs(client):
    
    headers = {"X-API-Key": "secret"}
    
    # Invalid rotation
    r = client.post("/admin/system", json={"rotation": "upside_down"}, headers=headers)
    assert r.status_code == 400
    
    # Out of bounds brightness
    r = client.post("/admin/system", json={"brightness": 5}, headers=headers)
    assert r.status_code == 400
    r = client.post("/admin/system", json={"brightness": 105}, headers=headers)
    assert r.status_code == 400

    # Out of bounds volume
    r = client.post("/admin/system", json={"volume": -5}, headers=headers)
    assert r.status_code == 400
    r = client.post("/admin/system", json={"volume": 105}, headers=headers)
    assert r.status_code == 400

def test_update_screen_state(client):
    # This route is unauthenticated (e.g. for Home Assistant)
    with patch("mirrordash_core.features.power.display_power.display_power_manager") as manager:
        r = client.post("/admin/screen", json={"state": "on"})
        assert r.status_code == 200 and r.json()["status"] == "success"
        manager.wake.assert_called_once_with(None)  # the configured screen timeout

        assert client.post("/admin/screen", json={"state": "on", "timeout_minutes": 2}).status_code == 200
        manager.wake.assert_called_with(2)

        assert client.post("/admin/screen", json={"state": "off"}).status_code == 200
        manager.turn_off.assert_called_once_with()

    assert client.post("/admin/screen", json={"state": "maybe"}).status_code == 400
    assert client.post("/admin/screen", json={"state": "on", "timeout_minutes": 0}).status_code == 400
    assert client.post("/admin/screen", json={"state": "on", "timeout_minutes": "5"}).status_code == 400

def test_mirror_page_hears_the_version_first(client):
    """The kiosk reloads itself when the version it hears differs from the one it was loaded with."""
    from mirrordash_core.screen import manager
    manager.latest_messages = {"clock": {"module": "clock", "position": "top_left", "html": "<p>12:00</p>"}}
    with patch("mirrordash_core.features.kiosk.routes.get_core_version", return_value="1.2.3"), \
         TestClient(app, client=("127.0.0.1", 50000)).websocket_connect("/ws") as ws:
        assert ws.receive_json() == {"type": "hello", "version": "1.2.3", "boot_id": BOOT_ID, "online": True,
                                    "video_is_playing": False, "error": False}
        assert ws.receive_json()["type"] == "screen"  # privacy mode before any card
        assert ws.receive_json()["module"] == "clock"  # then the modules, as before
    manager.latest_messages = {}


def test_reload_screen_button(client):
    with patch("mirrordash_core.screen.manager.broadcast", new_callable=AsyncMock) as broadcast:
        r = client.post("/admin/panels/system/reload-screen", headers={"X-API-Key": "secret"})
    assert r.status_code == 200
    broadcast.assert_awaited_once_with({"action": "reload"})
    assert client.post("/admin/panels/system/reload-screen").status_code == 401


@patch("mirrordash_core.features.kiosk.routes.load_translations", return_value={"title": "Clock Module Title"})
@patch("mirrordash_core.features.kiosk.routes.find_entry_point", return_value=SimpleNamespace(module="mirrordash_clock.plugin"))
@patch("mirrordash_core.features.kiosk.routes.load_config", return_value={"modules": {"mirrordash_clock": {"position": "top_right"}}})
@patch("mirrordash_core.features.kiosk.routes.module_host")
def test_public_active_modules_endpoint(mock_host, mock_config, mock_ep, mock_translations, client):
    """The title comes from the module's translations, read as files (the core runs no module code)."""
    mock_host.running = ["mirrordash_clock"]

    r = client.get("/api/active-modules")
    assert r.status_code == 200
    data = r.json()
    assert "modules" in data
    assert len(data["modules"]) == 1
    assert data["modules"][0]["name"] == "mirrordash_clock"
    assert data["modules"][0]["position"] == "top_right"
    assert data["modules"][0]["title"] == "Clock Module Title"

def test_config_positions_validation():
    from mirrordash_core.features.modules.schema import validate_config
    for pos in ["top_center", "middle_left", "middle_right", "bottom_center"]:
        validate_config({"modules": {"mirrordash-clock": {"enabled": True, "position": pos}}})
    with pytest.raises(ValueError, match="invalid position"):
        validate_config({"modules": {"mirrordash-clock": {"enabled": True, "position": "middle_top"}}})

@patch("mirrordash_core.features.modules.service.load_config")
@patch("mirrordash_core.features.modules.service.save_config")
def test_uninstall_module_success(mock_save, mock_load, module_site, client):
    config = MOCK_CONFIG.copy()
    config["modules"] = {"mirrordash-clock": {"enabled": True, "position": "top_left"}}
    mock_load.return_value = config

    response = call(uninstall_module, "mirrordash-clock")
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    # Assert that config was saved and clock module deleted
    mock_save.assert_called_once()
    saved_config = mock_save.call_args[0][0]
    assert "mirrordash-clock" not in saved_config["modules"]

    # Uninstalled from the module site, by the module host (ARCHITECTURE #41)
    assert module_site.calls == [("pip", "uninstall", "-y", "mirrordash-clock")] and module_site.kept

@patch("mirrordash_core.features.modules.service.load_config")
def test_uninstall_module_invalid_name(mock_load, client):
    mock_load.return_value = MOCK_CONFIG
    response = call(uninstall_module, "invalid; rm -rf /")
    assert response.status_code == 400
    assert "Invalid package name" in response.json()["detail"]


# ---------------------------------------------------------------------------
# SSH Password Enforcement Tests
# ---------------------------------------------------------------------------

SYSTEM_PAYLOAD_BASE = {
    "rotation": "normal",
    "resolution": "auto",
    "brightness": 80,
    "volume": 60,
    "display_control": {
        "mode": "manual",
        "interval": {"start": "07:00", "end": "22:00"},
        "pir": {"pin": 18, "timeout_minutes": 5},
        "button": {"pin": 23}
    }
}


@patch("mirrordash_core.features.settings.system_settings.save_config")
@patch("mirrordash_core.features.settings.system_settings.apply_system_settings", new_callable=AsyncMock)
@patch("mirrordash_core.features.settings.ssh.get_ssh_status", new_callable=AsyncMock)
def test_enable_ssh_without_password_rejected(
    mock_get_ssh, mock_apply, mock_save, client
):
    """Enabling SSH without providing a password must return 400."""
    mock_get_ssh.return_value = False
    headers = {"X-API-Key": "secret"}
    payload = {**SYSTEM_PAYLOAD_BASE, "ssh": True}

    response = client.post("/admin/system", json=payload, headers=headers)
    assert response.status_code == 400
    assert "password" in response.json()["detail"].lower()


@patch("mirrordash_core.features.settings.system_settings.save_config")
@patch("mirrordash_core.features.settings.system_settings.apply_system_settings", new_callable=AsyncMock)
@patch("mirrordash_core.features.settings.ssh.get_ssh_status", new_callable=AsyncMock)
def test_enable_ssh_with_short_password_rejected(
    mock_get_ssh, mock_apply, mock_save, client
):
    """Enabling SSH with a password shorter than 8 chars must return 400."""
    mock_get_ssh.return_value = False
    headers = {"X-API-Key": "secret"}
    payload = {**SYSTEM_PAYLOAD_BASE, "ssh": True, "pi_password": "short"}

    response = client.post("/admin/system", json=payload, headers=headers)
    assert response.status_code == 400
    assert "password" in response.json()["detail"].lower()


@patch("mirrordash_core.features.settings.system_settings.save_config")
@patch("mirrordash_core.features.settings.system_settings.apply_system_settings", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.asyncio.create_subprocess_exec")
@patch("mirrordash_core.features.settings.ssh.set_ssh_status", new_callable=AsyncMock)
@patch("mirrordash_core.features.settings.ssh.get_ssh_status", new_callable=AsyncMock)
def test_enable_ssh_with_valid_password_runs_the_pi_password_helper(
    mock_get_ssh, mock_set_ssh, mock_subproc, mock_apply,
    mock_save, client
):
    """Enabling SSH with a valid password hashes it, applies the hash for pi and enables SSH."""
    mock_get_ssh.return_value = False
    headers = {"X-API-Key": "secret"}
    payload = {**SYSTEM_PAYLOAD_BASE, "ssh": True, "pi_password": "SecurePass1!"}

    # Mock subprocesses success (first openssl, then the pi password helper)
    mock_process = MagicMock()
    mock_process.returncode = 0
    mock_process.communicate = AsyncMock(side_effect=[(b"$6$salt$hash\n", b""), (b"", b"")])
    mock_subproc.return_value = mock_process

    response = client.post("/admin/system", json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    # Verify both openssl and the helper were called
    assert mock_subproc.call_count == 2
    mock_subproc.assert_any_call(
        "sudo", "-n", "/usr/local/bin/mirrordash-pi-password",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    mock_subproc.assert_any_call(
        "openssl", "passwd", "-6", "-stdin",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    # Verify both communicates were called
    assert mock_process.communicate.call_count == 2
    mock_process.communicate.assert_any_call(input=b"$6$salt$hash\n")
    mock_process.communicate.assert_any_call(input=b"SecurePass1!")


@patch("mirrordash_core.features.settings.system_settings.save_config")
@patch("mirrordash_core.features.settings.system_settings.apply_system_settings", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.asyncio.create_subprocess_exec")
@patch("mirrordash_core.features.settings.ssh.set_ssh_status", new_callable=AsyncMock)
@patch("mirrordash_core.features.settings.ssh.get_ssh_status", new_callable=AsyncMock)
def test_disable_ssh_does_not_run_the_pi_password_helper(
    mock_get_ssh, mock_set_ssh, mock_subproc, mock_apply,
    mock_save, client
):
    """Disabling SSH must NOT run the pi password helper regardless of pi_password field."""
    mock_get_ssh.return_value = True
    headers = {"X-API-Key": "secret"}
    payload = {**SYSTEM_PAYLOAD_BASE, "ssh": False}

    response = client.post("/admin/system", json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    # the pi password helper must NOT have been run when disabling SSH
    mock_subproc.assert_not_called()


@patch("mirrordash_core.features.settings.system_settings.save_config")
@patch("mirrordash_core.features.settings.system_settings.apply_system_settings", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.asyncio.create_subprocess_exec")
@patch("mirrordash_core.features.settings.ssh.set_ssh_status", new_callable=AsyncMock)
@patch("mirrordash_core.features.settings.ssh.get_ssh_status", new_callable=AsyncMock)
def test_ssh_already_enabled_does_not_require_password(
    mock_get_ssh, mock_set_ssh, mock_subproc, mock_apply,
    mock_save, client
):
    """If SSH is already enabled, saving settings with SSH enabled does not require a password."""
    mock_get_ssh.return_value = True
    headers = {"X-API-Key": "secret"}
    payload = {**SYSTEM_PAYLOAD_BASE, "ssh": True}  # True but no password provided

    response = client.post("/admin/system", json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    # the pi password helper must NOT have been run
    mock_subproc.assert_not_called()


@patch("mirrordash_core.features.modules.discover.scan_community_modules_now", new_callable=AsyncMock)
@patch("mirrordash_core.features.modules.service.load_config")
def test_list_community_modules(mock_load, mock_scan, client):
    import mirrordash_core.features.modules.discover as adm_mods
    mock_load.return_value = MOCK_CONFIG
    adm_mods.LAST_SCAN_TIMESTAMP = None
    async def scan():
        adm_mods.DISCOVERED_COMMUNITY_MODULES = [{"name": "mirrordash-clock", "install_name": "git+https://github.com/Menturan/mirrordash-clock.git"}]
        adm_mods.LAST_SCAN_TIMESTAMP = "now"
    mock_scan.side_effect = scan
    headers = {"X-API-Key": "secret"}
    response = client.get("/admin/community-modules", headers=headers)
    assert response.status_code == 200
    modules = response.json()
    assert isinstance(modules, list)
    assert len(modules) > 0
    assert any(m["name"] == "mirrordash-clock" for m in modules)


def test_get_globals_schema():
    response = call(get_globals_schema)
    assert response.status_code == 200
    schema = response.json()
    assert isinstance(schema, dict)
    assert schema["title"] == "Global settings"
    assert "properties" in schema
    language = schema["properties"]["language"]
    assert dict(zip(language["enum"], language["enum_titles"], strict=True))["sv"] == "Swedish"
    assert len(language["enum"]) > 100  # every language babel knows, not a short fallback list


# ---------------------------------------------------------------------------
# Core self-update tests
# ---------------------------------------------------------------------------

# A newer MirrorDash on the Python already running (update_core asks PyPI first)
SAME_PYTHON = {"update_available": True, "needs_python": None, "latest_version": "1.1.0"}

@patch("mirrordash_core.features.updates.service.load_config")
@patch("mirrordash_core.features.updates.service.asyncio.to_thread", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.get_core_version", return_value="1.0.0")
def test_core_update_check_up_to_date(mock_version, mock_to_thread, mock_load, client):
    """Core update check returns update_available=False when versions match."""
    mock_load.return_value = MOCK_CONFIG
    mock_to_thread.return_value = ("1.0.0", ">=3.14")  # PyPI returns same version

    response = call(check_core_update)
    assert response.status_code == 200
    data = response.json()
    assert data["current_version"] == "1.0.0"
    assert data["latest_version"] == "1.0.0"
    assert data["update_available"] is False


@patch("mirrordash_core.features.updates.service.load_config")
@patch("mirrordash_core.features.updates.service.asyncio.to_thread", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.get_core_version", return_value="1.0.0")
def test_core_update_check_update_available(mock_version, mock_to_thread, mock_load, client):
    """Core update check returns update_available=True when PyPI has a newer version."""
    mock_load.return_value = MOCK_CONFIG
    mock_to_thread.return_value = ("1.2.0", ">=3.14")  # PyPI has a newer version

    response = call(check_core_update)
    assert response.status_code == 200
    data = response.json()
    assert data["current_version"] == "1.0.0"
    assert data["latest_version"] == "1.2.0"
    assert data["update_available"] is True


@patch("mirrordash_core.features.updates.service.load_config")
@patch("mirrordash_core.features.updates.service.asyncio.to_thread", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.get_core_version", return_value="1.0.0")
def test_core_update_check_pypi_error(mock_version, mock_to_thread, mock_load, client):
    """Core update check returns 502 when PyPI is unreachable."""
    mock_load.return_value = MOCK_CONFIG
    mock_to_thread.side_effect = RuntimeError("PyPI request failed: connection timeout")

    response = call(check_core_update)
    assert response.status_code == 502
    assert "PyPI request failed" in response.json()["detail"]


@patch("mirrordash_core.features.updates.service.check_core_update", new=AsyncMock(return_value=SAME_PYTHON))
@patch("mirrordash_core.features.updates.service.load_config")
@patch("mirrordash_core.features.updates.service.run_restart", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.asyncio.create_subprocess_exec", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.run_in_background", side_effect=lambda coro: coro.close())
@patch("mirrordash_core.features.updates.service.get_core_version", return_value="1.0.0")
@pytest.mark.parametrize("prerelease", [False, True])
def test_core_update_success(mock_version, mock_create_task, mock_exec, mock_restart,
                              mock_load, prerelease, client):
    """POST /admin/core-update succeeds, triggers restart, and installs test versions only when opted in."""
    mock_load.return_value = {**MOCK_CONFIG, "system": {**MOCK_CONFIG.get("system", {}), "prerelease": prerelease}}

    def proc(stdout):
        p = MagicMock(returncode=0)
        p.communicate = AsyncMock(return_value=(stdout, b""))
        return p
    mock_exec.side_effect = [proc(b""), proc(b"1.1.0rc1\n")]  # uv install, then the installed version

    response = call(update_core)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "Restarting" in data["message"]
    mock_create_task.assert_called_once()
    install = mock_exec.call_args_list[0].args
    assert ("--prerelease=explicit" in install) is prerelease
    assert ("mirrordash==1.1.0" in install) is prerelease  # the pin is what lets a test version in, not its dependencies
    assert "--prerelease=allow" not in install
    assert install[install.index("--refresh-package") + 1] == "mirrordash"  # a fresh index, not uv's cache


@patch("mirrordash_core.features.updates.service.check_core_update", new=AsyncMock(return_value=SAME_PYTHON))
@patch("mirrordash_core.features.updates.service.load_config")
@patch("mirrordash_core.features.updates.service.asyncio.create_subprocess_exec", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.run_in_background", side_effect=lambda coro: coro.close())
@patch("mirrordash_core.features.updates.service.get_core_version", return_value="1.0.0")
def test_core_update_without_a_newer_version_doesnt_restart(mock_version, mock_create_task, mock_exec,
                                                           mock_load, client):
    """uv also succeeds when PyPI's index doesn't show the new version yet: no restart, a clear message."""
    mock_load.return_value = MOCK_CONFIG
    def proc(stdout):
        p = MagicMock(returncode=0)
        p.communicate = AsyncMock(return_value=(stdout, b""))
        return p
    mock_exec.side_effect = [proc(b""), proc(b"1.0.0\n")]

    response = call(update_core)
    assert response.status_code == 409
    assert "isn't available yet" in response.json()["detail"]
    mock_create_task.assert_not_called()


@patch("mirrordash_core.features.updates.service.load_config", return_value={"system": {"prerelease": True}})
@patch("mirrordash_core.features.updates.service.run_in_background", side_effect=lambda coro: coro.close())
@pytest.mark.parametrize("needs_python", [None, "3.15"])
@pytest.mark.parametrize("err, status, says", [
    # uv's own words on a mirror, 85 s after the upload (2026-12-28)
    ("error: No solution found when resolving dependencies\n  cause: Because there is no version of mirrordash==1.1.0 "
     "and you require mirrordash==1.1.0, we can conclude that your requirements are unsatisfiable.", 409, "isn't available yet"),
    ("error: No solution found\n  cause: there is no version of fastapi==9 and mirrordash==1.1.0 needs it", 500, "fastapi==9"),
])
def test_a_pinned_version_the_index_doesnt_list_yet_says_to_try_again(mock_background, mock_load, err, status, says, needs_python, client):
    """The update check sees a version before the index uv installs from does; any other failure keeps uv's words."""
    from mirrordash_core.features.updates import service
    info = {**SAME_PYTHON, "needs_python": needs_python}
    with patch.object(service, "check_core_update", AsyncMock(return_value=info)), \
         patch.object(service, "run", AsyncMock(return_value=(0, "", ""))), \
         patch.object(service, "uv_pip", AsyncMock(return_value=(1, "", err))), \
         patch("mirrordash_core.features.modules.client.module_host", MagicMock()), \
         patch("mirrordash_core.features.modules.installed.installed_modules", return_value=[]):
        response = call(service.update_core)
    assert response.status_code == status and says in response.json()["detail"]
    mock_background.assert_not_called()


@patch("mirrordash_core.features.updates.service.check_core_update", new=AsyncMock(return_value=SAME_PYTHON))
@patch("mirrordash_core.features.updates.service.load_config")
@patch("mirrordash_core.features.updates.service.asyncio.create_subprocess_exec", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.run_in_background", side_effect=lambda coro: coro.close())
@patch("mirrordash_core.features.updates.service.get_core_version", return_value="1.0.0")
def test_core_update_failure(mock_version, mock_create_task, mock_exec,
                              mock_load, client):
    """POST /admin/core-update returns 500 when uv pip install fails."""
    mock_load.return_value = MOCK_CONFIG

    mock_proc = MagicMock()
    mock_proc.returncode = 1
    mock_proc.communicate = AsyncMock(return_value=(b"", b"pip install failed"))
    mock_exec.return_value = mock_proc

    response = call(update_core)
    assert response.status_code == 500
    assert "Update failed" in response.json()["detail"]
    mock_create_task.assert_not_called()


def test_version_key_orders_pre_releases_below_their_release():
    from mirrordash_core.config import version_key
    ordered = ["0.4.0", "0.5.0a1", "0.5.0b2", "0.5.0rc1", "0.5.0rc2", "0.5.0", "v0.5.1", "0.10.0"]
    assert sorted(reversed(ordered), key=version_key) == ordered
    assert version_key("0.5.0-rc1") == version_key("0.5.0rc1")
    assert version_key("unknown") < version_key("0.0.1")
    assert version_key("0.5.0.dev1") < version_key("0.5.0a1") and version_key("0.5.0.post1") > version_key("0.5.0")


def test_package_key_names_a_module_by_its_package():
    from mirrordash_core.features.modules.package_names import package_key
    assert package_key("Mirrordash_Clock[extra]>=1.2; python_version>'3'") == "mirrordash-clock"
    assert package_key("git+https://github.com/a/MirrorDash.News.git@v1.0") == "mirrordash-news"
    assert package_key("not a requirement!") is None


@pytest.mark.parametrize("prerelease, expected", [(False, "0.4.0"), (True, "0.5.0rc1")])
@patch("mirrordash_core.features.updates.service.get_core_version", return_value="0.4.0")
def test_core_update_check_offers_test_versions_only_when_opted_in(mock_version, prerelease, expected, client):
    """With "Test versions" on, the newest pre-release on PyPI is offered; otherwise only final releases."""
    pypi = {"info": {"version": "0.4.0"},
            "releases": {"0.3.9": [{}], "0.4.0": [{}], "0.5.0rc1": [{}], "0.6.0rc1": []}}  # no files: never offered
    response_body = MagicMock()
    response_body.__enter__.return_value.read.return_value = json.dumps(pypi).encode()
    config = {**MOCK_CONFIG, "system": {**MOCK_CONFIG.get("system", {}), "prerelease": prerelease}}
    with patch("mirrordash_core.features.updates.service.load_config", return_value=config), \
         patch("mirrordash_core.features.updates.service.urllib.request.urlopen", return_value=response_body):
        data = call(check_core_update).json()
    assert data["latest_version"] == expected
    assert data["update_available"] is prerelease


@patch("shutil.disk_usage")
def test_disk_usage_success(mock_disk_usage, client):
    """get_disk_usage returns correct calculated metrics."""
    mock_disk_usage.return_value = (10000000000, 3000000000, 7000000000)

    response = call(get_disk_usage)
    assert response.status_code == 200

    data = response.json()
    assert data["total_bytes"] == 10000000000
    assert data["used_bytes"] == 3000000000
    assert data["free_bytes"] == 7000000000
    assert data["percent_used"] == 30.0
    mock_disk_usage.assert_called_once_with("/")


@patch("mirrordash_core.features.updates.service.load_config")
@patch("mirrordash_core.features.updates.service.run_restart", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.asyncio.create_subprocess_exec", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.run_in_background", side_effect=lambda coro: coro.close())
@patch("mirrordash_core.features.updates.service.get_core_version", return_value="1.0.0")
@patch("mirrordash_core.venv.prepare_venv_next", new_callable=AsyncMock)
@patch("mirrordash_core.venv.commit_venv_next", new_callable=AsyncMock)
@patch("mirrordash_core.venv.revert_venv_next", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.get_venv_paths", return_value=(Path("/old/venv"), None, None))
def test_rebuild_venv_success(mock_paths, mock_revert, mock_commit, mock_prepare, mock_version,
                               mock_create_task, mock_exec, mock_restart,
                               mock_load, client):
    """POST /admin/rebuild-venv succeeds, rebuilds venv, and triggers restart."""
    mock_load.return_value = MOCK_CONFIG
    from pathlib import Path
    mock_prepare.return_value = (Path("/storage/mirrordash/venv_a"), Path("/storage/mirrordash/venv_b"))

    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.communicate = AsyncMock(return_value=(b"", b""))
    mock_exec.return_value = mock_proc

    response = call(rebuild_venv)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "rebuilt successfully" in data["message"]
    mock_prepare.assert_awaited_once_with(force_clean=True, python=None)
    mock_commit.assert_awaited_once_with(Path("/storage/mirrordash/venv_a"), Path("/storage/mirrordash/venv_b"))
    mock_create_task.assert_called_once()


REBUILD_MODULES = [
    {"name": "mirrordash_news", "package_name": "mirrordash-news", "version": "1.2.0", "type": "pypi"},
    {"name": "mirrordash_calendar", "package_name": "mirrordash-calendar", "version": "0.3.0", "type": "pypi",
     "source": "git+https://github.com/someone/mirrordash-calendar@abc123"},
]


@patch("mirrordash_core.features.updates.service.run_restart", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.run_in_background", side_effect=lambda coro: coro.close())
@patch("mirrordash_core.features.updates.service.get_core_version", return_value="1.0.0")
@patch("mirrordash_core.venv.prepare_venv_next", new_callable=AsyncMock)
@patch("mirrordash_core.venv.commit_venv_next", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.get_venv_paths", return_value=(Path("/old/venv"), None, None))
def test_rebuild_venv_installs_the_core_only(mock_paths, mock_commit, mock_prepare, mock_version,
                                             mock_create_task, mock_restart, module_site):
    """The modules aren't in the core's venv (the module site, ARCHITECTURE #41): a rebuild installs
    MirrorDash alone and leaves them as they are."""
    from pathlib import Path
    mock_prepare.return_value = (Path("/storage/mirrordash/venv_a"), Path("/storage/mirrordash/venv_b"))
    installed = []

    async def fake_uv_pip(python, command, *args):
        installed.append(args[-1])
        return 0, "", ""

    with patch("mirrordash_core.features.updates.service.uv_pip", side_effect=fake_uv_pip):
        response = call(rebuild_venv)
    assert response.status_code == 200 and installed == ["mirrordash==1.0.0"]
    assert module_site.calls == [] and module_site.kept is None
    mock_commit.assert_awaited_once()


@patch("mirrordash_core.features.hardware.routes.load_config")
@patch("mirrordash_core.features.hardware.routes.get_available_resolutions", new_callable=AsyncMock)
def test_get_panel_system(mock_res, mock_load, client):
    mock_load.return_value = MOCK_CONFIG
    mock_res.return_value = ["1920x1080"]
    headers = {"X-API-Key": "secret"}
    
    response = client.get("/admin/panels/system", headers=headers)
    assert response.status_code == 200
    assert "sys-rotation" in response.text
    assert "sys-ssh" not in response.text  # SSH lives in Settings › Developer


@patch("mirrordash_core.features.settings.system_settings.save_config")
@patch("mirrordash_core.features.settings.system_settings.apply_system_settings", new_callable=AsyncMock)
@patch("mirrordash_core.features.settings.ssh.set_ssh_status", new_callable=AsyncMock)
def test_save_system_settings_route_flat_conversion(mock_set_ssh, mock_apply, mock_save, client):
    headers = {"X-API-Key": "secret"}
    
    # Send flat data with start_h/start_m/end_h/end_m
    form_data = {
        "brightness": "70",
        "volume": "60",
        "rotation": "left",
        "resolution": "auto",
        "auto_update_modules": "true",
        "display_control[mode]": "interval",
        "display_control[interval][start_h]": "8",
        "display_control[interval][start_m]": "15",
        "display_control[interval][end_h]": "22",
        "display_control[interval][end_m]": "45"
    }
    
    response = client.post("/admin/panels/system/save", data=form_data, headers=headers)
    assert response.status_code == 200
    assert "Saved." in response.headers["HX-Trigger-After-Swap"]
    
    mock_save.assert_called_once()
    saved_cfg = mock_save.call_args[0][0]
    assert saved_cfg["system"]["brightness"] == 70
    assert saved_cfg["system"]["volume"] == 60
    assert saved_cfg["system"]["rotation"] == "left"
    assert saved_cfg["system"]["auto_update_modules"] is True  # the checkbox's "true", as a bool
    assert saved_cfg["system"]["display_control"]["interval"]["start"] == "08:15"
    assert saved_cfg["system"]["display_control"]["interval"]["end"] == "22:45"


# ---------------------------------------------------------------------------
# GitHub Module Scanning and Enforcements Tests
# ---------------------------------------------------------------------------

@patch("mirrordash_core.features.modules.service.urllib.request.urlopen")
@patch("mirrordash_core.features.modules.service.load_config")
def test_scan_lists_github_modules_with_one_request(mock_load, mock_urlopen, client):
    """GitHub allows 60 unauthenticated requests an hour per IP, shared by the home network: the
    scan makes one (the search); the release is looked up when a module is installed."""
    mock_load.return_value = MOCK_CONFIG
    search = {"items": [
        {"name": "mirrordash-weather", "owner": {"login": "u"}, "html_url": "https://github.com/u/mirrordash-weather", "description": "Weather"},
        {"name": "mirrordash-calendar", "owner": {"login": "u"}, "html_url": "https://github.com/u/mirrordash-calendar", "description": None},
        {"name": "MirrorDashboard", "owner": {"login": "x"}, "html_url": "https://github.com/x/MirrorDashboard", "description": "not a module"},
    ]}
    github_urls = []

    def urlopen(req, *args, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else req
        resp = MagicMock()
        resp.__enter__.return_value = resp
        resp.info.return_value.get.return_value = None
        if "api.github.com" in url:
            github_urls.append(url)
            resp.read.return_value = json.dumps(search).encode()
        else:  # PyPI: no mirrordash-* packages
            resp.read.return_value = b""
        return resp

    mock_urlopen.side_effect = urlopen
    headers = {"X-API-Key": "secret"}
    assert client.post("/admin/community-modules/scan", headers=headers).status_code == 200
    modules = {m["name"]: m for m in client.get("/admin/community-modules", headers=headers).json()}

    assert len(github_urls) == 1 and "search/repositories" in github_urls[0]
    assert "topic:mirrordash-module+mirrordash-+in:name" in github_urls[0]
    assert set(modules) == {"mirrordash-weather", "mirrordash-calendar"}
    assert modules["mirrordash-weather"]["install_name"] == "git+https://github.com/u/mirrordash-weather.git"

    # GitHub refusing (hourly limit): the refresh fails visibly and the earlier list stays
    from urllib.error import HTTPError
    mock_urlopen.side_effect = lambda req, *a, **k: (_ for _ in ()).throw(HTTPError(req.full_url, 403, "rate limit", {}, None)) \
        if "api.github.com" in req.full_url else urlopen(req)
    with pytest.raises(HTTPError):
        client.post("/admin/community-modules/scan", headers=headers)
    assert {m["name"] for m in client.get("/admin/community-modules", headers=headers).json()} == set(modules)


@patch("mirrordash_core.features.modules.service.urllib.request.urlopen")
@patch("mirrordash_core.features.modules.service.load_config")
def test_scan_marks_official_modules_and_no_pypi_package_takes_their_name(mock_load, mock_urlopen, client):
    """Official means GitHub's owner field says Menturan; a PyPI package claiming that repository isn't,
    and one with an official module's name is replaced by the official module (what Install installs)."""
    mock_load.return_value = MOCK_CONFIG
    search = {"items": [
        {"name": "mirrordash-weather", "owner": {"login": "Menturan"}, "html_url": "https://github.com/Menturan/mirrordash-weather"},
        {"name": "mirrordash-tides", "owner": {"login": "someone"}, "html_url": "https://github.com/someone/mirrordash-tides"},
    ]}
    pypi_meta = {"info": {"summary": "x", "project_urls": {"Source": "https://github.com/Menturan/mirrordash-fake"}}}

    def urlopen(req, *args, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else req
        resp = MagicMock()
        resp.__enter__.return_value = resp
        resp.info.return_value.get.return_value = None
        if "api.github.com" in url:
            resp.read.return_value = json.dumps(search).encode()
        elif url.endswith("/simple/"):
            resp.read.return_value = b'<a href="/simple/mirrordash-weather/"></a><a href="/simple/mirrordash-fake/"></a>'
        else:
            resp.read.return_value = json.dumps(pypi_meta).encode()
        return resp

    mock_urlopen.side_effect = urlopen
    headers = {"X-API-Key": "secret"}
    assert client.post("/admin/community-modules/scan", headers=headers).status_code == 200
    modules = {m["name"]: m for m in client.get("/admin/community-modules", headers=headers).json()}

    assert set(modules) == {"mirrordash-weather", "mirrordash-fake", "mirrordash-tides"}
    assert modules["mirrordash-weather"]["official"] and modules["mirrordash-weather"]["source"] == "github"
    assert not modules["mirrordash-fake"]["official"] and not modules["mirrordash-tides"]["official"]


@patch("mirrordash_core.features.modules.service.urllib.request.urlopen")
@patch("mirrordash_core.features.modules.service.run_restart", new_callable=AsyncMock)
def test_install_module_enforce_releases(mock_restart, mock_urlopen, module_site, client):
    # Success case: repo has release
    mock_resp_ok = MagicMock()
    mock_resp_ok.__enter__.return_value = mock_resp_ok
    mock_resp_ok.read.return_value = json.dumps({"tag_name": "v1.0.0"}).encode("utf-8")
    mock_urlopen.return_value = mock_resp_ok
    
    # A module from Discover comes without a tag: it is pinned to the latest release
    payload_ok = {"package_name": "git+https://github.com/user1/mirrordash-widget-ok.git"}
    r1 = call(install_module, **payload_ok)
    assert r1.status_code == 200
    assert module_site.calls == [("pip", "install", "git+https://github.com/user1/mirrordash-widget-ok.git@v1.0.0")]
    # Only a module from MirrorDash's own GitHub account runs its card's scripts on the screen
    with patch("mirrordash_core.features.modules.service.allow_scripts") as allow:
        for name in ("git+https://github.com/Menturan/mirrordash-x.git", "git+https://github.com/menturan-fake/mirrordash-x",
                     "git+https://github.com/user1/mirrordash-x.git@v2", "mirrordash-x"):
            assert call(install_module, package_name=name).status_code == 200
    assert [c.args[1] for c in allow.call_args_list] == [True, False, False, False]

    from urllib.error import HTTPError
    payload_fail = {"package_name": "git+https://github.com/user2/mirrordash-widget-norelease.git"}
    # No release at all
    mock_urlopen.side_effect = HTTPError("url", 404, "Not Found", {}, None)
    r2 = call(install_module, **payload_fail)
    assert r2.status_code == 400
    assert "does not have any official releases" in r2.json()["detail"]
    # GitHub's hourly limit is not reported as "no releases"
    mock_urlopen.side_effect = HTTPError("url", 403, "rate limit exceeded", {}, None)
    r3 = call(install_module, **payload_fail)
    assert r3.status_code == 503
    assert "Try again in an hour" in r3.json()["detail"]


@patch("mirrordash_core.features.modules.service.urllib.request.urlopen")
@patch("mirrordash_core.features.modules.service.run_restart", new_callable=AsyncMock)
def test_only_the_owners_choice_of_modules_runs_scripts_on_the_screen(mock_restart, mock_urlopen, module_site, client):
    """A card's scripts could read the other cards (ARCHITECTURE #41): a module installed from MirrorDash's own
    GitHub runs them, one of that name from anywhere else or uninstalled loses the yes, the owner decides
    for the others; a module in the core's venv (the image's clock) always does."""
    from mirrordash_core.features.modules.module_files import module_site as site
    from mirrordash_core.features.modules.module_files import scripts_allowed
    mock_urlopen.return_value.__enter__.return_value.read.return_value = b'{"tag_name": "v1.0.0"}'
    config = {}
    in_site = SimpleNamespace(dist=SimpleNamespace(locate_file=lambda _: site() / "mirrordash-news"))
    in_venv = SimpleNamespace(dist=SimpleNamespace(locate_file=lambda _: "/venv/lib/python3.14/site-packages"))
    with patch("mirrordash_core.features.modules.service.load_config", return_value=config), \
         patch("mirrordash_core.features.modules.service.save_config"), \
         patch("mirrordash_core.features.modules.routes.load_config", return_value=config), \
         patch("mirrordash_core.features.modules.routes.find_entry_point", return_value=in_site), \
         patch("mirrordash_core.features.modules.routes.module_host.reload_modules", new_callable=AsyncMock):
        for owner, allowed in (("Menturan", True), ("evil", False), ("menturan", True)):
            answer = call(install_module, f"git+https://github.com/{owner}/mirrordash-news.git@v1.0.0")
            assert answer.status_code == 200, answer.json()
            assert scripts_allowed(in_site, config) is allowed
        assert call(uninstall_module, "mirrordash-news").status_code == 200
        assert not scripts_allowed(in_site, config) and scripts_allowed(in_venv, config) and not scripts_allowed(None, config)
        headers = {"X-API-Key": "secret"}
        assert client.post("/admin/panels/modules/scripts/mirrordash_news", data={"on": "true"}, headers=headers).status_code == 200
        assert scripts_allowed(in_site, config)
        assert client.post("/admin/panels/modules/scripts/mirrordash_news", data={"on": "false"}, headers=headers).status_code == 200
        assert not scripts_allowed(in_site, config)


def test_a_module_turned_off_stays_out_of_the_nightly_update(module_site, client):
    """The switch in a module's settings keeps every card of it out of the nightly module update; the
    others with a newer release still go."""
    from mirrordash_core.features.modules import service as modules
    from mirrordash_core.features.modules.module_files import module_site as site
    config = {}
    eps = {name: SimpleNamespace(dist=SimpleNamespace(locate_file=lambda _, n=name: site() / n.replace("_", "-")))
           for name in ("mirrordash_news", "mirrordash_weather")}
    updates = [{"module_name": name, "target": f"{name}@new"} for name in eps]
    headers = {"X-API-Key": "secret"}
    with patch.object(modules, "load_config", return_value=config), patch.object(modules, "save_config"), \
         patch("mirrordash_core.features.modules.routes.load_config", return_value=config), \
         patch("mirrordash_core.features.modules.routes.find_entry_point", side_effect=eps.get), \
         patch.object(modules, "find_entry_point", side_effect=eps.get), \
         patch.object(modules, "module_updates", AsyncMock(return_value=(updates, None))):
        assert client.post("/admin/panels/modules/auto-update/mirrordash_news", data={"on": "false"}, headers=headers).status_code == 200
        assert config["module_auto_update_off"] == ["mirrordash-news"]
        assert asyncio.run(modules.modules_to_auto_update(config)) == updates[1:]
        assert client.post("/admin/panels/modules/auto-update/mirrordash_news", data={"on": "true"}, headers=headers).status_code == 200
        assert asyncio.run(modules.modules_to_auto_update(config)) == updates


@patch("mirrordash_core.fetch.urllib.request.urlopen")
@patch("mirrordash_core.features.modules.module_files.module_entry_points")
def test_check_module_update_github(mock_entry_points, mock_urlopen, client):
    mock_dist = MagicMock()
    direct_url_content = json.dumps({
        "url": "https://github.com/user1/mirrordash-widget-ok",
        "vcs_info": {
            "vcs": "git",
            "commit_id": "oldcommit"
        }
    })
    mock_dist.read_text.return_value = direct_url_content
    mock_dist.name = "mirrordash-widget-ok"
    mock_dist.version = "1.0.0"
    
    mock_ep = MagicMock()
    mock_ep.name = "mirrordash-widget-ok"
    mock_ep.dist = mock_dist
    
    mock_entry_points.return_value = [mock_ep]
    
    headers = {"X-API-Key": "secret"}
    
    # Case 1: Newer release exists (v1.1.0)
    mock_resp_new = MagicMock()
    mock_resp_new.__enter__.return_value = mock_resp_new
    mock_resp_new.read.return_value = json.dumps([{"tag_name": "v1.1.0"}]).encode("utf-8")
    mock_urlopen.return_value = mock_resp_new
    
    r1 = client.get("/admin/panels/modules/check-update/mirrordash-widget-ok", headers=headers)
    assert r1.status_code == 200
    assert "Update to v1.1.0" in r1.text
    
    # Case 2: No newer release (v1.0.0)
    mock_resp_same = MagicMock()
    mock_resp_same.__enter__.return_value = mock_resp_same
    mock_resp_same.read.return_value = json.dumps([{"tag_name": "v1.0.0"}]).encode("utf-8")
    mock_urlopen.return_value = mock_resp_same

    # Within the cache TTL the earlier GitHub answer is reused (no new request per page view)
    calls = mock_urlopen.call_count
    r_cached = client.get("/admin/panels/modules/check-update/mirrordash-widget-ok", headers=headers)
    assert "Update to v1.1.0" in r_cached.text
    assert mock_urlopen.call_count == calls

    from mirrordash_core import fetch
    fetch._remote_json_cache.clear()
    r2 = client.get("/admin/panels/modules/check-update/mirrordash-widget-ok", headers=headers)
    assert r2.status_code == 200
    assert r2.text == ""

    # Installed from the latest release tag: up to date, even if the package version lags the tag
    mock_dist.version = "0.1.0"
    mock_dist.read_text.return_value = json.dumps({
        "url": "https://github.com/user1/mirrordash-widget-ok",
        "vcs_info": {"vcs": "git", "commit_id": "abc", "requested_revision": "v1.0.0"}})
    r3 = client.get("/admin/panels/modules/check-update/mirrordash-widget-ok", headers=headers)
    assert r3.text == ""


@patch("mirrordash_core.features.modules.service.urllib.request.urlopen")
def test_get_panel_and_discover_modules(mock_urlopen, client):
    import mirrordash_core.features.modules.discover as adm_mods
    adm_mods.LAST_SCAN_TIMESTAMP = None
    adm_mods._LAST_LAZY_SCAN = float("-inf")
    adm_mods.DISCOVERED_COMMUNITY_MODULES = []
    
    headers = {"X-API-Key": "secret"}
    
    # 1. Test get_panel_modules (loads instantly, doesn't query github/pypi community modules)
    r1 = client.get("/admin/panels/modules", headers=headers)
    assert r1.status_code == 200
    assert "Loading modules…" in r1.text
    
    # 2. Test get_discover_modules (async HTMX endpoint)
    def urlopen_mock(req, *args, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        resp = MagicMock()
        resp.__enter__.return_value = resp
        if "pypi.org/simple" in url:
            resp.read.return_value = b""
            resp.info.return_value.get.return_value = None
        elif "api.github.com/search" in url:
            resp.read.return_value = json.dumps({
                "items": [
                    {
                        "name": "mirrordash-test-widget",
                        "owner": {"login": "testowner"},
                        "html_url": "https://github.com/testowner/mirrordash-test-widget",
                        "description": "Test community widget description",
                        "stargazers_count": 7
                    },
                    {   # installed already (its entry point is mirrordash_clock): not offered again
                        "name": "mirrordash-clock",
                        "owner": {"login": "testowner"},
                        "html_url": "https://github.com/testowner/mirrordash-clock",
                    }
                ]
            }).encode("utf-8")
        elif "releases/latest" in url:
            resp.read.return_value = json.dumps({"tag_name": "v1.2.3"}).encode("utf-8")
        else:
            resp.read.return_value = b""
        return resp

    mock_urlopen.side_effect = urlopen_mock
    
    installed = {"modules": {"mirrordash_clock": {"package_name": "mirrordash-clock"}}}
    with patch("mirrordash_core.features.modules.routes.list_modules", AsyncMock(return_value=installed)):
        r2 = client.get("/admin/panels/modules/discover", headers=headers)
    assert r2.status_code == 200
    assert "mirrordash-clock" not in r2.text
    assert "mirrordash-test-widget" in r2.text
    # The details come from the search response itself: no request per module
    assert "https://raw.githubusercontent.com/testowner/mirrordash-test-widget/HEAD/screenshot.png" in r2.text
    assert "<dd>testowner</dd>" in r2.text and "<dd>7</dd>" in r2.text
    assert 'href="https://github.com/testowner/mirrordash-test-widget#readme"' in r2.text
    assert "Test community widget description" in r2.text


def test_modules_map_switches_each_instance(client):
    cfg = {"modules": {"mirrordash-clock": {"position": "top_left"},
                       "mirrordash-clock-2": {"module": "mirrordash-clock", "position": "bottom_right", "enabled": False},
                       "mirrordash_gone": {"position": "middle_left"}}}
    clock = SimpleNamespace(name="mirrordash_clock", dist=None)
    with patch("mirrordash_core.features.modules.service.load_config", return_value=cfg), \
         patch("mirrordash_core.features.modules.service.find_entry_point",
               side_effect=lambda name, eps: None if "gone" in name else clock), \
         patch("mirrordash_core.features.modules.routes.list_modules", AsyncMock(return_value={"modules": {}})):
        html = client.get("/admin/panels/modules", headers={"X-API-Key": "secret"}).text
    # Each instance's switch flips that instance, and shows whether it is on
    for inst, on in (("mirrordash-clock", True), ("mirrordash-clock-2", False)):
        url = html.index(f"/admin/panels/modules/config/mirrordash_clock/toggle?instance_id={inst}")
        assert ("checked" in html[html.rindex("<input", 0, url):url]) == on
    assert "Clock 2" in html
    # An instance whose module is gone can still be removed from the mirror
    assert 'hx-post="/admin/panels/modules/config/mirrordash_gone/remove?instance_id=mirrordash_gone"' in html


def test_modules_map_shows_a_layer_band_only_when_a_module_is_there(client):
    def map_html(cfg):
        clock = SimpleNamespace(name="mirrordash_clock", dist=None)
        with patch("mirrordash_core.features.modules.service.load_config", return_value=cfg), \
             patch("mirrordash_core.features.modules.service.find_entry_point", return_value=clock), \
             patch("mirrordash_core.features.modules.routes.list_modules", AsyncMock(return_value={"modules": {}})):
            return client.get("/admin/panels/modules", headers={"X-API-Key": "secret"}).text
    plain = map_html({"modules": {"mirrordash-clock": {"position": "top_left"}}})
    assert ">Top<" in plain and ">In front<" not in plain and ">Behind<" not in plain
    layered = map_html({"modules": {"mirrordash-clock": {"position": "background"}}})
    assert ">Behind<" in layered and ">In front<" not in layered
    assert 'aria-label="Clock settings, background"' in layered


def test_github_repo_from_install_urls():
    from mirrordash_core.features.modules.service import github_repo, github_screenshot
    assert github_repo("https://github.com/o/mirrordash-x.git") == "https://github.com/o/mirrordash-x"
    assert github_repo("https://github.com/o/mirrordash-x/") == "https://github.com/o/mirrordash-x"
    assert github_repo("file:///home/me/mirrordash-x") is None  # a local install has no screenshot
    assert github_screenshot(None) is None
    from mirrordash_core.features.modules.service import github_owner_repo
    # What install and update are given: a pinned tag, one with a slash, ".git" inside a name
    assert github_owner_repo("git+https://github.com/Menturan/mirrordash-x.git@v1.0") == ("Menturan", "mirrordash-x")
    assert github_owner_repo("git+https://github.com/o/mirrordash-x@feature/y") == ("o", "mirrordash-x")
    assert github_owner_repo("https://github.com/o/x.github.io") == ("o", "x.github.io")
    assert github_owner_repo("git+https://github.com/o") is None and github_owner_repo("mirrordash-x") is None


def test_config_migration():
    from mirrordash_core.config import migrate_config
    cfg = {
        "modules": {
            "mirrordash-clock": {
                "enabled": True,
                "position": "top_left"
            }
        }
    }
    assert migrate_config(cfg) is True
    assert cfg["modules"]["mirrordash-clock"]["module"] == "mirrordash-clock"
    
    # Running it again should not make changes
    assert migrate_config(cfg) is False


@patch("mirrordash_core.features.modules.schema._installed_module_schemas", return_value={})  # not a clock in the venv
@patch("mirrordash_core.features.modules.routes.get_module_schema", return_value=None)  # a module without a schema
@patch("mirrordash_core.features.modules.routes.find_entry_point", return_value=MagicMock())
@patch("mirrordash_core.features.modules.routes.load_config")
@patch("mirrordash_core.features.modules.routes.save_config")
@patch("mirrordash_core.features.modules.routes.module_host.reload_modules", new_callable=AsyncMock)
def test_save_module_instance_config(mock_reload, mock_save, mock_load, _entry_point, _schema, _installed, client):
    headers = {"X-API-Key": "secret"}
    mock_load.return_value = {
        "globals": {},
        "modules": {}
    }
    
    # Form data prefixing the instance key modules[clock-one]
    payload = {
        "modules[clock-one][position]": "top_right",
        "modules[clock-one][show_seconds]": "true",
        # The Schedule section: the days' hidden blank and the ticked ones, a time picker left blank
        "modules[clock-one][schedule][days]": ["", "mon", "fri"],
        "modules[clock-one][schedule][from]": "06:30",
        "modules[clock-one][schedule][to]": "",
    }

    # Post with instance_id query parameter
    r = client.post("/admin/panels/modules/config/mirrordash-clock/save?instance_id=clock-one", data=payload, headers=headers)
    assert r.status_code == 200
    
    mock_save.assert_called_once()
    saved = mock_save.call_args[0][0]
    assert "clock-one" in saved["modules"]
    assert saved["modules"]["clock-one"]["module"] == "mirrordash-clock"
    assert saved["modules"]["clock-one"]["position"] == "top_right"
    assert saved["modules"]["clock-one"]["enabled"] is True  # a new instance is on
    assert saved["modules"]["clock-one"]["show_seconds"] == "true"  # no schema here: text stays text
    assert saved["modules"]["clock-one"]["schedule"] == {"days": ["mon", "fri"], "from": "06:30", "to": ""}
    payload["modules[clock-one][schedule][days]"] = ""  # none ticked
    client.post("/admin/panels/modules/config/mirrordash-clock/save?instance_id=clock-one", data=payload, headers=headers)
    assert mock_save.call_args[0][0]["modules"]["clock-one"]["schedule"]["days"] == []


@patch("mirrordash_core.features.modules.schema._installed_module_schemas", return_value={})
@patch("mirrordash_core.features.modules.routes.get_module_schema", return_value=None)
@patch("mirrordash_core.features.modules.routes.find_entry_point", return_value=MagicMock())
@patch("mirrordash_core.features.modules.routes.load_config")
@patch("mirrordash_core.features.modules.routes.save_config")
@patch("mirrordash_core.features.modules.routes.module_host.reload_modules", new_callable=AsyncMock)
def test_a_save_keeps_enabled_as_saved_since_the_form_has_no_such_field(mock_reload, mock_save, mock_load, _ep, _schema, _installed, client):
    mock_load.return_value = {"globals": {}, "modules": {"clock-one": {"module": "mirrordash-clock", "enabled": False}}}
    # Even a posted "enabled" is not the owner's way to change it
    payload = {"modules[clock-one][position]": "top_right", "modules[clock-one][enabled]": "true"}
    r = client.post("/admin/panels/modules/config/mirrordash-clock/save?instance_id=clock-one", data=payload, headers={"X-API-Key": "secret"})
    assert r.status_code == 200
    assert mock_save.call_args[0][0]["modules"]["clock-one"]["enabled"] is False


@patch("mirrordash_core.features.modules.routes.load_config")
@patch("mirrordash_core.features.modules.routes.save_config")
@patch("mirrordash_core.features.modules.routes.module_host.reload_modules", new_callable=AsyncMock)
def test_remove_module_instance_config(mock_reload, mock_save, mock_load, client):
    headers = {"X-API-Key": "secret"}
    mock_load.return_value = {
        "globals": {},
        "modules": {
            "clock-one": {"module": "mirrordash-clock", "position": "top_right"},
            "clock-two": {"module": "mirrordash-clock", "position": "bottom_left"}
        }
    }
    
    # Post to remove clock-one
    r = client.post("/admin/panels/modules/config/mirrordash-clock/remove?instance_id=clock-one", headers=headers)
    assert r.status_code == 200
    
    mock_save.assert_called_once()
    saved = mock_save.call_args[0][0]
    assert "clock-one" not in saved["modules"]
    assert "clock-two" in saved["modules"]


@patch("mirrordash_core.features.modules.routes.load_config")
@patch("mirrordash_core.features.modules.instances.save_config")
@patch("mirrordash_core.features.modules.routes.module_host.reload_modules", new_callable=AsyncMock)
def test_toggle_module_instance_config(mock_reload, mock_save, mock_load, client, monkeypatch):
    monkeypatch.setattr("mirrordash_core.features.modules.instances.load_config", mock_load)
    headers = {"X-API-Key": "secret"}
    mock_load.return_value = {
        "globals": {},
        "modules": {
            "clock-one": {"module": "mirrordash-clock", "position": "top_right", "enabled": True},
            "clock-two": {"module": "mirrordash-clock", "position": "bottom_left", "enabled": False}
        }
    }

    # Post to toggle clock-one (True -> False)
    r = client.post("/admin/panels/modules/config/mirrordash-clock/toggle?instance_id=clock-one", headers=headers)
    assert r.status_code == 200
    assert "disabled" in r.headers["HX-Trigger-After-Swap"]

    # Post to toggle clock-two (False -> True)
    r2 = client.post("/admin/panels/modules/config/mirrordash-clock/toggle?instance_id=clock-two", headers=headers)
    assert r2.status_code == 200
    assert "enabled" in r2.headers["HX-Trigger-After-Swap"]

    assert mock_save.call_count == 2

    # First save should have disabled clock-one
    saved_first = mock_save.call_args_list[0][0][0]
    assert saved_first["modules"]["clock-one"]["enabled"] is False

    # Second save should have enabled clock-two
    saved_second = mock_save.call_args_list[1][0][0]
    assert saved_second["modules"]["clock-two"]["enabled"] is True


@patch("mirrordash_core.features.dashboard.telemetry.get_undervoltage_detected", new_callable=AsyncMock)
@patch("mirrordash_core.features.wifi.network.get_wifi_info", new_callable=AsyncMock)
@patch("mirrordash_core.features.dashboard.telemetry.get_ntp_status", new_callable=AsyncMock)
@patch("mirrordash_core.features.dashboard.telemetry.get_ram_usage")
@patch("mirrordash_core.features.dashboard.telemetry.get_uptime_string")
@patch("mirrordash_core.host.get_disk_usage")
@patch("mirrordash_core.features.dashboard.routes.module_host")
def test_get_panel_dashboard(
    mock_loader, mock_disk_usage, mock_uptime, mock_ram, mock_ntp, mock_wifi, mock_under, client
):
    headers = {"X-API-Key": "secret"}
    mock_disk_usage.return_value = {
        "total_bytes": 10000000000,
        "used_bytes": 3000000000,
        "free_bytes": 7000000000,
        "percent_used": 30.0
    }
    
    mock_uptime.return_value = "5d 12h 30m"
    mock_ram.return_value = {
        "total_mb": 4096,
        "used_mb": 2048,
        "percent_used": 50.0
    }
    mock_ntp.return_value = True
    mock_wifi.return_value = {"ssid": "Home-WiFi", "signal": 85, "type": "wifi"}
    mock_under.return_value = True
    
    mock_loader.running = ["clock-one"]

    cfg = {"modules": {"mirrordash-clock": {"position": "top_left"},
                       "mirrordash-clock-2": {"module": "mirrordash-clock", "position": "bottom_right", "enabled": False},
                       "mirrordash_news": {"position": "top_left"}}}
    clock = SimpleNamespace(name="mirrordash_clock", dist=None)
    with patch("mirrordash_core.features.dashboard.routes.load_config", return_value=cfg), \
         patch("mirrordash_core.features.modules.service.load_config", return_value=cfg), \
         patch("mirrordash_core.features.modules.service.find_entry_point",
               side_effect=lambda name, eps: clock if "clock" in name else None), \
         patch("mirrordash_core.features.dashboard.telemetry.get_cpu_load", return_value=42.5):
        response = client.get("/admin/panels/dashboard", headers=headers)
    assert response.status_code == 200
    assert "On the screen" in response.text
    assert "System" in response.text
    # Each instance is named in its screen position (the -2 instance of the clock too); the turned-off
    # one is dimmed, and one in config whose module is not installed is dimmed and says so
    assert response.text.count('class="mirror-tile"') == 1
    assert response.text.count('class="mirror-tile off"') == 1
    assert response.text.count('class="mirror-tile missing"') == 1
    assert "/toggle" not in response.text and "/remove" not in response.text  # changes are on the Modules tab
    assert "Clock 2" in response.text
    assert response.text.count("Not installed") == 1
    assert "42.5%" in response.text
    assert ">Memory<" in response.text
    assert "50.0%" in response.text
    assert "Home-WiFi" in response.text
    assert "5d 12h 30m" in response.text
    assert "In sync" in response.text
    assert "The power supply is too weak" in response.text


def test_cpu_load_is_a_percentage_of_all_cores():
    from mirrordash_core.features.dashboard.telemetry import get_cpu_load
    with patch("os.getloadavg", return_value=(2.0, 0, 0)), patch("os.cpu_count", return_value=4):
        assert get_cpu_load() == 50.0
    with patch("os.getloadavg", return_value=(9.0, 0, 0)), patch("os.cpu_count", return_value=4):
        assert get_cpu_load() == 100.0
    with patch("os.getloadavg", side_effect=OSError):
        assert get_cpu_load() is None


@patch("mirrordash_core.features.dashboard.telemetry.check_all_updates")
def test_get_dashboard_updates_available(mock_check, client):
    headers = {"X-API-Key": "secret"}
    mock_check.return_value = {
        "core": {"update_available": True, "latest_version": "0.3.5", "current_version": "0.3.4"},
        "modules": ["mirrordash-news", "mirrordash-weather"],
    }
    response = client.get("/admin/panels/dashboard/updates", headers=headers)
    assert response.status_code == 200
    assert "MirrorDash v0.3.5 is ready" in response.text
    assert "v0.3.5" in response.text
    assert "page-tab-config" in response.text and "Go to Settings" in response.text  # core updates live in Settings
    assert "2 module updates are ready" in response.text and "mirrordash-news, mirrordash-weather" in response.text


@patch("mirrordash_core.features.dashboard.telemetry.check_all_updates")
def test_get_dashboard_updates_none(mock_check, client):
    headers = {"X-API-Key": "secret"}
    mock_check.return_value = {
        "core": {"update_available": False, "latest_version": "0.3.4", "current_version": "0.3.4"},
    }
    response = client.get("/admin/panels/dashboard/updates", headers=headers)
    assert response.status_code == 200
    assert response.text.strip() == ""








def test_logs_viewer_escapes_html(client):
    """Log lines can contain anything (request paths, module output); they must never become markup."""
    with patch("mirrordash_core.features.logs.routes.get_logs", new_callable=AsyncMock,
               return_value={"logs": 'GET /<img src=x onerror=alert(1)> 404'}):
        response = client.get("/admin/panels/logs/viewer", headers={"X-API-Key": "secret"})
    assert "<img" not in response.text
    assert "&lt;img src=x onerror=alert(1)&gt;" in response.text


def test_module_settings_are_checked_against_the_module_schema():
    from mirrordash_core.features.modules import schema
    props = {"properties": {"count": {"type": "integer", "title": "Count"}, "on": {"type": "boolean"},
                            "unit": {"type": "string", "enum": ["C", "F"]}}}
    with patch.object(schema, "_installed_module_schemas", return_value={"mirrordash_x": props}):
        schema.validate_config({"modules": {"x1": {"module": "mirrordash-x", "count": 3, "on": True, "unit": "C"}}})
        for bad, message in [({"count": True}, "'Count' must be an integer"), ({"on": "yes"}, "must be a boolean"),
                             ({"unit": "K"}, "must be one of")]:
            with pytest.raises(ValueError, match=message):
                schema.validate_config({"modules": {"x1": {"module": "mirrordash-x", **bad}}})


def test_module_config_drawer_shows_standard_then_own_settings(client):
    schema = {"properties": {"format": {"type": "string", "enum": ["24h", "12h"], "title": "Format"},
                             "position": {"type": "string"}}}  # a standard field it shouldn't declare
    cfg = {"modules": {"mirrordash-clock": {"module": "mirrordash-clock", "position": "top_left"}}}
    with patch("mirrordash_core.features.modules.routes.find_entry_point", return_value=MagicMock()), \
         patch("mirrordash_core.features.modules.routes.get_module_schema", return_value=schema), \
         patch("mirrordash_core.features.modules.routes.load_config", return_value=cfg):
        html = client.get("/admin/panels/modules/config/mirrordash-clock?instance_id=mirrordash-clock",
                          headers={"X-API-Key": "secret"}).text
        new = client.get("/admin/panels/modules/config/mirrordash-clock", headers={"X-API-Key": "secret"}).text
    assert html.count('name="modules[mirrordash-clock][position]"') == 1 and 'name="modules[mirrordash-clock][format]"' in html
    assert '<option value="top_left" selected>' in html
    assert "instance_id=mirrordash-clock-2" in new  # a second instance gets its own id
    assert "Save changes" in html and "Add to mirror" not in html
    assert 'name="modules[mirrordash-clock][enabled]"' not in html  # no form field: the switches change it
    # The schedule's own collapsible section, every day ticked until the owner chooses
    days = re.findall(r'type="checkbox" [^>]*name="modules\[mirrordash-clock\]\[schedule\]\[days\]"[^>]*>', html)
    assert len(days) == 7 and all(" checked" in day for day in days)
    assert 'type="time" id="field-modules-mirrordash-clock--schedule--from"' in html


def test_the_sheet_gets_the_chips_and_one_form_per_section(client):
    schema = {"title": "Clock", "properties": {"format": {"type": "string", "title": "Format"},
                                               "show_header": {"type": "boolean", "default": False}}}  # a module default
    cfg = {"modules": {"mirrordash-clock": {"module": "mirrordash-clock", "position": "top_left", "instance_name": "Hall"},
                       "mirrordash-clock-2": {"module": "mirrordash_clock", "enabled": False},
                       "other": {"module": "mirrordash-news"}}}
    key = {"X-API-Key": "secret"}
    with patch("mirrordash_core.features.modules.routes.find_entry_point", return_value=MagicMock()), \
         patch("mirrordash_core.features.modules.routes.get_module_schema", return_value=schema), \
         patch("mirrordash_core.features.modules.routes.load_config", return_value=cfg), \
         patch("mirrordash_core.features.modules.routes.templates.TemplateResponse") as render:
        client.get("/admin/panels/modules/config/mirrordash-clock?instance_id=mirrordash-clock-2", headers=key)
        context = render.call_args.kwargs["context"]
        client.get("/admin/panels/modules/config/mirrordash-clock", headers=key)  # a new one
        new_context = render.call_args.kwargs["context"]
    assert context["chips"] == [
        {"id": "mirrordash-clock", "title": "Hall", "enabled": True, "position_label": "Top left", "selected": False},
        {"id": "mirrordash-clock-2", "title": "Clock 2", "enabled": False, "position_label": "Middle center", "selected": True}]
    assert [chip["id"] for chip in new_context["chips"]] == ["mirrordash-clock", "mirrordash-clock-2", "mirrordash-clock-3"]
    assert new_context["chips"][-1]["selected"] and new_context["shared_block"] is None
    name = "modules[mirrordash-clock-2]"
    assert f'name="{name}[position]"' in context["placement_form"] and f'name="{name}[width_percent]"' in context["placement_form"]
    assert f'name="{name}[schedule][days]"' in context["when_form"] and f'name="{name}[carousel_group]"' in context["when_form"]
    assert f'name="{name}[show_header]"' in context["heading_form"] and f'name="{name}[heading]"' in context["heading_form"]
    assert f'name="{name}[show_header]"' not in context["module_form"] and f'name="{name}[format]"' in context["module_form"]
    show_header = re.search(r'<input type="checkbox"[^>]*name="modules\[mirrordash-clock-2\]\[show_header\]"[^>]*>', context["heading_form"])
    assert show_header and " checked" not in show_header[0]  # the module's own default (off) is the form's
    assert all(key in context for key in ("site_name", "scripts_allowed", "auto_update_allowed", "package_name"))


def test_new_instance_gets_its_own_id_when_key_and_entry_point_are_spelled_differently(client):
    # As in a real config: the key is mirrordash-clock without a module field, the entry point mirrordash_clock
    ep = MagicMock()
    ep.load.return_value = type("Clock", (), {"config_schema": {"properties": {}}})
    cfg = {"modules": {"mirrordash-clock": {"position": "top_left"}}}
    with patch("mirrordash_core.features.modules.routes.find_entry_point", return_value=ep), \
         patch("mirrordash_core.features.modules.routes.load_config", return_value=cfg):
        new = client.get("/admin/panels/modules/config/mirrordash_clock", headers={"X-API-Key": "secret"}).text
    assert "save?instance_id=mirrordash_clock-2" in new
    assert "Add to mirror" in new and "/remove" not in new  # nothing to remove before it's added


def test_paused_modules_banner_names_modules_by_title(client):
    """Dashboard: the crash-paused banner says "Clock 2", not "mirrordash-clock-2"."""
    cfg = {"modules": {"mirrordash-clock-2": {"module": "mirrordash-clock"}}}
    with patch("mirrordash_core.features.dashboard.routes.load_config", return_value=cfg), \
         patch("mirrordash_core.features.dashboard.routes.module_host") as host:
        host.paused, host.running = {"mirrordash-clock-2"}, {}
        text = client.get("/admin/panels/dashboard", headers={"X-API-Key": "secret"}).text
    assert "Clock 2 was stopped three times" in text and "mirrordash-clock-2 was" not in text


def test_saved_logs_can_be_seen_downloaded_and_deleted(client, tmp_path, monkeypatch):
    """Logs → Saved Logs: what failed updates left behind; download and delete only reach that folder."""
    from mirrordash_core.features.logs import saved
    monkeypatch.setattr(saved, "SAVED_LOG_DIR", tmp_path)
    (tmp_path / "os-trial-20261018-1200.log").write_text("trial boot log")
    key = {"X-API-Key": "secret"}
    with patch("mirrordash_core.features.logs.routes.get_logs", new_callable=AsyncMock, return_value={"logs": ""}):
        page = client.get("/admin/panels/logs", headers=key).text
    assert "OS update: the new version didn&#39;t start properly" in page or "OS update: the new version didn't start properly" in page
    assert "Delete all" in page
    assert client.get("/admin/logs/saved/os-trial-20261018-1200.log", headers=key).text == "trial boot log"
    assert client.get("/admin/logs/saved/..%2Fsecret.log", headers=key).status_code == 404
    assert client.post("/admin/panels/logs/saved/delete/os-trial-20261018-1200.log", headers=key).status_code == 200
    assert not list(tmp_path.iterdir())


def test_diagnostics_show_the_sandbox_checks_and_take_the_host_s_answer_as_input(client, monkeypatch):
    """Logs → Diagnostics: the module host runs as a lower user, so its answer is checked like any input."""
    from mirrordash_core.features.logs import diagnostics
    show = ("ActiveEnterTimestamp=Sun 2026-10-25 12:26:03 CET\nNRestarts=1\nMemoryCurrent=75517952\n"
            "MemoryPeak=[not set]\nMemoryMax=284696576\nIPAddressAllow=192.168.1.85/32 127.0.0.53/32")
    monkeypatch.setattr(diagnostics, "run", AsyncMock(return_value=show))
    monkeypatch.setattr(diagnostics.module_host, "diagnose", AsyncMock(return_value={
        "sandboxed": True, "gpio": {"buttons": [27, "x"]},
        "checks": [["the mirror's own port 80", False], ["<b>the router</b>", "yes"], ["/dev/gpiochip0", True], "junk"]}))
    page = client.get("/admin/panels/logs/diagnostics", headers={"X-API-Key": "secret"}).text
    assert "Modules can reach 1 of 3 things" in page and "&lt;b&gt;the router&lt;/b&gt;" in page
    assert "72 MB" in page and "272 MB" in page and "192.168.1.85/32" in page and "127.0.0.53" not in page
    assert "Buttons 27." in page  # the title, not the id

    monkeypatch.setattr(diagnostics.module_host, "diagnose", AsyncMock(side_effect=ConnectionError("not connected")))
    assert "didn&#39;t answer (not connected)" in client.get("/admin/panels/logs/diagnostics", headers={"X-API-Key": "secret"}).text
    with patch("mirrordash_core.features.logs.routes.get_logs", new_callable=AsyncMock, return_value={"logs": "a log line"}):
        text = client.get("/admin/logs/diagnostics.txt", headers={"X-API-Key": "secret"}).text
    assert "=== Module sandbox ===" in text and "a log line" in text


def test_the_diagnostics_download_tells_modules_screen_network_and_saved_logs_but_no_private_names(client, monkeypatch, tmp_path):
    from mirrordash_core.features.logs import diagnostics
    outputs = {"wlr-randr": "HDMI-A-1 \"Acme\"\n  Serial: ABC123\n  Enabled: yes", "rauc": "slot A"}
    monkeypatch.setattr(diagnostics, "run", AsyncMock(side_effect=lambda *cmd, **kw: outputs.get(cmd[0], "ok")))
    monkeypatch.setattr(diagnostics.module_host, "diagnose", AsyncMock(side_effect=ConnectionError("x")))
    monkeypatch.setattr(diagnostics, "installed_modules", lambda: [
        {"name": "news", "package_name": "mirrordash-news", "version": "1.2.0", "type": "pypi",
         "source": "git+https://github.com/o/news@abc"},
        {"name": "mine", "package_name": "mine", "version": "0.1.0", "type": "local", "folder_name": "mine_dir"}])
    monkeypatch.setattr(diagnostics, "get_wifi_info", AsyncMock(return_value={"ssid": "SecretHomeNet", "signal": 72, "type": "wifi"}))
    monkeypatch.setattr(diagnostics, "load_config", lambda: {"system": {"rotation": "left"}, "globals": {"screen_scale": 125}})
    monkeypatch.setattr(diagnostics, "SAVED_LOG_DIR", tmp_path)
    from mirrordash_core.features.logs import saved
    monkeypatch.setattr(saved, "SAVED_LOG_DIR", tmp_path)
    (tmp_path / "os-trial-20261018-1200.log").write_text("first\nthe failure tail")
    with patch("mirrordash_core.features.logs.routes.get_logs", new_callable=AsyncMock, return_value={"logs": "a log line"}):
        text = client.get("/admin/logs/diagnostics.txt", headers={"X-API-Key": "secret"}).text
    for title in ("Installed modules", "Screen", "Network", "Saved logs"):
        assert f"=== {title} ===" in text
    assert "news (mirrordash-news) 1.2.0, pypi, git+https://github.com/o/news@abc" in text
    assert "mine (mine) 0.1.0, local, local folder mine_dir" in text
    assert "type: wifi, signal: 72 %" in text and "SecretHomeNet" not in text
    assert "rotation: left" in text and "resolution: auto" in text and "screen scale: 125 %" in text
    assert "Enabled: yes" in text and "ABC123" not in text and "Serial" not in text
    assert "--- os-trial-20261018-1200.log (last 150 lines) ---\nfirst\nthe failure tail" in text
    assert "systemd-analyze" not in text
    assert text.index("=== Versions") < text.index("=== Installed modules") < text.index("=== Screen") < text.index("=== Network") < text.index("=== Module sandbox")


def test_the_developer_logging_switch(client, tmp_path, monkeypatch):
    import time

    from mirrordash_core.features.settings import dev_logging
    monkeypatch.setattr(dev_logging, "FLAG", tmp_path / "dev-logging-until")
    monkeypatch.setattr(dev_logging, "JOURNAL_DIR", tmp_path / "journal")
    monkeypatch.setattr(dev_logging, "dev_logging_available", lambda: True)
    monkeypatch.setattr("mirrordash_core.features.settings.routes.dev_logging_available", lambda: True)
    key = {"X-API-Key": "secret"}

    def fake_run(action):
        if action == "on":
            (tmp_path / "dev-logging-until").write_text(str(int(time.time()) + 7 * 86400))
        else:
            (tmp_path / "dev-logging-until").unlink(missing_ok=True)

    with patch.object(dev_logging, "_run_helper", AsyncMock(side_effect=fake_run)) as run:
        page = client.post("/admin/panels/system/dev-logging", data={"on": ["false", "true"]}, headers=key)
        assert run.call_args.args == ("on",) and "On until" in page.text
        (tmp_path / "journal").mkdir()
        (tmp_path / "journal" / "system.journal").write_bytes(b"x" * 10)
        page = client.post("/admin/panels/system/dev-logging", data={"on": "false"}, headers=key)
        assert run.call_args.args == ("off",) and "Delete saved system log (1 MB)" in page.text


def test_the_usb_switch(client):
    """Shown only where it works; off goes through sudo, and a refusal (Ethernet) comes back as the message."""
    from fastapi import HTTPException

    from mirrordash_core.features.power import usb
    key ={"X-API-Key": "secret"}
    with patch.object(usb, "usb_status", AsyncMock(return_value=None)):
        assert 'id="usb"' not in client.get("/admin/panels/power", headers=key).text
    with patch("mirrordash_core.features.power.routes.usb_status", AsyncMock(return_value="on")):
        assert 'id="sys-usb" name="on" value="true" checked' in client.get("/admin/panels/power", headers=key).text
    with patch.object(usb, "_run", AsyncMock(return_value="")) as run, \
         patch("mirrordash_core.features.power.routes.usb_status", AsyncMock(return_value="off")):
        page = client.post("/admin/panels/power/usb", data={"on": "false"}, headers=key)
        assert run.call_args.args == ("sudo", "-n", usb.HELPER, "off") and 'id="usb"' in page.text and "checked" not in page.text
    with patch.object(usb, "_run", AsyncMock(side_effect=HTTPException(400, "The mirror is connected by Ethernet"))):
        page = client.post("/admin/panels/power/usb", data={"on": "false"}, headers=key)
        assert page.status_code == 400 and "Ethernet" in page.json()["detail"]


def test_update_check_lists_module_updates_and_when_it_checked(client, monkeypatch):
    """The same check asks about every module (fresh within a minute) and says when; Update All asks again
    itself and installs every update in one go, so MirrorDash restarts once."""
    import time
    from datetime import datetime
    from types import SimpleNamespace

    from mirrordash_core.features.modules import routes as module_routes
    from mirrordash_core.features.updates import known
    news = {"module_name": "mirrordash_news", "package_name": "mirrordash-news", "current_version": "1.2.0",
            "latest_version": "1.2.1", "target": "git+https://github.com/Menturan/mirrordash-news@v1.2.1", "notes": False}
    now = datetime(2026, 3, 11, 12, 0).timestamp()  # a fixed clock: the real one at 00:01 put "now" before 00:05
    checked = datetime(2026, 3, 11, 0, 5).timestamp()  # earlier today: the oldest answer counts
    module_updates = AsyncMock(return_value=([news], checked))
    monkeypatch.setattr(known, "module_updates", module_updates)
    monkeypatch.setattr(known, "time", SimpleNamespace(time=lambda: now, monotonic=time.monotonic))
    monkeypatch.setattr(known, "check_core_update", AsyncMock(return_value={"current_version": "0.9.0", "latest_version": "0.9.0", "update_available": False}))
    monkeypatch.setattr(known, "check_os_update", AsyncMock(return_value={"supported": False}))
    key = {"X-API-Key": "secret"}

    page = client.get("/admin/panels/system/update-check?force=true", headers=key).text
    assert module_updates.call_args.kwargs == {"max_age": 60}
    assert "News: v1.2.0 → v1.2.1" in page and "Update all modules" in page
    assert '<span id="update-checked-at" hx-swap-oob="innerHTML">Last checked 00:05</span>' in page

    monkeypatch.setattr(module_routes, "module_updates", AsyncMock(return_value=([news], checked)))
    update_modules = AsyncMock()
    monkeypatch.setattr(module_routes, "update_modules", update_modules)
    with patch.object(module_routes, "start_job", return_value="job1") as start:
        assert client.post("/admin/panels/modules/upgrade-all", headers=key).status_code == 200
    asyncio.run(start.call_args.args[0]())
    update_modules.assert_awaited_once_with(news["target"])


def test_update_check_shows_mirrordash_and_the_system_apart(client, monkeypatch):
    """One check, two sections; with an update for both, the system goes first and MirrorDash's button waits."""
    monkeypatch.setattr("mirrordash_core.features.updates.known.module_updates", AsyncMock(return_value=([], None)))
    app = {"current_version": "0.6.2", "latest_version": "0.6.3", "update_available": True}
    system = {"supported": True, "installed_build": "20261001-0800", "failed_build": None, "update_available": True,
              "bundle": {"tag": "v0.6.3-os1", "build": "20261018-2237", "url": "https://example.com/b.raucb", "size": 880_000_000}}
    key = {"X-API-Key": "secret"}
    with patch("mirrordash_core.features.updates.known.check_core_update", AsyncMock(return_value=app)), \
         patch("mirrordash_core.features.updates.known.check_os_update", AsyncMock(return_value=system)):
        page = client.get("/admin/panels/system/update-check?force=true", headers=key).text
    core, oob = page.split('<div id="os-update-result" hx-swap-oob="innerHTML">')
    assert "Install the system update first" in core and "update-trigger" not in core
    assert "Install system update" in oob and "2026-10-18 22:37 UTC" in oob

    with patch("mirrordash_core.features.updates.known.check_core_update", AsyncMock(return_value=app)), \
         patch("mirrordash_core.features.updates.known.check_os_update",
               AsyncMock(return_value={**system, "update_available": False, "bundle": None})):
        page = client.get("/admin/panels/system/update-check?force=true", headers=key).text
    assert "Install MirrorDash v0.6.3" in page and "The system is up to date (build 2026-10-01 08:00 UTC)" in page

    with patch("mirrordash_core.features.updates.known.check_core_update", AsyncMock(return_value=app)), \
         patch("mirrordash_core.features.updates.known.check_os_update", AsyncMock(return_value={"supported": False})):
        page = client.get("/admin/panels/system/update-check?force=true", headers=key).text
    assert "os-update-result" not in page  # no system section on mirrors without system updates



@patch("mirrordash_core.features.updates.service.run_restart", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.run_in_background", side_effect=lambda coro: coro.close())
@patch("mirrordash_core.features.updates.service.get_core_version", return_value="0.7.0")
@patch("mirrordash_core.venv.prepare_venv_next", new_callable=AsyncMock)
@patch("mirrordash_core.venv.commit_venv_next", new_callable=AsyncMock)
def test_rebuild_in_safe_mode_reinstalls_the_version_that_didnt_start(mock_commit, mock_prepare, mock_version,
                                                                      mock_create_task, mock_restart, tmp_path, monkeypatch):
    """Safe mode runs base_venv (0.7.0 here): the button reads the MirrorDash version from the venv that
    didn't start, instead of installing the old one over it."""
    import os

    from test_venv import fake_venv
    fake_venv(tmp_path / "venv_b")
    os.symlink("venv_b", tmp_path / "venv")
    mock_prepare.return_value = (tmp_path / "venv_b", tmp_path / "venv_a")
    monkeypatch.setenv("MIRRORDASH_BOOT_STATUS", "safe_mode")
    installed = []

    async def fake_uv_pip(python, command, *args):
        installed.append(args[-1])
        return 0, "", ""

    with patch("mirrordash_core.features.updates.service.get_venv_paths",
               return_value=(tmp_path / "venv", tmp_path / "venv_b", tmp_path / "venv_a")), \
         patch("mirrordash_core.features.updates.service.uv_pip", side_effect=fake_uv_pip):
        response = call(rebuild_venv)
    assert response.status_code == 200 and installed == ["mirrordash==0.9.0"]


def test_needed_python_reads_requires_python():
    import sys

    from mirrordash_core.features.updates.service import needed_python
    now = sys.version_info.minor
    assert needed_python(f">=3.{now}") is None and needed_python(None) is None and needed_python("") is None
    assert needed_python(f">=3.{now + 1}") == f"3.{now + 1}"
    assert needed_python(f">= 3.{now + 1}, <4") == f"3.{now + 1}"


@pytest.mark.parametrize("on_mirror", [True, False])
@patch("mirrordash_core.features.updates.service.run_restart", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.run_in_background", side_effect=lambda coro: coro.close())
def test_an_app_update_brings_the_newest_python_patch_on_a_mirror(mock_create_task, mock_restart, on_mirror, monkeypatch):
    from contextlib import asynccontextmanager

    from mirrordash_core.features.updates import service
    calls = []

    async def fake_run(*cmd, timeout=None):
        calls.append(cmd)
        return 0, "99.0.0", ""  # also the version the venv reports afterwards

    async def fake_uv_pip(python, command, *args, timeout=None):
        calls.append(("uv", "pip", command))
        return 0, "", ""

    @asynccontextmanager
    async def fake_swap(**kwargs):
        yield "/storage/mirrordash/venv_b/bin/python"

    if on_mirror:
        monkeypatch.setenv("UV_PYTHON_INSTALL_DIR", "/storage/mirrordash/python")
    else:
        monkeypatch.delenv("UV_PYTHON_INSTALL_DIR", raising=False)
    with patch.object(service, "check_core_update", AsyncMock(return_value={"update_available": True})), \
         patch.object(service, "run", side_effect=fake_run), patch.object(service, "uv_pip", side_effect=fake_uv_pip), \
         patch("mirrordash_core.venv.run", side_effect=fake_run), patch.object(service, "venv_swap", fake_swap):
        asyncio.run(service.update_core())
    upgrade =("uv", "python", "upgrade", service.running_python())
    if on_mirror:
        assert calls.index(upgrade) < calls.index(("uv", "pip", "install"))
    else:
        assert upgrade not in calls


@pytest.mark.parametrize("case", ["all work", "one doesn't", "install anyway"])
@patch("mirrordash_core.features.updates.service.run_restart", new_callable=AsyncMock)
@patch("mirrordash_core.features.updates.service.run_in_background", side_effect=lambda coro: coro.close())
@patch("mirrordash_core.venv.prepare_venv_next", new_callable=AsyncMock)
@patch("mirrordash_core.venv.commit_venv_next", new_callable=AsyncMock)
@patch("mirrordash_core.venv.revert_venv_next", new_callable=AsyncMock)
@patch("mirrordash_core.features.modules.installed.installed_modules", return_value=REBUILD_MODULES)
def test_an_update_to_a_newer_python_tries_every_module_first(mock_modules, mock_revert, mock_commit, mock_prepare,
                                                              mock_create_task, mock_restart, case, module_site):
    """A MirrorDash that needs Python 3.15: installed next to 3.14, a new venv gets it, an empty module site
    every module (by the module host), each module is loaded once; only when all work (or the admin turns
    the others off) are both switched in."""
    from pathlib import Path

    from mirrordash_core.features.updates import service
    mock_prepare.return_value = (Path("/storage/mirrordash/venv_a"), Path("/storage/mirrordash/venv_b"))
    calls = []
    config = {"modules": {"news-1": {"module": "mirrordash-news", "enabled": True, "feed": "svt"}}}

    async def fake_run(*cmd, timeout=None):
        calls.append(cmd)
        return 0, "", ""

    async def fake_uv_pip(python, command, *args, timeout=None):
        return await fake_run("uv", "pip", command, *args)

    if case == "one doesn't":  # installs, but import fails
        module_site.answer = lambda op, args: (1, "Traceback ...\nModuleNotFoundError: No module named 'cgi'") \
            if args == ("mirrordash_news",) else (0, "")
    check = {"update_available": True, "needs_python": "3.15", "latest_version": "1.0.0"}
    skip = ("mirrordash_news",) if case == "install anyway" else ()
    service.incompatible.clear()
    with patch.object(service, "check_core_update", AsyncMock(return_value=check)), \
         patch.object(service, "run", side_effect=fake_run), patch.object(service, "uv_pip", side_effect=fake_uv_pip), \
         patch.object(service, "load_config", return_value=config), patch("mirrordash_core.config.save_config") as save:
        response = call(lambda: service.update_core(skip))
    assert calls[0] == ("uv", "python", "install", "3.15")
    mock_prepare.assert_awaited_once_with(force_clean=True, python="3.15")
    assert ("uv", "pip", "install", "mirrordash==1.0.0") in calls
    assert module_site.fresh and module_site.python == "/storage/mirrordash/venv_b/bin/python"
    if case == "one doesn't":
        assert response.status_code == 409 and "mirrordash_news" in response.json()["detail"]
        assert service.incompatible == {"version": "1.0.0", "python": "3.15",
                                        "modules": {"mirrordash_news": "ModuleNotFoundError: No module named 'cgi'"}}
        mock_revert.assert_awaited_once()
        mock_commit.assert_not_awaited()
        assert module_site.kept is False
        save.assert_not_called()
    else:
        assert response.status_code == 200
        mock_commit.assert_awaited_once()
        assert module_site.kept
        installed = [c[2] for c in module_site.calls if c[:2] == ("pip", "install")]
        assert ("mirrordash-news==1.2.0" in installed) is (case == "all work")
        if case == "install anyway":  # turned off, its settings kept
            assert config["modules"]["news-1"] == {"module": "mirrordash-news", "enabled": False, "feed": "svt",
                                                   "disabled_reason": "doesn't work with Python 3.15"}
            save.assert_called_once()


def test_the_update_card_offers_install_anyway_after_modules_stopped_it():
    from mirrordash_core.features.updates import routes, service
    data = {"current_version": "0.9.0", "latest_version": "1.0.0", "update_available": True, "needs_python": "3.15"}
    service.incompatible.clear()
    assert "checks that every module works" in routes._app_update_html(data, False)
    service.incompatible.update(version="1.0.0", python="3.15", modules={"mirrordash_news": "No module named 'cgi'<script>"})
    try:
        card = routes._app_update_html(data, False)
        # The reason is a module's own error text: escaped, never markup
        assert "mirrordash_news" in card and "No module named &#39;cgi&#39;&lt;script&gt;" in card and "<script>" not in card
        assert 'hx-post="/admin/panels/system/update-trigger?skip=mirrordash_news"' in card and "Install anyway" in card
        with patch.object(routes, "start_job", return_value=None) as start, \
             patch.object(routes, "update_core", AsyncMock()) as update:
            asyncio.run(routes.trigger_system_update(skip="mirrordash_news"))
            asyncio.run(start.call_args.args[0]())
        update.assert_awaited_once_with(("mirrordash_news",))
    finally:
        service.incompatible.clear()


def test_a_packages_own_text_is_never_markup_in_the_admin_page():
    """Release notes, summary and version come from PyPI or a GitHub release, i.e. from anyone who
    publishes a mirrordash-* package: they must not be able to run script in the admin page."""
    from mirrordash_core.features.modules import routes, service
    evil = '</textarea><script>alert(1)</script>"\''
    ep = SimpleNamespace(name="mirrordash_x", dist=SimpleNamespace(name="mirrordash-x", version="0.1.0",
                                                                   read_text=lambda name: None))
    pypi = {"info": {"summary": evil, "description": evil, "version": "9.9.9"}}
    with patch.object(routes, "find_entry_point", return_value=ep), \
         patch.object(routes, "fetch_json_cached", AsyncMock(return_value=pypi)), \
         patch.object(service, "find_entry_point", return_value=ep), \
         patch.object(service, "fetch_json_cached", AsyncMock(return_value=pypi)):
        notes = asyncio.run(routes.get_module_notes("mirrordash_x")).body.decode()
        badge = asyncio.run(routes.check_module_update_route("mirrordash_x")).body.decode()
    for page in (notes, badge):
        assert "<script>" not in page and "</textarea><" not in page
    assert notes.count("&lt;script&gt;") == 2  # the title (summary) and the notes themselves
    assert "renderNotesMarkdown" not in notes  # rendered by admin.js after the swap, not by a <script> (coding rule 5c)
    assert 'hx-vals=\'{"package_name": "mirrordash-x"}\'' in notes and "Update to v9.9.9" in badge  # Update is in the modal's footer


@pytest.mark.parametrize("case", ["off", "busy", "system first", "skipped build", "newer than skipped", "mirrordash",
                                  "waiting", "up to date", "modules", "modules off", "modules while waiting",
                                  "mirrordash tried enough", "mirrordash newer than tried", "modules tried enough"])
def test_the_nightly_update_does_what_the_buttons_would(case):
    """Off → nothing; the system before MirrorDash; a system build whose trial failed OS_TRIAL_TRIES
    times isn't tried again by itself, but a newer build after it is; a newer Python some modules don't
    work with waits for the owner's choice; the modules last, when the owner turned that on, also while
    MirrorDash waits for that choice; a version of MirrorDash or a module started UPDATE_TRIES nights already
    isn't tried again by itself, a newer one is."""
    from mirrordash_core.features.updates import service
    system = {"auto_update": case != "off", "auto_update_modules": case in ("modules", "modules while waiting", "modules tried enough"),
              "auto_update_tries": {"mirrordash": {"version": "0.9.0" if case == "mirrordash newer than tried" else "1.0.0",
                                                   "times": service.UPDATE_TRIES},
                                    "x": {"version": "2", "times": service.UPDATE_TRIES if case == "modules tried enough" else 0}}}
    if case in ("skipped build", "newer than skipped"):
        system["auto_update_failed"] = {"build": "20261020-0300", "times": service.OS_TRIAL_TRIES}
    os_info = {"update_available": case in ("system first", "skipped build", "newer than skipped"), "failed_build": None,
               "bundle": {"build": "20261027-0300" if case == "newer than skipped" else "20261020-0300"}}
    if case in ("skipped build", "mirrordash"):
        del system["auto_update_tries"]["mirrordash"]
    app = {"update_available": case in ("skipped build", "mirrordash", "waiting", "modules while waiting",
                                        "mirrordash tried enough", "mirrordash newer than tried"),
           "latest_version": "1.0.0", "needs_python": "3.15" if "waiting" in case else None}
    started = []
    service.incompatible.clear()
    if "waiting" in case:
        service.incompatible.update(version="1.0.0", python="3.15", modules={"x": "y"})
    with patch.object(service, "load_config", return_value={"system": system}), \
         patch.object(service, "check_os_update", AsyncMock(return_value=os_info)), \
         patch.object(service, "check_core_update", AsyncMock(return_value=app)), \
         patch("mirrordash_core.admin.job_status", return_value={"state": "running" if case == "busy" else "done"}), \
         patch("mirrordash_core.admin.start_job", side_effect=lambda work, failure=None: started.append(work)), \
         patch("mirrordash_core.config.save_config"), \
         patch("mirrordash_core.features.modules.service.modules_to_auto_update",
               AsyncMock(return_value=[{"package_name": "x", "latest_version": "2", "target": "x@2"}])):
        result = asyncio.run(service.auto_update())
    service.incompatible.clear()
    assert result == {"off": "off", "busy": "busy", "system first": "system", "skipped build": "mirrordash", "newer than skipped": "system",
                      "mirrordash": "mirrordash", "waiting": "waiting for a choice", "up to date": "up to date",
                      "modules": "modules", "modules off": "up to date", "modules while waiting": "modules",
                      "mirrordash tried enough": "skipped", "mirrordash newer than tried": "mirrordash",
                      "modules tried enough": "up to date"}[case]
    assert len(started) == (1 if result in ("system", "mirrordash", "modules") else 0)


def test_a_nights_try_is_counted_per_version():
    """Each night's start counts for that version only: a newer one starts again from one."""
    from mirrordash_core.features.updates import service
    config = {"system": {"auto_update_tries": {"a": {"version": "1", "times": 2}}}}
    with patch("mirrordash_core.config.save_config"):
        service.count_tries(config, ("a", "2"), ("b", "2"))
        service.count_tries(config, ("b", "2"))
    assert config["system"]["auto_update_tries"] == {"a": {"version": "2", "times": 1}, "b": {"version": "2", "times": 2}}


def test_a_failed_system_build_is_tried_again_a_few_nights_then_left(tmp_path):
    """The mirror came back on its old build: the update check counts the failed one, and the nightly
    update tries it again (a passing fault such as the Wi-Fi chip) until it failed OS_TRIAL_TRIES times."""
    from mirrordash_core.features.updates import service
    config = {"system": {}}
    pending = tmp_path / "os-update-pending"
    pending.write_text("20261020-0300")

    async def check_os_update():
        return {"update_available": True, "failed_build": service.failed_os_update("20261019-0300"),
                "bundle": {"build": "20261020-0300"}}

    results = []
    with patch.object(service, "OS_PENDING_FILE", pending), \
         patch.object(service, "load_config", return_value=config), \
         patch("mirrordash_core.config.save_config"), \
         patch.object(service, "check_os_update", check_os_update), \
         patch.object(service, "check_core_update", AsyncMock(return_value={"update_available": False})), \
         patch("mirrordash_core.admin.job_status", return_value={"state": "done"}), \
         patch("mirrordash_core.admin.start_job"):
        for _ in range(service.OS_TRIAL_TRIES):
            pending.write_text("20261020-0300")  # each night's try fails again
            results.append(asyncio.run(service.auto_update()))
    assert results == ["system"] * (service.OS_TRIAL_TRIES - 1) + ["up to date"]
    assert config["system"]["auto_update_failed"] == {"build": "20261020-0300", "times": service.OS_TRIAL_TRIES}


def test_only_the_mirror_itself_can_start_the_nightly_update(client):
    with patch("mirrordash_core.features.updates.routes.auto_update", AsyncMock(return_value="up to date")) as run, \
         patch("mirrordash_core.features.updates.routes.automatic_backup", AsyncMock(side_effect=OSError("disk full"))):
        assert client.post("/admin/auto-update").status_code == 403  # TestClient's address is "testclient"
        with patch("starlette.requests.Request.client", new=type("C", (), {"host": "127.0.0.1"})()), \
             patch("mirrordash_core.admin._local_token", "t0ken"):
            # From loopback isn't enough: a module's card on the screen is loopback too
            assert client.post("/admin/auto-update").status_code == 403
            assert client.post("/admin/auto-update", headers={"X-MirrorDash-Local": "wrong"}).status_code == 403
            assert client.post("/admin/auto-update", headers={"X-MirrorDash-Local": "t0ken"}).json() == {"started": "up to date", "backup": "failed"}
    run.assert_awaited_once()  # a backup that fails never holds the update back


def test_reset_mirror_needs_reset_typed():
    from mirrordash_core.features.settings import routes
    with patch.object(routes, "start_job", return_value="job1") as start, \
         patch.object(routes, "job_response", return_value="following") as follow:
        assert "Type RESET" in asyncio.run(routes.factory_reset(confirm="reset me")).headers["HX-Trigger-After-Swap"]
        start.assert_not_called()
        assert asyncio.run(routes.factory_reset(confirm=" RESET ")) == "following"
    start.assert_called_once()
    follow.assert_called_once()


@patch("mirrordash_core.features.auth.routes.load_config", return_value=MOCK_CONFIG)
@patch("mirrordash_core.admin.load_config", return_value=MOCK_CONFIG)
def test_a_login_is_a_session_not_the_password_in_every_request(mock_admin_load, mock_auth_load, client):
    """The password is sent once; the session cookie (HttpOnly, SameSite=Strict) does the rest, survives
    a restart, ends at logout, and can't be used from another site."""
    from mirrordash_core import admin
    assert client.get("/admin/jobs/current").status_code == 401
    r = client.post("/admin/auth/login", json={"password": "secret"})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert "mirrordash_session=" in cookie and "HttpOnly" in cookie and "SameSite=strict" in cookie
    assert client.get("/admin/jobs/current").status_code == 200  # no X-API-Key: the cookie
    assert client.get("/admin/auth/status").json()["logged_in"] is True
    admin._sessions = None  # a restart: read back from sessions.json
    assert client.get("/admin/jobs/current").status_code == 200
    # Another site can't use the browser's session to change something
    assert client.post("/admin/restart", headers={"Origin": "http://evil.example"}).status_code == 403
    client.post("/admin/auth/logout")
    assert client.get("/admin/jobs/current").status_code == 401
    assert client.get("/admin/jobs/current", headers={"X-API-Key": "secret"}).status_code == 200  # scripts, as before


@patch("mirrordash_core.features.auth.routes.load_config", return_value=MOCK_CONFIG)
@patch("mirrordash_core.admin.load_config", return_value=MOCK_CONFIG)
def test_guessing_the_password_is_stopped_after_five_tries(mock_admin_load, mock_auth_load, client):
    for _ in range(5):
        assert client.post("/admin/auth/login", json={"password": "guess"}).status_code == 401
    r = client.post("/admin/auth/login", json={"password": "secret"})  # even the right one, for a minute
    assert r.status_code == 429 and "Try again in" in r.json()["detail"]
    assert client.get("/admin/jobs/current", headers={"X-API-Key": "secret"}).status_code == 429


def test_a_new_password_logs_every_other_browser_out():
    from mirrordash_core import admin
    other, mine = admin.new_session(), admin.new_session()
    assert admin.session_valid(other) and admin.session_valid(mine)
    admin.end_all_sessions()
    assert not admin.session_valid(other) and not admin.session_valid(mine)


def test_a_damaged_sessions_file_logs_out_instead_of_breaking_the_admin_page(tmp_path, monkeypatch):
    from mirrordash_core import admin
    monkeypatch.setattr(admin, "_sessions_file", lambda: tmp_path / "sessions.json")
    for damaged in ('["a list"]', '{"hash": "not a time"}', '"a string"'):
        (tmp_path / "sessions.json").write_text(damaged)
        admin._sessions = None  # a restart reads it back
        assert not admin.session_valid("any-token")
    admin._sessions = None
    (tmp_path / "sessions.json").write_text('{"kept": 9e99, "bad": "x"}')
    assert admin._live_sessions() == {"kept": 9e99}  # the good sessions survive


def test_a_modules_traceback_stays_in_its_own_log(tmp_path, monkeypatch):
    """A traceback's lines belong to the entry above them, and one module's log isn't another's whose
    name starts the same."""
    import mirrordash_core.config as config
    from mirrordash_core.features.logs.routes import get_logs
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "mirrordash.log").write_text(
        "2026-10-19T08:15:02.123Z [INFO] mirrordash.core.app: started\n"
        "2026-10-19T08:15:03.000Z [ERROR] mirrordash.modules.clock: broke\n"
        "Traceback (most recent call last):\n"
        "ValueError: no time\n"
        "2026-10-19T08:15:04.000Z [INFO] mirrordash.modules.clock2: fine\n")
    monkeypatch.setattr(config, "get_base_dir", lambda: tmp_path)
    assert asyncio.run(get_logs("system"))["logs"] == "2026-10-19T08:15:02.123Z [INFO] mirrordash.core.app: started\n"
    assert asyncio.run(get_logs("modules", module="clock"))["logs"].splitlines() == [
        "2026-10-19T08:15:03.000Z [ERROR] mirrordash.modules.clock: broke",
        "Traceback (most recent call last):", "ValueError: no time"]
    assert asyncio.run(get_logs("modules", lines=1))["logs"] == "2026-10-19T08:15:04.000Z [INFO] mirrordash.modules.clock2: fine\n"


# Module order: the arrows on the screen map

def _order_cfg():
    return {"modules": {"a": {"position": "top_left"}, "x": {"position": "top_right"}, "b": {"position": "top_left"},
                        "junk": "not a dict", "c": {}, "d": {"position": "top_left"}}}


def test_move_instance_swaps_within_a_position_and_skips_the_others():
    from mirrordash_core.features.modules.service import move_instance
    with patch("mirrordash_core.features.modules.service.load_config", return_value=_order_cfg()), \
         patch("mirrordash_core.features.modules.service.save_config") as save:
        assert move_instance("b", -1) is True
    assert list(save.call_args[0][0]["modules"]) == ["b", "a", "x", "junk", "c", "d"]
    with patch("mirrordash_core.features.modules.service.load_config", return_value=_order_cfg()), \
         patch("mirrordash_core.features.modules.service.save_config") as save:
        assert move_instance("b", 1) is True
    assert list(save.call_args[0][0]["modules"]) == ["a", "x", "junk", "c", "d", "b"]


def test_move_instance_does_nothing_at_the_edges_and_rejects_unknown():
    from mirrordash_core.features.modules.service import move_instance
    with patch("mirrordash_core.features.modules.service.load_config", side_effect=lambda: _order_cfg()), \
         patch("mirrordash_core.features.modules.service.save_config") as save:
        assert move_instance("a", -1) is False and move_instance("d", 1) is False
        assert move_instance("c", 1) is False  # alone at middle_center
        with pytest.raises(KeyError):
            move_instance("nope", 1)
        with pytest.raises(KeyError):
            move_instance("junk", 1)
    save.assert_not_called()


def test_the_arrows_do_not_read_any_schema():
    """They only need the order, and a schema read costs half a second on a Raspberry Pi 3."""
    from mirrordash_core.features.modules.service import move_instance
    with patch("mirrordash_core.features.modules.service.load_config", side_effect=lambda: _order_cfg()), \
         patch("mirrordash_core.features.modules.service.save_config"), \
         patch("mirrordash_core.features.modules.service.get_module_schema", side_effect=AssertionError("schema read")), \
         patch("mirrordash_core.features.modules.service.module_icon", side_effect=AssertionError("icon read")):
        assert move_instance("b", -1) is True


def test_a_wide_module_moves_past_the_whole_row_and_back():
    """News, then three small ones in a row, then the candles: one step toward the edge puts the candles between
    the news and all three, also those in the corners."""
    from mirrordash_core.features.modules.service import move_instance
    cfg = {"modules": {"news": {"position": "bottom_center", "width_percent": 100}, "skollov": {"position": "bottom_center"},
                       "clock": {"position": "top_left"}, "ha": {"position": "bottom_right"}, "hours": {"position": "bottom_left"},
                       "candles": {"position": "bottom_center", "width_percent": 100}}}

    def save(config):
        cfg["modules"] = config["modules"]
    with patch("mirrordash_core.features.modules.service.load_config", side_effect=lambda: {"modules": dict(cfg["modules"])}), \
         patch("mirrordash_core.features.modules.service.save_config", side_effect=save):
        assert move_instance("candles", -1) is True
        assert list(cfg["modules"]) == ["news", "candles", "skollov", "clock", "ha", "hours"]
        assert move_instance("candles", 1) is True
        assert list(cfg["modules"]) == ["news", "skollov", "clock", "ha", "hours", "candles"]


def test_move_route(client):
    url = "/admin/panels/modules/move"
    headers = {"X-API-Key": "secret"}
    assert client.post(f"{url}?instance_id=b&direction=up").status_code in (401, 403)
    with patch("mirrordash_core.features.modules.service.load_config", side_effect=lambda: _order_cfg()), \
         patch("mirrordash_core.features.modules.service.save_config") as save, \
         patch("mirrordash_core.features.modules.routes.module_host.reload_modules", new_callable=AsyncMock) as reload:
        r = client.post(f"{url}?instance_id=b&direction=up", headers=headers)
        assert r.status_code == 200 and "refreshModules" in r.headers["HX-Trigger-After-Swap"]
        save.assert_called_once()
        reload.assert_awaited_once()
        save.reset_mock()
        reload.reset_mock()
        r = client.post(f"{url}?instance_id=a&direction=up", headers=headers)  # first already
        assert r.status_code == 204
        save.assert_not_called()
        reload.assert_not_awaited()
        assert client.post(f"{url}?instance_id=b&direction=left", headers=headers).status_code == 422
        assert client.post(f"{url}?instance_id=nope&direction=up", headers=headers).status_code == 404


def test_place_instance_moves_it_last_at_the_new_position():
    from mirrordash_core.features.modules.service import place_instance
    with patch("mirrordash_core.features.modules.service.load_config", side_effect=lambda: _order_cfg()), \
         patch("mirrordash_core.features.modules.service.save_config") as save:
        assert place_instance("x", "top_left") is True
        saved = save.call_args[0][0]["modules"]
        assert [k for k, v in saved.items() if isinstance(v, dict) and v.get("position") == "top_left"] == ["a", "b", "d", "x"]
        assert place_instance("c", "middle_center") is False  # no position is middle_center already
        with pytest.raises(ValueError):
            place_instance("a", "nowhere")
        with pytest.raises(KeyError):
            place_instance("junk", "top_left")
    save.assert_called_once()


def test_place_instance_before_another_reorders_and_moves():
    from mirrordash_core.features.modules.service import place_instance

    def top_left(saved):
        return [k for k, v in saved.items() if isinstance(v, dict) and v.get("position") == "top_left"]
    with patch("mirrordash_core.features.modules.service.load_config", side_effect=lambda: _order_cfg()), \
         patch("mirrordash_core.features.modules.service.save_config") as save:
        assert place_instance("x", "top_left", before="b") is True  # dropped on b's tile
        assert top_left(save.call_args[0][0]["modules"]) == ["a", "x", "b", "d"]
        assert place_instance("d", "top_left", before="a") is True  # the same position: a new order
        assert top_left(save.call_args[0][0]["modules"]) == ["d", "a", "b"]
        assert place_instance("x", "top_left", after="c") is True  # c is elsewhere, but has its place in the order
        assert top_left(save.call_args[0][0]["modules"]) == ["a", "b", "x", "d"]
        with pytest.raises(KeyError):
            place_instance("x", "top_left", before="gone")  # removed meanwhile: not "last"
        assert place_instance("a", "top_left") is True  # dropped on the empty part of its own position: last
        assert top_left(save.call_args[0][0]["modules"]) == ["b", "d", "a"]
        save.reset_mock()
        assert place_instance("x", "top_right", before="b") is False  # already just before b
        assert place_instance("a", "top_left", after="a") is False  # itself: its own place
        assert place_instance("d", "top_left") is False  # already last
    save.assert_not_called()


def test_move_route_to_another_position(client):
    url = "/admin/panels/modules/move"
    headers = {"X-API-Key": "secret"}
    with patch("mirrordash_core.features.modules.service.load_config", side_effect=lambda: _order_cfg()), \
         patch("mirrordash_core.features.modules.service.save_config") as save, \
         patch("mirrordash_core.features.modules.routes.module_host.reload_modules", new_callable=AsyncMock) as reload:
        r = client.post(f"{url}?instance_id=a", data={"position": "bottom_right"}, headers=headers)
        assert r.status_code == 200 and "refreshModules" in r.headers["HX-Trigger-After-Swap"]
        assert save.call_args[0][0]["modules"]["a"]["position"] == "bottom_right"
        reload.assert_awaited_once()
        assert client.post(f"{url}?instance_id=a", data={"position": "top_left", "before": "x"}, headers=headers).status_code == 204
        r = client.post(f"{url}?instance_id=d", data={"position": "top_left", "before": "a"}, headers=headers)
        assert r.status_code == 200 and next(iter(save.call_args[0][0]["modules"])) == "d"
        assert client.post(f"{url}?instance_id=a", data={"position": "nowhere"}, headers=headers).status_code == 422
        # Dropped beside a module that was removed meanwhile: an error, not a silent "last"
        assert client.post(f"{url}?instance_id=a", data={"position": "top_left", "after": "gone"}, headers=headers).status_code == 404
        assert client.post(f"{url}?instance_id=nope", data={"position": "top_left"}, headers=headers).status_code == 404


def test_screen_map_arrows_only_when_interactive_and_not_at_the_ends(client):
    cfg = {"modules": {"mirrordash-clock": {"position": "top_left"},
                       "mirrordash-clock-2": {"module": "mirrordash-clock", "position": "top_left"},
                       "mirrordash-clock-3": {"module": "mirrordash-clock", "position": "top_left"},
                       "mirrordash-clock-4": {"module": "mirrordash-clock", "position": "bottom_right"}}}
    clock = SimpleNamespace(name="mirrordash_clock", dist=None)
    headers = {"X-API-Key": "secret"}
    with patch("mirrordash_core.features.dashboard.routes.load_config", return_value=cfg), \
         patch("mirrordash_core.features.modules.service.load_config", return_value=cfg), \
         patch("mirrordash_core.features.modules.service.find_entry_point", return_value=clock), \
         patch("mirrordash_core.features.modules.routes.list_modules", AsyncMock(return_value={"modules": {}})), \
         patch("mirrordash_core.features.dashboard.telemetry.get_cpu_load", return_value=1.0):
        modules_html = client.get("/admin/panels/modules", headers=headers).text
        dashboard_html = client.get("/admin/panels/dashboard", headers=headers).text

    def arrow(html, name, direction):
        i = html.index(f'aria-label="Move {name} {direction}"')
        return html[i:html.index("<i ", i)]

    assert "mirror-tile-arrow" not in dashboard_html
    assert "hidden" in arrow(modules_html, "Clock", "up") and "hidden" not in arrow(modules_html, "Clock", "down")
    assert "hidden" not in arrow(modules_html, "Clock 2", "up") and "hidden" not in arrow(modules_html, "Clock 2", "down")
    assert "hidden" in arrow(modules_html, "Clock 3", "down") and "hidden" not in arrow(modules_html, "Clock 3", "up")
    assert "instance_id=mirrordash-clock-2&direction=up" in arrow(modules_html, "Clock 2", "up")
    assert "Move Clock 4 up" not in modules_html and "Move Clock 4 down" not in modules_html  # alone at its position
    # Every tile has the "Move to" menu, its own position chosen; the dashboard's map has none
    menu = modules_html[modules_html.index('aria-label="Move Clock 4 to"'):]
    menu = menu[:menu.index("</select>")]
    assert '<option value="bottom_right" selected>Bottom right</option>' in menu and menu.count("selected") == 1
    assert '<option value="background" >Background</option>' in menu
    # The button moves it (a key on a closed menu changes its value at once) and a failed move shows where it still is
    button = modules_html[modules_html.index("</select>", modules_html.index('aria-label="Move Clock 4 to"')):]
    button = button[:button.index("</button>")]
    assert 'hx-include="previous select"' in button and 'this.previousElementSibling.value = "bottom_right"' in button and "hx-trigger" not in menu
    assert "mirror-tile-place" not in dashboard_html
    # Tiles drag only on the Modules page; every position is a place to drop
    assert 'draggable="true" data-instance="mirrordash-clock-4"' in modules_html and "draggable" not in dashboard_html
    assert 'data-position="bottom_right"' in modules_html


def test_a_modules_root_help_reaches_its_settings_header(client):
    mod = {"installed": True, "instances": [], "icon": "x", "summary": None, "package_name": "mirrordash-photos", "version": "1.0", "screenshot": None, "repo": None,
           "schema": {"title": "Photos", "description": "Short.", "help": "Long <b>text</b>"}}
    with patch("mirrordash_core.features.modules.routes.list_modules", AsyncMock(return_value={"modules": {"mirrordash_photos": mod}})):
        html = client.get("/admin/panels/modules", headers={"X-API-Key": "secret"}).text
    assert 'data-help="Long &lt;b&gt;text&lt;/b&gt;"' in html  # openConfigSheet puts it on the title's info button


@patch("mirrordash_core.features.settings.hardware_report.run_command", new_callable=AsyncMock,
       return_value=(0, "HDMI-A-1 \"x\"\n  Make: Acme\n  Model: M1\n  Serial: S3CR3T\n  Enabled: yes\n", ""))
def test_hardware_report_opens_the_form_filled_in(_, client):
    assert client.get("/admin/hardware-report", follow_redirects=False).status_code == 401
    response = client.get("/admin/hardware-report", headers={"X-API-Key": "secret"}, follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith("https://github.com/Menturan/MirrorDash/discussions/new?category=hardware-reports")
    assert "screen=Acme+M1" in location and "S3CR3T" not in location
    assert "From+the+mirror" in location and "on+HDMI-A-1" in location


@pytest.mark.parametrize("panel", ["dashboard", "config", "modules", "logs", "backup", "system", "power"])
def test_every_tab_renders(client, panel):
    """Each tab's panel renders: a template error (an undefined macro, say) is a 500 on the owner's phone."""
    assert client.get(f"/admin/panels/{panel}", headers={"X-API-Key": "secret"}).status_code == 200
