# SPDX-License-Identifier: AGPL-3.0-only
"""The notes modal's two always-available views of a repository's releases: the Changelog (the newest few,
the installed one marked) and "What's new" (what an update brought, from the bell). Both read the one list of
releases the update checks already cache, for up to an hour (release notes hardly change), and fetch only when
someone asks. This file holds what a module and MirrorDash and the system share; the latter two are in
updates/changelog.py."""

import contextlib
import json
import re
from collections.abc import Callable
from typing import NamedTuple

from fastapi.responses import HTMLResponse

from mirrordash_core.admin import templates
from mirrordash_core.config import load_config
from mirrordash_core.features.modules.module_files import find_entry_point, site_name
from mirrordash_core.features.modules.releases import (
    CHANGELOG_COUNT,
    HEADERS,
    changelog_notes,
    release_notes,
    releases_url,
)
from mirrordash_core.features.modules.service import (
    github_owner_repo,
    installed_repo,
    module_title,
)
from mirrordash_core.fetch import fetch_json_cached

FAILED = "Couldn't fetch the release notes from GitHub. Try again later."
NOT_GITHUB = "This module has no GitHub repository to read its changelog from."
MAX_AGE = 3600


class Source(NamedTuple):
    name: str
    url: str  # the list of releases (the one the update checks read)
    all_releases: str  # the page of every release on GitHub
    installed: str
    test_versions: bool


def module_source(module_name: str) -> Source | None:
    """A module whose GitHub repository is known, the same way its row's Changelog link knows it (its git URL or a
    Project-URL, service.installed_repo), else None. Installed: the tag it was installed from, else its version."""
    ep = find_entry_point(module_name)
    owner_repo = github_owner_repo(installed_repo(ep.dist)) if ep and ep.dist else None
    if not owner_repo:
        return None
    direct_url = {}
    with contextlib.suppress(Exception):
        direct_url = json.loads(ep.dist.read_text("direct_url.json") or "{}")
    revision = (direct_url.get("vcs_info") or {}).get("requested_revision") or ""
    return Source(module_title(ep.dist.name), releases_url(*owner_repo), f"https://github.com/{owner_repo[0]}/{owner_repo[1]}/releases",
                  revision if re.match(r"v?\d", revision) else ep.dist.version,
                  site_name(ep) in load_config().get("module_test_versions", []))


async def changelog(source: Source | None, notes: Callable = changelog_notes) -> dict | str:
    """The notes modal's context for the Changelog, or the plain message to show instead. `notes` makes the
    Markdown from the releases, the installed version and the test versions switch."""
    if not source:
        return NOT_GITHUB
    text = notes(await fetch_json_cached(source.url, headers=HEADERS, max_age=MAX_AGE), source.installed, source.test_versions)
    if text is None:
        return FAILED
    return {"summary": source.name, "heading": f"{source.name} changelog", "subtitle": f"The {CHANGELOG_COUNT} newest releases",
            "description": text or "No releases yet.", "footer_link": {"text": "All releases on GitHub", "url": source.all_releases}}


async def whats_new(source: Source | None, before: str, after: str, more: str, notes: Callable = release_notes,
                    label: Callable = lambda releases, version: f"v{version}") -> dict | str:
    """The same for what an update brought, from `before` to `after` (test versions count: they ran); `more` is the
    address of the Changelog the footer link loads."""
    if not source:
        return NOT_GITHUB
    releases = await fetch_json_cached(source.url, headers=HEADERS, max_age=MAX_AGE)
    text = notes(releases, before, after, True, True)
    if text is None:
        return FAILED
    return {"summary": source.name, "heading": f"{source.name}: what's new", "subtitle": f"{label(releases, before)} → {label(releases, after)}",
            "description": text or "No notes found for this update.", "footer_link": {"text": "Full changelog", "load": more}}


def html(page: dict | str) -> HTMLResponse:
    """What a route answers: the notes modal's content, or the plain message."""
    return HTMLResponse(content=page if isinstance(page, str) else templates.get_template("module_notes.html").render(**page))
