# SPDX-License-Identifier: AGPL-3.0-only
"""Which GitHub release of a module an update check offers: the newest stable one, or with the module's
"Test versions" switch on the highest version of all, pre-releases included (ARCHITECTURE #41)."""

import re

from mirrordash_core.config import version_key
from mirrordash_core.fetch import answered_at, fetch_json_cached

API = "https://api.github.com/repos"
HEADERS = {"Accept": "application/vnd.github.v3+json"}


def highest_release(releases: object) -> dict | None:
    """The release with the highest version in GitHub's list (drafts skipped; a tag that isn't a version
    sorts lowest), else None."""
    tagged = [release for release in releases if isinstance(release, dict) and release.get("tag_name")
              and not release.get("draft")] if isinstance(releases, list) else []
    return max(tagged, key=lambda release: version_key(release["tag_name"].lstrip("v")), default=None)


async def candidate_release(owner: str, repo: str, test_versions: bool, max_age: float) -> tuple[dict | None, float | None]:
    """(the release to offer or None, when GitHub's answer was fetched). One request either way, cached like
    every update check: /releases/latest is the newest stable release (GitHub never returns a pre-release
    there); with test_versions the list of the 20 newest releases is asked instead."""
    url = f"{API}/{owner}/{repo}/releases" + ("?per_page=20" if test_versions else "/latest")
    data = await fetch_json_cached(url, headers=HEADERS, max_age=max_age)
    if test_versions:
        release = highest_release(data)
    else:
        release = data if isinstance(data, dict) and data.get("tag_name") else None
    return release, answered_at(url)


def release_notes(releases: object, installed: str, offered: str, test_versions: bool) -> str | None:
    """Markdown of the notes of every release after `installed` up to and including `offered`, newest first,
    each under "## vX.Y.Z (date)"; test versions only with test_versions. None when GitHub's answer isn't a list.
    The "**Full Changelog**: ..." line GitHub adds is dropped; a release without text says so."""
    if not isinstance(releases, list):
        return None
    shown = [r for r in releases if isinstance(r, dict) and r.get("tag_name") and not r.get("draft")
             and (test_versions or not r.get("prerelease"))
             and version_key(installed) < version_key(r["tag_name"].lstrip("v")) <= version_key(offered)]
    shown.sort(key=lambda r: version_key(r["tag_name"].lstrip("v")), reverse=True)
    return "\n\n".join(release_section(release) for release in shown)


def release_section(release: dict, drop: str = "") -> str:
    """One release as "## vX.Y.Z (date)" and its text, without GitHub's Full Changelog line and any line
    matching the regex `drop`."""
    body = re.sub(r"^\**Full Changelog\**:.*$", "", release.get("body") or "", flags=re.M | re.I)
    if drop:
        body = re.sub(drop, "", body, flags=re.M)
    date = f" ({release['published_at'][:10]})" if release.get("published_at") else ""
    return f"## {release['tag_name']}{date}\n\n{body.strip() or 'No notes for this version.'}"
