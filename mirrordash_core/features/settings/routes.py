# SPDX-License-Identifier: AGPL-3.0-only
"""The admin page's Settings tab: the global settings form (language, location, time format), privacy
mode, developer logging, measuring and resetting the mirror to how it came."""

import json
import logging
import re
import time
from datetime import datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from mirrordash_core.admin import (
    events_header,
    job_response,
    notify,
    require_api_key,
    start_job,
    templates,
)
from mirrordash_core.config import get_core_version, load_config, save_config
from mirrordash_core.features.measure import watch as measure_watch
from mirrordash_core.features.modules.client import module_host
from mirrordash_core.features.modules.module_files import find_entry_point
from mirrordash_core.features.modules.schema import get_module_schema, validate_config
from mirrordash_core.features.power.privacy import (
    privacy_on,
    screen_message,
    set_privacy,
)
from mirrordash_core.features.settings.dev_logging import (
    clear_saved_journal,
    dev_logging_available,
    dev_logging_until,
    saved_journal_mb,
    set_dev_logging,
)
from mirrordash_core.features.settings.globals_schema import get_globals_schema
from mirrordash_core.features.settings.hardware_report import report_url
from mirrordash_core.features.settings.ssh import get_ssh_status
from mirrordash_core.features.updates.service import format_build
from mirrordash_core.forms import cast_values_by_schema, read_form
from mirrordash_core.host import (
    apply_system_timezone,
    installed_os_build,
    installed_os_version,
    run_command,
    run_in_background,
)
from mirrordash_core.screen import manager

logger = logging.getLogger("mirrordash.core.settings")
router = APIRouter(prefix="/admin")


@router.get("/panels/config", dependencies=[Depends(require_api_key)])
async def get_panel_config(request: Request):
    config = load_config()
    globals_schema = await get_globals_schema()
    globals_data = config.get("globals", {})

    from mirrordash_core.forms import render_schema_form
    visual_form_html = render_schema_form(globals_schema, globals_data, "globals")
    raw_json_str = json.dumps(globals_data, indent=2)

    current_version = get_core_version()

    return templates.TemplateResponse(
        request=request,
        name="admin_config.html",
        context={
            "visual_form_html": visual_form_html,
            "raw_json_str": raw_json_str,
            "current_version": current_version,
            "prerelease": config.get("system", {}).get("prerelease", False),
            "auto_update": config.get("system", {}).get("auto_update", True),
            "auto_update_modules": config.get("system", {}).get("auto_update_modules", False),
            "auto_update_catch_up": config.get("system", {}).get("auto_update_catch_up", False),
            "ssh": await get_ssh_status(),
            "privacy": privacy_on(config),
            # None where there are no system updates (an image from before A/B, a development machine)
            "os_build": format_build(build) if (build := installed_os_build()) else None,
            "os_version": installed_os_version(),
            **dev_logging_context(),
            **measure_context(config),
        }
    )


@router.get("/hardware-report", dependencies=[Depends(require_api_key)])
async def hardware_report():
    """The project's hardware report on GitHub, filled in with this mirror's Pi, RAM, screen and versions."""
    return RedirectResponse(await report_url(), status_code=303)


# --- Developer logging (dev_logging.py): its own small form, re-rendered after every change ---

def dev_logging_context() -> dict:
    return {"dev_logging_available": dev_logging_available(), "dev_logging_until": dev_logging_until(),
            "saved_journal_mb": saved_journal_mb()}


def _dev_logging_response(request: Request, message: str) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="admin_dev_logging.html", context=dev_logging_context(),
                                      headers=events_header(**{"md-notify": {"message": message, "kind": "success"}}))


@router.post("/panels/system/dev-logging", dependencies=[Depends(require_api_key)])
async def toggle_dev_logging(request: Request):
    on = (await read_form(request)).get("on") in (True, "true")
    await set_dev_logging(on)
    return _dev_logging_response(request, "Developer logging is on for 7 days." if on else "Developer logging is off.")


@router.post("/panels/system/dev-logging/clear", dependencies=[Depends(require_api_key)])
async def clear_dev_logging(request: Request):
    await clear_saved_journal()
    return _dev_logging_response(request, "The saved system log is deleted.")


# --- Measuring over days (features/measure): its own small form too ---

def measure_context(config: dict) -> dict:
    until = measure_watch.on_until(config)
    return {"measure_until": datetime.fromtimestamp(until) if until else None}


