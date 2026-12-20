# SPDX-License-Identifier: AGPL-3.0-only
"""MirrorDash's and the system's Changelog and "What's new" (the machinery is modules/changelog.py), and the
bell's "What's new" for any of the three kinds: "module", "app" (MirrorDash) or "os" (the system)."""

from mirrordash_core.config import get_core_version
from mirrordash_core.features.modules.changelog import (
    Source,
    changelog,
    module_source,
    whats_new,
)
from mirrordash_core.features.updates.notes import (
    ALL_RELEASES,
    app_changelog,
    app_notes,
    os_changelog,
    os_notes,
    os_tag,
)
from mirrordash_core.features.updates.service import (
    RELEASES_PER_PAGE,
    RELEASES_URL,
    format_build,
    prerelease_enabled,
)
from mirrordash_core.host import installed_os_build


def system_source(kind: str) -> Source:
    """MirrorDash (app) or the system (os) as the Changelog reads it: the page the system update check reads too."""
    app = kind == "app"
    return Source("MirrorDash" if app else "System", RELEASES_URL.format(per_page=RELEASES_PER_PAGE, page=1), ALL_RELEASES,
                  get_core_version() if app else installed_os_build() or "", prerelease_enabled())


async def system_changelog(kind: str) -> dict | str:
    return await changelog(system_source(kind), app_changelog if kind == "app" else os_changelog)


def _os_label(releases: object, build: str) -> str:
    """A system build as its release tag (v0.24.0-os1) when the releases list it, else as a date."""
    tag = os_tag(releases, build)
    return format_build(build) if tag == build else f"v{tag}"


async def notification_whats_new(changes: dict) -> dict | str:
    """What an update brought, from what versions.py stored with its notification ({"kind", "module", "from", "to"})."""
    kind, module_name = changes.get("kind"), changes.get("module") or ""
    if kind == "module":
        return await whats_new(module_source(module_name), changes["from"], changes["to"], f"/admin/panels/modules/changelog/{module_name}")
    if kind not in ("app", "os"):
        return "No notes for this update."
    return await whats_new(system_source(kind), changes["from"], changes["to"], f"/admin/panels/system/changelog/{kind}",
                           *((app_notes,) if kind == "app" else (os_notes, _os_label)))
