"""The always-there Changelog and the bell's "What's new" (features/modules/changelog.py, features/updates/changelog.py):
which releases they pick, the Installed pill, and that all of it reads one cached list per repository."""
import asyncio
import io
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from mirrordash_core import fetch, notifications
from mirrordash_core.admin import require_api_key
from mirrordash_core.app import app
from mirrordash_core.features.modules import changelog as modules_changelog
from mirrordash_core.features.modules.releases import (
    candidate_release,
    changelog_notes,
    release_notes,
)
from mirrordash_core.features.notifications import versions
from mirrordash_core.features.updates import changelog as updates_changelog
from mirrordash_core.features.updates.notes import app_changelog, os_changelog


def release(tag, *, pre=False, draft=False, build=None, body=""):
    assets = [{"name": f"mirrordash-os-{tag}-{build}.raucb"}] if build else []
    return {"tag_name": tag, "prerelease": pre, "draft": draft, "published_at": "2026-12-01T10:00:00Z", "body": body or f"Notes {tag}", "assets": assets}


MODULE = [release(t) for t in ("v1.4.2", "v1.6.0", "v1.5.0", "v1.5.2", "v1.5.1", "v1.4.0")] + \
         [release("v1.7.0rc1", pre=True), release("v1.8.0", draft=True)]
HEADINGS = lambda text: [line.split()[1] for line in text.splitlines() if line.startswith("## ")]
PILL = '<span class="rel-installed">Installed</span>'
ESCAPED_PILL = PILL.replace("<", "&lt;").replace(">", "&gt;").replace('"', "&#34;")  # the notes sit in a textarea
SYSTEM = [release("v0.24.0"), release("v0.24.0rc1", pre=True), release("v0.23.1"),
          release("v0.24.0-os1", build="20261218-0912"), release("v0.23.1-os1", build="20261201-0800"),
          release("v0.24.1-os1", pre=True, build="20261219-0900")]


def test_changelog_is_the_five_newest_stable_releases_with_the_installed_one_marked():
    text = changelog_notes(MODULE, "v1.5.2", False)
    assert HEADINGS(text) == ["v1.6.0", "v1.5.2", "v1.5.1", "v1.5.0", "v1.4.2"]  # newest first, no draft, no rc
    assert text.count(PILL) == 1 and f"v1.5.2 (2026-12-01) {PILL}" in text
    assert HEADINGS(changelog_notes(MODULE, "1.7.0rc1", True))[0] == "v1.7.0rc1"
    assert changelog_notes({"message": "rate limit"}, "1.0.0", False) is None


def test_changelog_of_mirrordash_and_the_system():
    assert HEADINGS(app_changelog(SYSTEM, "0.24.0", False)) == ["v0.24.0", "v0.23.1"]  # no -os tags, no rc
    assert f"v0.24.0 (2026-12-01) {PILL}" in app_changelog(SYSTEM, "0.24.0", False)
    text = os_changelog(SYSTEM, "20261218-0912", False)  # by build; the test version only when switched on
    assert HEADINGS(text) == ["v0.24.0-os1", "v0.23.1-os1"] and f"v0.24.0-os1 (2026-12-01) {PILL}" in text
    assert HEADINGS(os_changelog(SYSTEM, "20261218-0912", True))[0] == "v0.24.1-os1"


def test_whats_new_is_the_range_with_test_versions_and_the_new_one_marked():
    text = release_notes([*MODULE, release("v1.5.2rc1", pre=True)], "1.5.1", "1.6.0", True, True)
    assert HEADINGS(text) == ["v1.6.0", "v1.5.2", "v1.5.2rc1"] and text.count(PILL) == 1 and f"v1.6.0 (2026-12-01) {PILL}" in text
    assert PILL not in release_notes(MODULE, "1.5.1", "1.6.0", True)  # the update's own notes don't say "Installed"


def test_candidate_release_picks_the_highest_stable_from_the_one_list():
    asked = []

    async def answer(url, headers=None, max_age=0):
        asked.append(url)
        return MODULE

    with patch("mirrordash_core.features.modules.releases.fetch_json_cached", answer):
        stable, _ = asyncio.run(candidate_release("o", "r", False, 600))
        test, _ = asyncio.run(candidate_release("o", "r", True, 600))
    assert (stable["tag_name"], test["tag_name"]) == ("v1.6.0", "v1.7.0rc1")
    assert asked == ["https://api.github.com/repos/o/r/releases?per_page=20"] * 2


def test_a_cached_failure_is_not_kept_for_a_long_max_age(monkeypatch):
    now, answers = [1000.0], [OSError("down"), io.BytesIO(b'["fine"]')]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    def urlopen(*args, **kwargs):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
    ask = lambda: asyncio.run(fetch.fetch_json_cached("https://api.github.com/x", max_age=3600))
    assert ask() is None
    now[0] += fetch.REMOTE_JSON_TTL - 1
    assert ask() is None and len(answers) == 1  # still the remembered failure
    now[0] += 2
    assert ask() == ["fine"]  # asked again after REMOTE_JSON_TTL, not after an hour


