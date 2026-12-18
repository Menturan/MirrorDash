"""Notes of a MirrorDash or system update (features/updates/notes.py): which releases are shown, and the route's login."""
from unittest.mock import patch

from fastapi.testclient import TestClient

from mirrordash_core.app import app
from mirrordash_core.features.updates.notes import app_notes, os_notes


def _release(tag, body="Changes.", prerelease=False, build=None):
    assets = [{"name": f"mirrordash-os-v{tag.split('-')[0]}-{build}.raucb"}] if build else []
    return {"tag_name": tag, "body": body, "prerelease": prerelease, "published_at": "2026-12-01T10:00:00Z", "assets": assets}


RELEASES = [
    _release("v0.22.1", "App 22.1"),
    _release("v0.22.0-os1", "OS image.\n\nImage built from abc (Actions run 1).", build="20261215-1000"),
    _release("v0.22.1rc1", "App rc", prerelease=True),
    _release("v0.22.0", "App 22.0"),
    _release("v0.21.5-os3", "OS older", build="20261210-1000"),
    _release("v0.21.5-os4", "OS test", prerelease=True, build="20261212-1000"),
    _release("v0.21.5", "App 21.5"),
]


def test_app_notes_skip_os_tags_and_the_installed_version():
    notes = app_notes(RELEASES, "0.21.5", "0.22.1", False)
    assert notes.index("## v0.22.1 ") < notes.index("## v0.22.0 ")
    assert "-os" not in notes and "rc1" not in notes and "App 21.5" not in notes


def test_app_notes_with_test_versions_and_an_upper_bound():
    assert "## v0.22.1rc1" in app_notes(RELEASES, "0.22.0", "0.22.1", True)
    assert "v0.22.1" not in app_notes(RELEASES, "0.21.5", "0.22.0", False)
    assert app_notes({"message": "rate limit"}, "0.21.5", "0.22.1", False) is None


def test_os_notes_by_build_without_the_build_line():
    notes = os_notes(RELEASES, "20261210-1000", "20261215-1000", False)
    assert "## v0.22.0-os1" in notes and "OS image." in notes
    assert "Image built from" not in notes and "os3" not in notes and "os4" not in notes
    assert "## v0.21.5-os4" in os_notes(RELEASES, "20261210-1000", "20261215-1000", True)


def test_notes_route_needs_login():
    from tests.test_api_admin import MOCK_CONFIG
    with patch("mirrordash_core.admin.load_config", return_value=MOCK_CONFIG):
        assert TestClient(app).get("/admin/panels/system/notes/os").status_code == 401


def test_a_link_to_github_when_the_page_doesnt_reach_the_installed_version():
    assert "all releases on GitHub" not in app_notes(RELEASES, "0.21.5", "0.22.1", False)
    assert "## v0.22.0 " in app_notes(RELEASES, "0.20.0", "0.22.1", False)
    assert "all releases on GitHub" in app_notes(RELEASES, "0.20.0", "0.22.1", False)
    assert "all releases on GitHub" not in os_notes(RELEASES, "20261210-1000", "20261215-1000", False)
    assert "all releases on GitHub" in os_notes(RELEASES, "20261101-1000", "20261215-1000", False)
