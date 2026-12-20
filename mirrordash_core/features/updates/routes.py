# SPDX-License-Identifier: AGPL-3.0-only
"""The admin page's update buttons: check for and install a MirrorDash update or an OS update, rebuild
the app's venv, and the nightly automatic update the OS image's timer asks for. The work is in service.py."""

import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from mirrordash_core.admin import (
    BOOT_ID,
    from_the_mirrors_os,
    job_response,
    notify,
    require_api_key,
    start_job,
    templates,
)
from mirrordash_core.features.backup.automatic import automatic_backup
from mirrordash_core.features.modules.changelog import html as changelog_html
from mirrordash_core.features.modules.service import module_title
from mirrordash_core.features.updates.catch_up import note_round
from mirrordash_core.features.updates.changelog import system_changelog
from mirrordash_core.features.updates.known import known_updates
from mirrordash_core.features.updates.notes import app_notes, os_notes
from mirrordash_core.features.updates.service import (
    RELEASES_URL,
    auto_update,
    check_os_update,
    format_build,
    incompatible,
    prerelease_enabled,
    rebuild_venv,
    update_core,
    update_os,
)
from mirrordash_core.fetch import fetch_json_cached
from mirrordash_core.host import run_in_background, run_restart

logger = logging.getLogger("mirrordash.core.updates")
router = APIRouter(prefix="/admin")


@router.post("/restart", dependencies=[Depends(require_api_key)])
async def restart_system() -> dict:
    """Restart the app; the answer's boot_id lets the page tell when the new one is up."""
    logger.info("System restart requested by admin client.")
    run_in_background(run_restart())
    return {"status": "success", "message": "Restarting…", "boot_id": BOOT_ID}


@router.get("/panels/system/update-check", dependencies=[Depends(require_api_key)])
async def get_system_update_check(force: bool = False):
    """One check, two answers: MirrorDash's goes into #core-update-result (the response itself), the
    system's into #os-update-result (an out-of-band swap; that section only exists on A/B images).
    When both have an update, the system goes first: a new MirrorDash can count on something only
    the new system has, while a new system works with the MirrorDash already installed.
    Without force it shows the last check's answer (known.py); the Check for Updates button forces a new one."""
    known = await known_updates(force)
    app, os_update, modules = known["core"], known["os"], known["modules"]
    system_first = isinstance(os_update, dict) and os_update.get("update_available", False)
    content = _app_update_html(app, system_first)
    if not (isinstance(os_update, dict) and not os_update.get("supported")):
        content += f'<div id="os-update-result" hx-swap-oob="innerHTML">{_os_update_html(os_update)}</div>'
    if isinstance(modules, BaseException):
        modules_html, checked = _render("update_modules.html", error=str(modules)), known["checked_at"]
    else:
        modules_html, checked = _render("update_modules.html", updates=[{**u, "title": module_title(u["package_name"])} for u in modules[0]]), min(known["checked_at"], modules[1] or known["checked_at"])
    content += f'<div id="modules-update-result" hx-swap-oob="innerHTML">{modules_html}</div>'
    content += f'<span id="update-checked-at" hx-swap-oob="innerHTML">Last checked {_clock(checked)}</span>'
    return HTMLResponse(content=content)


@router.get("/panels/system/changelog/{kind}", dependencies=[Depends(require_api_key)])
async def get_system_changelog(kind: str):
    """The newest releases of MirrorDash (kind: app) or the system (os), the installed one marked."""
    if kind not in ("app", "os"):
        raise HTTPException(status_code=404, detail="Unknown kind of update")
    return changelog_html(await system_changelog(kind))


@router.get("/panels/system/notes/{kind}", dependencies=[Depends(require_api_key)])
async def get_update_notes(kind: str):
    """What changed in the update the Updates card offers (kind: app or os), in the notes modal: the notes of
    the GitHub releases between the installed version and the offered one. The page is the one the system
    update check reads, so the notes normally cost no new request to GitHub."""
    if kind not in ("app", "os"):
        raise HTTPException(status_code=404, detail="Unknown kind of update")
    update = (await known_updates())["core" if kind == "app" else "os"]
    if isinstance(update, BaseException) or not update.get("update_available"):
        return HTMLResponse(content="No update to show notes for.")
    # ponytail: the newest 20 releases; an installed version further back shows the ones that fit (more pages: find_os_bundle's loop)
    releases = await fetch_json_cached(RELEASES_URL.format(per_page=20, page=1), headers={"Accept": "application/vnd.github+json"}, max_age=60)
    test_versions = prerelease_enabled()
    if kind == "app":
        description = app_notes(releases, update["current_version"], update["latest_version"], test_versions)
        summary, latest = "MirrorDash", update["latest_version"]
    else:
        description = os_notes(releases, update["installed_build"], update["bundle"]["build"], test_versions)
        summary, latest = "System", update["bundle"]["tag"].lstrip("v")
    if description is None:
        return HTMLResponse(content="Couldn't fetch the release notes from GitHub. Try again later.")
    return HTMLResponse(content=templates.get_template("module_notes.html").render(
        summary=summary, latest_version=latest, description=description or "No notes found for this update."))