@router.post("/panels/system/measure", dependencies=[Depends(require_api_key)])
async def toggle_measure(request: Request):
    """On for 20 days from now, or off. The measuring reads it every round, so no restart."""
    on = (await read_form(request)).get("on") in (True, "true")
    config = load_config()
    system_cfg = config.setdefault("system", {})
    if on:
        system_cfg["measure_until"] = int(time.time()) + measure_watch.DURATION
    else:
        system_cfg.pop("measure_until", None)
    save_config(config)
    return templates.TemplateResponse(
        request=request, name="admin_measure.html", context=measure_context(config),
        headers=events_header(**{"md-notify": {"message": "Measuring is on for 20 days." if on else "Measuring is off.",
                                               "kind": "success"}}))


@router.post("/panels/config/save-visual", dependencies=[Depends(require_api_key)])
async def save_panel_config_visual(request: Request):
    parsed = await read_form(request)

    globals_data = parsed.get("globals", {})
    globals_schema = await get_globals_schema()
    globals_data = cast_values_by_schema(globals_data, globals_schema)

    config = load_config()
    old_timezone = config.get("globals", {}).get("timezone")
    config["globals"] = globals_data

    try:
        validate_config(config)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    save_config(config)

    if globals_data.get("timezone") and globals_data["timezone"] != old_timezone:
        run_in_background(apply_system_timezone(globals_data["timezone"]))
    await manager.broadcast(screen_message(config))  # the screen-wide settings, without reloading the page
    await module_host.reload_modules()

    return notify("Saved.")


@router.post("/panels/config/privacy", dependencies=[Depends(require_api_key)])
async def post_privacy(request: Request):
    """The Settings tab's privacy mode switch (power/privacy.py)."""
    on = (await read_form(request)).get("on") in (True, "true")
    await set_privacy(on)
    return notify("Privacy mode is on: only the modules marked for it are shown." if on else "Privacy mode is off.")


@router.get("/panels/config/add-array-item", dependencies=[Depends(require_api_key)])
async def add_array_item_route(
    name_prefix: str,
    array_key: str,
    index: int,
    item_title: str,
    module_name: str | None = None
):
    sub_properties, required = {}, []
    if name_prefix == "globals":
        schema = await get_globals_schema()
        sub_properties = schema.get("properties", {}).get(array_key, {}).get("items", {}).get("properties", {})
    elif name_prefix.startswith("modules["):
        match = re.match(r"^modules\[([^\]]+)\]", name_prefix)
        if match:
            instance_id = match.group(1)
            if not module_name:
                from mirrordash_core.config import load_config
                config = load_config()
                inst_cfg = config.get("modules", {}).get(instance_id, {})
                module_name = inst_cfg.get("module", instance_id)
            ep = find_entry_point(str(module_name))
            schema = get_module_schema(ep) if ep else None
            if schema:
                try:
                    items = schema.get("properties", {}).get(array_key, {}).get("items", {})
                    sub_properties, required = items.get("properties", {}), items.get("required", [])
                except AttributeError:  # a schema of the wrong shape
                    pass

    from mirrordash_core.forms import render_array_item
    try:
        html = render_array_item(
            name_prefix=name_prefix,
            array_key=array_key,
            sub_properties=sub_properties,
            index=index,
            item_val={},
            item_title=item_title,
            required=required if isinstance(required, list) else [],
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return HTMLResponse(content=html)


RESET_HELPER = "/usr/local/bin/mirrordash-factory-reset"  # an OS image file; its sudo rule allows only --yes


@router.post("/panels/system/factory-reset", dependencies=[Depends(require_api_key)])
async def factory_reset(confirm: str = Form("")):
    """Settings → Reset mirror. The helper deletes the owner's things on /storage and restarts."""
    if confirm.strip() != "RESET":
        return notify("Type RESET to reset the mirror.", "error")

    async def work() -> None:
        exit_code, _, error_output = await run_command("sudo", "-n", RESET_HELPER, "--yes", timeout=120)
        if exit_code != 0:  # e.g. a development machine, which has no such helper
            raise HTTPException(status_code=500, detail=f"Reset failed: {error_output.strip()}")

    logger.warning("Factory reset requested from the admin page")
    return job_response(start_job(work), "Resetting the mirror",
                        "Deleting everything and restarting. Then set the mirror up again from its own screen.",
                        "The mirror has started over. Set it up again from its own screen.")
