# SPDX-License-Identifier: AGPL-3.0-only
"""What changed between the installed MirrorDash or system and the one an update offers: the notes of the
GitHub releases in between, in the same Markdown as a module's (modules/releases.py). App releases are tagged
vX.Y.Z, system ones vX.Y.Z-osN; both are releases of the same repository."""

from mirrordash_core.config import version_key
from mirrordash_core.features.modules.releases import (
    CHANGELOG_COUNT,
    changelog_notes,
    release_notes,
    release_section,
)
from mirrordash_core.features.updates.service import BUNDLE_NAME

# The build line the image's release text ends with: about the build run, not about what changed
BUILD_LINE = r"^Image built from .*$"
# The route reads only GitHub's newest page of releases; a mirror further behind gets this link for the rest
ALL_RELEASES = "https://github.com/Menturan/MirrorDash/releases"


def _with_older(notes: str, reached: bool) -> str:
    """The notes, and a link to every release when the page doesn't reach back to the installed version."""
    return notes if reached else f"{notes}\n\nOlder versions: [all releases on GitHub]({ALL_RELEASES})".lstrip()


def _is_os(release: object) -> bool:
    return isinstance(release, dict) and "-os" in str(release.get("tag_name"))


def app_notes(releases: object, installed: str, offered: str, test_versions: bool, mark_offered: bool = False) -> str | None:
    """Notes of the app releases after `installed` up to `offered`, newest first (None if GitHub didn't answer).
    mark_offered: the offered version carries the "Installed" pill."""
    if not isinstance(releases, list):
        return None
    apps = [r for r in releases if not _is_os(r) and isinstance(r, dict) and r.get("tag_name")]
    reached = any(version_key(r["tag_name"].lstrip("v")) <= version_key(installed) for r in apps)
    return _with_older(release_notes(apps, installed, offered, test_versions, mark_offered), reached)


def _build(release: dict) -> str | None:
    for asset in release.get("assets") or []:
        match = BUNDLE_NAME.match(asset.get("name", ""))
        if match:
            return match.group(1)
    return None


def os_notes(releases: object, installed_build: str, offered_build: str, test_versions: bool, mark_offered: bool = False) -> str | None:
    """Notes of the system releases built after `installed_build` up to `offered_build`, newest first.
    Compared by the bundle's build stamp: a -osN tag isn't a version (version_key can't read it)."""
    if not isinstance(releases, list):
        return None
    shown = [(build, r) for r in releases if _is_os(r) and not r.get("draft") and (test_versions or not r.get("prerelease"))
             and (build := _build(r)) and installed_build < build <= offered_build]
    shown.sort(key=lambda pair: pair[0], reverse=True)
    reached = any(_is_os(r) and (build := _build(r)) and build <= installed_build for r in releases)
    return _with_older("\n\n".join(release_section(r, BUILD_LINE, mark_offered and build == offered_build) for build, r in shown), reached)


def app_changelog(releases: object, installed: str, test_versions: bool) -> str | None:
    """The newest app releases, the installed version marked (None if GitHub didn't answer)."""
    return changelog_notes([r for r in releases if not _is_os(r)] if isinstance(releases, list) else None, installed, test_versions)


def os_changelog(releases: object, installed_build: str, test_versions: bool, count: int = CHANGELOG_COUNT) -> str | None:
    """The newest system releases (by build, newest first), the installed build marked."""
    if not isinstance(releases, list):
        return None
    built = [(build, r) for r in releases if _is_os(r) and not r.get("draft") and (test_versions or not r.get("prerelease")) and (build := _build(r))]
    built.sort(key=lambda pair: pair[0], reverse=True)
    return "\n\n".join(release_section(r, BUILD_LINE, build == installed_build) for build, r in built[:count])


def os_tag(releases: object, build: str) -> str:
    """The release tag (0.23.1-os1) of a build when the releases list it, else the build stamp."""
    return next((r["tag_name"].lstrip("v") for r in releases if _is_os(r) and _build(r) == build), build) if isinstance(releases, list) else build