def _clock(timestamp: float) -> str:
    """A time of day as the mirror shows it (Language & location → time format)."""
    from mirrordash_core.config import load_config
    twelve_hour = load_config().get("globals", {}).get("time_format") == "12h"
    return datetime.fromtimestamp(timestamp).strftime("%-I:%M %p" if twelve_hour else "%H:%M")


def _app_update_html(data: dict | BaseException, system_first: bool) -> str:
    if isinstance(data, BaseException):
        return _render("update_app.html", error=getattr(data, "detail", None) or str(data))
    blocked = incompatible if incompatible.get("version") == data.get("latest_version") else None
    return _render("update_app.html", data=data, system_first=system_first, blocked=blocked)


def _os_update_html(data: dict | BaseException) -> str:
    """The system's part of the check (A/B OS updates, see service.check_os_update)."""
    if isinstance(data, BaseException):
        return _render("update_os.html", error=getattr(data, "detail", None) or str(data))
    from mirrordash_core.config import load_config
    from mirrordash_core.features.updates.service import skipped_os_build
    skip_build = skipped_os_build(load_config())
    return _render("update_os.html", data=data, format_build=format_build, skip_build=skip_build)


def _render(name: str, **context) -> str:
    return templates.get_template(name).render(**context)


@router.post("/panels/system/update-trigger", dependencies=[Depends(require_api_key)])
async def trigger_system_update(skip: str = ""):
    """skip: modules (entry point names, comma-separated) to turn off, see "Install Anyway"."""
    modules = tuple(name for name in skip.split(",") if name)
    job_id = start_job(lambda: update_core(modules), failure="MirrorDash couldn't be updated")
    return job_response(job_id, "Updating MirrorDash", "Installing the new version. This can take a few minutes…",
                        "MirrorDash was updated successfully.")


@router.post("/panels/system/os-update-trigger", dependencies=[Depends(require_api_key)])
async def trigger_os_update():
    # Asked again here rather than taken from the page: only the newest bundle from GitHub is installed
    try:
        data = await check_os_update()
    except Exception as e:
        return notify(f"Failed to check for system updates: {e}", "error")
    if not data.get("update_available"):
        return notify("There is no newer system to install.", "error")
    bundle = data["bundle"]
    job_id = start_job(lambda: update_os(bundle))
    return job_response(job_id, "Updating the system",
                        "Downloading and installing the new system, then restarting. This takes 10–30 minutes; "
                        "keep the mirror plugged in.",
                        "The mirror started the new system. If it doesn't work with it, it goes back to the old one "
                        "by itself within a few minutes.",
                        max_seconds=3600)


@router.post("/panels/system/rebuild-venv", dependencies=[Depends(require_api_key)])
async def trigger_rebuild_venv():
    job_id = start_job(rebuild_venv)
    return job_response(job_id, "Reinstalling MirrorDash", "Installing MirrorDash and its modules again. This can take several minutes…",
                        "MirrorDash and its modules were installed again.")


@router.post("/auto-update")
async def post_auto_update(request: Request) -> dict:
    """The OS image's nightly timer (mirrordash-auto-update.timer) calls this. Only from the mirror's
    OS (the local token), so it needs no password; what it may do is what Settings → Updates already allows."""
    if not from_the_mirrors_os(request):
        raise HTTPException(status_code=403, detail="Only from the mirror itself")
    return await nightly_round()


async def nightly_round() -> dict:
    """What a night does: the backup, then the update. Also after a start, for a mirror that was off at
    night (catch_up.py)."""
    # This week's automatic backup first (the way back if the storage partition breaks), and before an
    # update changes anything. One that fails never holds the update back.
    try:
        backup = await automatic_backup()
    except Exception as e:
        backup = "failed"
        logger.error(f"Automatic backup failed: {e}", exc_info=True)
    started = await auto_update()
    if started not in ("off", "busy"):
        note_round()
    logger.info(f"Automatic backup: {backup}; automatic update: {started}")
    return {"started": started, "backup": backup}
