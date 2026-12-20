# SPDX-License-Identifier: AGPL-3.0-only
"""Which GitHub release of a module an update check offers: the newest stable one, or with the module's
"Test versions" switch on the highest version of all, pre-releases included (ARCHITECTURE #41)."""

import re

from mirrordash_core.config import version_key
from mirrordash_core.fetch import answered_at, fetch_json_cached

API = "https://api.github.com/repos"
HEADERS = {"Accept": "application/vnd.github.v3+json"}
CHANGELOG_COUNT = 5  # releases the always-there Changelog shows


def releases_url(owner: str, repo: str, per_page: int = 20) -> str:
    """The one list of a repository's newest releases that every view of them reads (update check,
    notes, changelog), so GitHub's 60 requests an hour go as far as possible."""
    return f"{API}/{owner}/{repo}/releases?per_page={per_page}"


def highest_release(releases: object, test_versions: bool = True) -> dict | None:
    """The release with the highest version in GitHub's list (drafts skipped, pre-releases only with
    test_versions; a tag that isn't a version sorts lowest), else None."""
    tagged = [release for release in releases if isinstance(release, dict) and release.get("tag_name")
              and not release.get("draft") and (test_versions or not release.get("prerelease"))] if isinstance(releases, list) else []
    return max(tagged, key=lambda release: version_key(release["tag_name"].lstrip("v")), default=None)


async def candidate_release(owner: str, repo: str, test_versions: bool, max_age: float) -> tuple[dict | None, float | None]:
    """(the release to offer or None, when GitHub's answer was fetched). One request, cached like every update
    check and shared with the notes and the changelog: the list of the 20 newest releases (releases_url), of which
    the highest is offered, a pre-release only with test_versions."""
    url = releases_url(owner, repo)
    data = await fetch_json_cached(url, headers=HEADERS, max_age=max_age)
    return highest_release(data, test_versions), answered_at(url)


def release_notes(releases: object, installed: str, offered: str, test_versions: bool, mark_offered: bool = False) -> str | None:
    """Markdown of the notes of every release after `installed` up to and including `offered`, newest first,
    each under "## vX.Y.Z (date)"; test versions only with test_versions. None when GitHub's answer isn't a list.
    The "**Full Changelog**: ..." line GitHub adds is dropped; a release without text says so.
    mark_offered: the offered version's heading gets the "Installed" pill (What's new, after the update)."""
    if not isinstance(releases, list):
        return None
    shown = [r for r in releases if isinstance(r, dict) and r.get("tag_name") and not r.get("draft")
             and (test_versions or not r.get("prerelease"))
             and version_key(installed) < version_key(r["tag_name"].lstrip("v")) <= version_key(offered)]
    shown.sort(key=lambda r: version_key(r["tag_name"].lstrip("v")), reverse=True)
    return "\n\n".join(release_section(release, installed=mark_offered and same_version(release, offered)) for release in shown)


def same_version(release: dict, version: str) -> bool:
    return version_key(release["tag_name"].lstrip("v")) == version_key(version.lstrip("v"))


def changelog_notes(releases: object, installed: str | None, test_versions: bool, count: int = CHANGELOG_COUNT) -> str | None:
    """Markdown of the `count` newest releases, newest first by version, drafts skipped and test versions only
    with test_versions; the `installed` version's heading gets the "Installed" pill. None when GitHub's answer isn't a list."""
    if not isinstance(releases, list):
        return None
    shown = [r for r in releases if isinstance(r, dict) and r.get("tag_name") and not r.get("draft") and (test_versions or not r.get("prerelease"))]
    shown.sort(key=lambda r: version_key(r["tag_name"].lstrip("v")), reverse=True)
    return "\n\n".join(release_section(r, installed=bool(installed) and same_version(r, installed)) for r in shown[:count])


def release_section(release: dict, drop: str = "", installed: bool = False) -> str:
    """One release as "## vX.Y.Z (date)" and its text, without GitHub's Full Changelog line and any line
    matching the regex `drop`. installed: the heading carries the "Installed" pill (admin.css .rel-installed)."""
    body = re.sub(r"^\**Full Changelog\**:.*$", "", release.get("body") or "", flags=re.M | re.I)
    if drop:
        body = re.sub(drop, "", body, flags=re.M)
    date = f" ({release['published_at'][:10]})" if release.get("published_at") else ""
    pill = ' <span class="rel-installed">Installed</span>' if installed else ""
    return f"## {release['tag_name']}{date}{pill}\n\n{body.strip() or 'No notes for this version.'}"