def test_an_update_stores_what_changed_for_whats_new(monkeypatch):
    monkeypatch.setattr(versions, "module_names", lambda: {"Weather": "mirrordash_weather"})
    versions.note_new_versions({"MirrorDash": "0.23.0", "System": "20261201-0800", "module:Weather": "1.5.1"})
    versions.note_new_versions({"MirrorDash": "0.24.0", "System": "20261218-0912", "module:Weather": "1.6.0"})
    changes = {item["text"].split(" updated")[0]: item["changes"] for item in notifications.items()}
    assert changes["Weather"] == {"kind": "module", "module": "mirrordash_weather", "from": "1.5.1", "to": "1.6.0"}
    assert changes["MirrorDash"] == {"kind": "app", "from": "0.23.0", "to": "0.24.0"}
    assert changes["System"] == {"kind": "os", "from": "20261201-0800", "to": "20261218-0912"}


@pytest.fixture
def client():
    app.dependency_overrides[require_api_key] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.clear()


def widget(revision="v1.5.2", url="https://github.com/o/mirrordash-weather"):
    direct_url = json.dumps({"url": url, "vcs_info": {"vcs": "git", "requested_revision": revision}})
    dist = SimpleNamespace(name="mirrordash-weather", version="1.5.2", read_text=lambda _name: direct_url,
                           metadata=SimpleNamespace(get_all=lambda _key: None))
    return SimpleNamespace(name="mirrordash_weather", dist=dist)


def test_module_changelog_route(client):
    with patch.object(modules_changelog, "find_entry_point", return_value=widget()), patch.object(modules_changelog, "site_name", return_value="w"), \
         patch.object(modules_changelog, "fetch_json_cached", AsyncMock(return_value=MODULE)) as get:
        page = client.get("/admin/panels/modules/changelog/mirrordash_weather").text
    assert get.call_args.args[0] == "https://api.github.com/repos/o/mirrordash-weather/releases?per_page=20" and get.call_args.kwargs["max_age"] == 3600
    assert "Weather changelog" in page and "The 5 newest releases" in page and "https://github.com/o/mirrordash-weather/releases" in page
    assert ESCAPED_PILL in page and "v1.7.0rc1" not in page
    with patch.object(modules_changelog, "find_entry_point", return_value=widget(url="https://pypi.org/x")):
        assert "no GitHub repository" in client.get("/admin/panels/modules/changelog/mirrordash_weather").text
    with patch.object(modules_changelog, "find_entry_point", return_value=widget()), patch.object(modules_changelog, "site_name", return_value="w"), \
         patch.object(modules_changelog, "fetch_json_cached", AsyncMock(return_value=None)):
        assert "Couldn't fetch the release notes from GitHub" in client.get("/admin/panels/modules/changelog/mirrordash_weather").text


def test_system_changelog_route(client):
    with patch.object(updates_changelog, "get_core_version", return_value="0.24.0"), patch.object(updates_changelog, "installed_os_build", return_value="20261218-0912"), \
         patch.object(updates_changelog, "prerelease_enabled", return_value=False), patch.object(modules_changelog, "fetch_json_cached", AsyncMock(return_value=SYSTEM)):
        app_page = client.get("/admin/panels/system/changelog/app").text
        os_page = client.get("/admin/panels/system/changelog/os").text
    assert "MirrorDash changelog" in app_page and "v0.23.1" in app_page and "-os1" not in app_page
    assert "System changelog" in os_page and "v0.24.0-os1" in os_page and "v0.24.1-os1" not in os_page
    assert client.get("/admin/panels/system/changelog/other").status_code == 404


def test_whats_new_route(client):
    notifications.add("info", "Weather updated to 1.6.0", changes={"kind": "module", "module": "mirrordash_weather", "from": "1.5.1", "to": "1.6.0"})
    notifications.add("info", "Old one without changes")
    notifications.add("info", "System updated", changes={"kind": "os", "from": "20261201-0800", "to": "20261218-0912"})
    by_text = {item["text"]: item["id"] for item in notifications.items()}
    with patch.object(modules_changelog, "find_entry_point", return_value=widget("v1.6.0")), patch.object(modules_changelog, "site_name", return_value="w"), \
         patch.object(updates_changelog, "installed_os_build", return_value="20261218-0912"), patch.object(updates_changelog, "prerelease_enabled", return_value=False), \
         patch.object(modules_changelog, "fetch_json_cached", AsyncMock(side_effect=lambda url, **kw: SYSTEM if "MirrorDash" in url else MODULE)):
        module_page = client.get(f"/admin/notifications/{by_text['Weather updated to 1.6.0']}/whats-new").text
        os_page = client.get(f"/admin/notifications/{by_text['System updated']}/whats-new").text
    assert "Weather: what&#39;s new" in module_page or "Weather: what's new" in module_page
    assert "v1.5.1 → v1.6.0" in module_page and "Full changelog" in module_page and "/admin/panels/modules/changelog/mirrordash_weather" in module_page
    assert module_page.count(ESCAPED_PILL) == 1 and "v1.5.0" not in module_page
    assert "v0.23.1-os1 → v0.24.0-os1" in os_page and "/admin/panels/system/changelog/os" in os_page
    assert client.get(f"/admin/notifications/{by_text['Old one without changes']}/whats-new").status_code == 404
