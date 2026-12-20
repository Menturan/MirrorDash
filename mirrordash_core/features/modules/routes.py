# SPDX-License-Identifier: AGPL-3.0-only
"""The Modules tab: the installed modules and where they sit, each instance's settings form, installing,
updating and removing (service.py does the work), and the community modules to discover."""

import itertools
import logging
import re
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response

from mirrordash_core.admin import (
    job_response,
    notify,
    require_api_key,
    start_job,
    templates,
)
from mirrordash_core.config import (
    find_module_config,
    load_config,
    save_config,
)
from mirrordash_core.event_bus import event_bus
from mirrordash_core.features.modules import discover, guard
from mirrordash_core.features.modules import service as modules_service
from mirrordash_core.features.modules.changelog import changelog, module_source
from mirrordash_core.features.modules.changelog import html as changelog_html
from mirrordash_core.features.modules.choice_field import choice_request, locate_field
from mirrordash_core.features.modules.client import module_host, placement
from mirrordash_core.features.modules.instances import set_instances_enabled
from mirrordash_core.features.modules.module_files import (
    SAFE_NAME,
    find_entry_point,
    scripts_allowed,
    site_name,
)
from mirrordash_core.features.modules.releases import (
    HEADERS,
    release_notes,
    releases_url,
)
from mirrordash_core.features.modules.schema import get_module_schema
from mirrordash_core.features.modules.screen_map import WIDE, band_rows, step_past
from mirrordash_core.features.modules.service import (
    allow_auto_update,
    allow_scripts,
    allow_test_versions,
    check_module_update,
    github_owner_repo,
    install_module,
    instance_chips,
    list_modules,
    module_title,
    module_updates,
    noted,
    screen_layout,
    uninstall_module,
    update_modules,
)
from mirrordash_core.features.modules.setting_rules import broken_rules
from mirrordash_core.features.modules.shared_settings import (
    FORM_PREFIX,
    apply_posted_shared,
    default_shared_value,
    drop_unowned_shared,
    is_secret,
    missing_required_shared,
    shared_block,
    shared_keys,
    shared_values,
    with_shared,
)
from mirrordash_core.fetch import fetch_json_cached
from mirrordash_core.forms import (
    STANDARD_FIELDS,
    SharedState,
    cast_standard_fields,
    cast_values_by_schema,
    read_form,
    render_fields,
    render_schema_form,
    standard_schema_for,
)
from mirrordash_core.host import get_disk_usage
from mirrordash_core.screen import manager

logger = logging.getLogger("mirrordash.core.modules")
router = APIRouter(prefix="/admin")
MODULES_CSS = Path(__file__).parents[2] / "static" / "modules.css"  # the cards' own styles, in the preview too
templates.env.globals["screen_rows"] = band_rows  # the screen map: carousels as stacks, wide cards across
templates.env.globals["step_past"] = step_past  # its arrows
templates.env.globals["WIDE"] = WIDE  # the width where a card is wide, for its drag


@router.get("/panels/modules", dependencies=[Depends(require_api_key)])
async def get_panel_modules(request: Request):
    modules = (await list_modules()).get("modules", {})
    return templates.TemplateResponse(
        request=request,
        name="admin_modules.html",
        context={
            "installed_modules": dict(sorted(modules.items(), key=lambda name_and_module: (
                name_and_module[1]["schema"].get("title") or name_and_module[0]).lower())),
            "screen_layout": screen_layout(),
            "disk_usage": await get_disk_usage(),
        }
    )


@router.get("/panels/modules/discover", dependencies=[Depends(require_api_key)])
async def get_discover_modules(request: Request):
    # Entry points are named mirrordash_clock, the community list mirrordash-clock: compare package names
    # normalized as pip does (PEP 503)
    def normalized(package_name: str) -> str:
        return re.sub(r"[-_.]+", "-", package_name).lower()
    installed = {normalized(module["package_name"]) for module in (await list_modules()).get("modules", {}).values()}
    return templates.TemplateResponse(
        request=request,
        name="admin_discover_modules.html",
        context={
            "discoverable_modules": [module for module in await discover.list_community_modules()
                                     if normalized(module.get("name", "")) not in installed],
            "last_scan": discover.LAST_SCAN_TIMESTAMP or "Never"
        }
    )


@router.get("/panels/modules/config/{module_name}", dependencies=[Depends(require_api_key)])
async def get_module_config_form(request: Request, module_name: str, instance_id: str | None = None):
    ep = find_entry_point(module_name)
    if not ep:
        raise HTTPException(status_code=404, detail="Module not found")
    if instance_id is not None and not SAFE_NAME.match(instance_id):
        raise HTTPException(status_code=400, detail="Invalid instance name")
    schema = get_module_schema(ep) or {}
    # The core's standard fields are shown separately, even if a module declared them too
    module_own_properties = {key: prop for key, prop in schema.get("properties", {}).items() if key not in STANDARD_FIELDS}
    config = load_config()
    modules_config = config.get("modules", {})
    instance_id = instance_id or _new_instance_id(module_name, modules_config)
    instance_config = modules_config.get(instance_id) or {}
    form_name_prefix = f"modules[{instance_id}]"

    # Shared settings (#62): the hidden box holds the shared value (never a secret) until the instance has an own one
    shared = _shared_states(module_name, schema, instance_config)
    module_values = {**instance_config, **{key: state.shared_value for key, state in shared.items() if not state.own}}
    chips = instance_chips(module_name, instance_id, modules_config, schema)

    return templates.TemplateResponse(request=request, name="admin_module_config.html", context={
        "module_name": module_name, "instance_id": instance_id, "is_new": instance_id not in modules_config,
        "instance_title": modules_service.instance_title(instance_id, instance_config, schema),
        "instance_name": instance_config.get("instance_name") or "",
        "chips": chips,
        "shared_block": shared_block(config, module_name, schema, sum(1 for chip in chips if chip["id"] in modules_config)),
        **_standard_forms(module_name, schema, instance_config, form_name_prefix, modules_config),
        "module_form": render_schema_form({"properties": module_own_properties}, module_values, form_name_prefix,
                                          module_name, shared=shared),
        "package_name": ep.dist.name if ep.dist else module_name,
        "site_name": site_name(ep), "scripts_allowed": scripts_allowed(ep, config),
        "auto_update_allowed": site_name(ep) not in config.get("module_auto_update_off", []),
        "test_versions_on": site_name(ep) in config.get("module_test_versions", []),
    })


def _standard_forms(module_name: str, schema: dict, instance_config: dict, prefix: str,
                    modules_config: dict) -> dict[str, str]:
    """The core's standard settings as the sheet's three sections (placement_form, when_form, heading_form),
    by each setting's "section". One call per section, so a show_if finds its sibling; an object (the
    schedule) is a form of its own, first. The name is the instance chip's, not a section's. The carousel
    group box suggests the group names in use by any instance."""
    groups = sorted({group for cfg in modules_config.values() if isinstance(cfg, dict)
                     and isinstance(group := cfg.get("carousel_group"), str) and group})
    standard = standard_schema_for(schema)["properties"]
    forms = {}
    for section in ("placement", "when", "heading"):
        properties = {key: prop for key, prop in standard.items() if prop.get("section") == section}
        parts = [render_schema_form(prop, instance_config[key] if isinstance(instance_config.get(key), dict) else {},
                                    f"{prefix}[{key}]", module_name)
                 for key, prop in properties.items() if prop.get("type") == "object"]
        flat = {key: prop for key, prop in properties.items() if prop.get("type") != "object"}
        parts.append(render_schema_form({"properties": flat}, instance_config, prefix, module_name,
                                        suggestions={"carousel_group": groups}))
        forms[f"{section}_form"] = "\n".join(parts)
    return forms


def _shared_states(module_name: str, schema: dict, instance_config: dict) -> dict[str, SharedState]:
    """How each shared setting of the module stands in this instance's form (forms.py SharedState)."""
    saved = shared_values(load_config(), module_name)
    states = {}
    for key in shared_keys(schema):
        prop = schema["properties"][key]
        value = "" if is_secret(prop) else saved[key] if key in saved else default_shared_value(prop)
        states[key] = SharedState(own=key in instance_config, shared_value=value)
    return states


@router.post("/panels/modules/scripts/{module_name}", dependencies=[Depends(require_api_key)])
async def set_module_scripts(module_name: str, request: Request):
    """The owner's yes or no to a module's card running its scripts on the screen (scripts_allowed)."""
    ep = find_entry_point(module_name)
    if not (name := site_name(ep) if ep else None):
        raise HTTPException(status_code=404, detail="Module not found")
    allowed = (await read_form(request)).get("on") in (True, "true")
    allow_scripts(name, allowed)
    await module_host.reload_modules()  # the screen reloads: a script that ran keeps its timers until then
    return notify(f"{module_name}'s scripts {'run' if allowed else 'no longer run'} on the mirror.")


@router.post("/panels/modules/auto-update/{module_name}", dependencies=[Depends(require_api_key)])
async def set_module_auto_update(module_name: str, request: Request):
    """The owner's yes or no to the nightly update updating a module (modules_to_auto_update)."""
    ep = find_entry_point(module_name)
    if not (name := site_name(ep) if ep else None):
        raise HTTPException(status_code=404, detail="Module not found")
    allowed = (await read_form(request)).get("on") in (True, "true")
    allow_auto_update(name, allowed)
    return notify(f"{module_name} is updated {'automatically' if allowed else 'only when you press Update'}.")


@router.post("/panels/modules/test-versions/{module_name}", dependencies=[Depends(require_api_key)])
async def set_module_test_versions(module_name: str, request: Request):
    """The owner's yes or no to a module's test versions (pre-releases) being offered as updates (check_module_update)."""
    ep = find_entry_point(module_name)
    if not (name := site_name(ep) if ep else None):
        raise HTTPException(status_code=404, detail="Module not found")
    allowed = (await read_form(request)).get("on") in (True, "true")
    allow_test_versions(name, allowed)
    event_bus.publish("modules.test_versions", module_name)  # the kept update check was made for the other setting (updates/known.py)
    await check_module_update(module_name, max_age=0)  # asked again now, so the row's badge shows the answer
    return notify(f"{module_name}'s test versions are {'offered' if allowed else 'no longer offered'}.")


def _new_instance_id(module_name: str, modules_config: dict) -> str:
    """The module's own name for its first instance, then name-2, name-3, …
    - and _ count as the same: the key mirrordash-clock is an instance of the entry point mirrordash_clock."""
    if find_module_config(modules_config, module_name)[0] is None and module_name not in modules_config:
        return module_name
    taken = {key.replace("-", "_") for key in modules_config}
    return next(f"{module_name}-{number}" for number in itertools.count(2)
                if f"{module_name}_{number}".replace("-", "_") not in taken)


class InvalidFields(Exception):
    """A save breaks the schema's rules: fields maps every form input's name to what is wrong with it."""

    def __init__(self, fields: dict[str, str]):
        super().__init__(next(iter(fields.values())))
        self.fields = fields


async def _config_from_form(module_name: str, request: Request, instance_id: str | None,
                            check_rules: bool = False) -> tuple[dict, str]:
    """One instance's settings form as the whole config would be with it: its values as the module's
    schema types them, the shared values posted with it (shared[...]) in module_settings, then checked whole
    by validate_config (the trust boundary), and with check_rules (a save) against the rules its schema sets
    on what is typed (setting_rules.py, ARCHITECTURE #49): not for the preview or a list's choices, which run
    on a form still being filled in. (config, instance_id); HTTPException 404/400 when the module or the form
    is wrong, InvalidFields with every broken rule for check_rules."""
    ep = find_entry_point(module_name)
    if not ep:
        raise HTTPException(status_code=404, detail="Module not found")
    posted = await read_form(request)
    forms_by_instance = posted.get("modules", {})
    if not forms_by_instance or not isinstance(forms_by_instance, dict):
        raise HTTPException(status_code=400, detail="Invalid form data structure")
    instance_id = instance_id or next(iter(forms_by_instance))
    if not SAFE_NAME.match(str(instance_id)):
        raise HTTPException(status_code=400, detail="Invalid instance name")
    instance_config = forms_by_instance.get(instance_id, {})
    if schema := get_module_schema(ep):
        instance_config = cast_values_by_schema(instance_config, schema)
    instance_config = cast_standard_fields(instance_config)
    instance_config["module"] = module_name

    config = load_config()
    modules_config = config.setdefault("modules", {})
    # "enabled" is no form field (the map's and the instance's switch change it): a save keeps what is saved
    saved = modules_config.get(instance_id)
    instance_config["enabled"] = saved.get("enabled", True) if isinstance(saved, dict) else True
    modules_config[instance_id] = instance_config
    # A shared setting without "Own value" isn't the instance's: the shared fields posted with it are the module's (#62)
    apply_posted_shared(config, module_name, posted.get(FORM_PREFIX), schema)
    own = posted.get("shared_own") if isinstance(posted.get("shared_own"), dict) else {}
    drop_unowned_shared(instance_config, {key for key, on in own.items() if on in ("true", True)}, schema)
    from mirrordash_core.features.modules.schema import validate_config
    try:
        validate_config(config)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if check_rules and schema:
        # The rules check what the module gets: an input is the shared field's unless the instance has an own value
        input_name = lambda key: f"modules[{instance_id}][{key}]" if key in instance_config else f"{FORM_PREFIX}[{key}]"
        settings = with_shared(instance_config, config, schema)
        if fields := {**missing_required_shared(settings, schema), **broken_rules(settings, schema, input_name)}:
            raise InvalidFields(fields)
    return config, instance_id


def _settings_of(config: dict, instance_id: str, module_name: str) -> dict:
    """The form's instance as its module gets it: its shared settings filled in (#62), unsaved edits too."""
    return with_shared(config["modules"][instance_id], config, get_module_schema(find_entry_point(module_name)))


@router.post("/panels/modules/preview/{module_name}", dependencies=[Depends(require_api_key)])
async def preview_module_route(module_name: str, request: Request, instance_id: str | None = None):
    """The drawer's preview of the unsaved form (ARCHITECTURE #43), a page for a sandboxed iframe's srcdoc:
    the card the module renders from its sample answers, else the card the mirror shows now, else a word
    why there is none. X-Preview says which: sample, saved or none."""
    html, source, message = None, "none", "Not on the mirror yet. Save to see it here."
    try:
        config, instance_id = await _config_from_form(module_name, request, instance_id)
    except HTTPException as e:
        if e.status_code == 404:
            raise
        config, message = None, f"The preview waits for valid settings: {e.detail}"
    if config is not None:
        try:
            html, source = await module_host.preview(instance_id, _settings_of(config, instance_id, module_name)), "sample"
        except (ConnectionError, TimeoutError, OSError) as e:
            logger.debug(f"{instance_id}: no preview from the module ({e!r})")
        if html is None and isinstance(saved := manager.latest_messages.get(instance_id, {}).get("html"), str):
            html, source = saved, "saved"
    card = config["modules"][instance_id] if config is not None else {}
    return templates.TemplateResponse(
        request=request, name="module_preview.html", headers={"X-Preview": source if html is not None else "none"},
        context={"html": html, "message": message, "instance_id": instance_id, "nonce": secrets.token_urlsafe(16),
                 "placement": placement(card, instance_id, get_module_schema(find_entry_point(module_name))),
                 "scripts": config is not None and scripts_allowed(find_entry_point(module_name), config),
                 "modules_css": MODULES_CSS.read_text(encoding="utf-8")})


async def _ask_module(module_name: str, request: Request, instance_id: str | None, field: str,
                      query: str = "") -> tuple[dict, dict]:
    """The module's answer about one field of the unsaved form (choices, or a fields setting's boxes; the
    module host's choices.py), and the form's settings as the module got them: ({"choices" | "fields" |
    "error": ...}, settings). HTTPException when the module is unknown or field isn't a setting it may ask about."""
    try:
        config, instance_id = await _config_from_form(module_name, request, instance_id)
    except HTTPException as e:
        if e.status_code == 404:
            raise
        return {"error": f"Fix the settings first: {e.detail}"}, {}
    module_cfg = _settings_of(config, instance_id, module_name)
    try:
        ask = choice_request(field, get_module_schema(find_entry_point(module_name)), module_cfg, query)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    try:
        return await module_host.choices(instance_id, module_cfg, ask), module_cfg
    except TimeoutError:
        return {"error": "The module didn't answer in time."}, module_cfg
    except (ConnectionError, OSError):
        return {"error": "The modules aren't running right now."}, module_cfg


@router.post("/panels/modules/choices/{module_name}", dependencies=[Depends(require_api_key)])
async def module_choices_route(module_name: str, request: Request, instance_id: str | None = None,
                               field: str = "", query: str = "") -> dict:
    """The choices of a list or search setting of the unsaved form (ARCHITECTURE #48), from the module:
    {"choices": [{"id", "name", "detail"}, ...]} or {"error": text shown under the field}."""
    return (await _ask_module(module_name, request, instance_id, field, query))[0]


@router.post("/panels/modules/fields/{module_name}", dependencies=[Depends(require_api_key)])
async def module_fields_route(module_name: str, request: Request, instance_id: str | None = None,
                              field: str = "") -> Response:
    """A fields setting's boxes for the unsaved form (ARCHITECTURE #63): the module says which, the form's own
    macros draw them, holding what the form holds now. HTML, or the error text shown under the field (422)."""
    answer, module_cfg = await _ask_module(module_name, request, instance_id, field)
    if "fields" not in answer:
        return PlainTextResponse(answer.get("error") or "Couldn't load the fields.", status_code=422)
    key, _, row = locate_field(field, get_module_schema(find_entry_point(module_name)), module_cfg)
    return HTMLResponse(render_fields(answer["fields"], row[key] if isinstance(row.get(key), dict) else {}, field))


@router.post("/panels/modules/config/{module_name}/save", dependencies=[Depends(require_api_key)])
async def save_module_config_route(module_name: str, request: Request, instance_id: str | None = None):
    """Save one instance's settings form with the shared settings posted beside it (_config_from_form checks it
    first): 422 {"detail": the first message, "fields": {input name: message}} when it breaks rules."""
    is_new = instance_id not in load_config().get("modules", {})
    try:
        config, instance_id = await _config_from_form(module_name, request, instance_id, check_rules=True)
    except InvalidFields as e:  # the sheet draws each message at its field; htmx swaps nothing
        return JSONResponse({"detail": str(e), "fields": e.fields}, status_code=422)
    save_config(config)
    guard.note("changed", instance_id)  # the crash guard's step 1 pauses the module changed last
    guard.release(instance_id)  # saved again: back on the screen if the guard had paused it
    await module_host.reload_modules()
    # The settings stay open; a new instance's turn into its own, so a second Save doesn't add it again
    return notify("Added to the mirror." if is_new else "Settings saved.", refreshModules=True,
                  configSaved={"module": module_name, "instance": instance_id, "isNew": is_new})


@router.post("/panels/modules/config/{module_name}/remove", dependencies=[Depends(require_api_key)])
async def remove_module_config_route(module_name: str, instance_id: str | None = None):
    config = load_config()
    modules_config = config.get("modules", {})
    instance_id = instance_id or find_module_config(modules_config, module_name)[0]
    if instance_id not in modules_config:
        raise HTTPException(status_code=404, detail="Instance not found")
    del modules_config[instance_id]
    config.get("mqtt", {}).get("modules", {}).pop(instance_id, None)  # a new instance of that name starts unshared
    save_config(config)

    await module_host.reload_modules()

    return notify("Module removed from mirror display.", refreshModules=True, closeConfig=True)


@router.post("/panels/modules/config/{module_name}/toggle", dependencies=[Depends(require_api_key)])
async def toggle_module_instance(module_name: str, instance_id: str | None = None):
    modules_config = load_config().get("modules", {})
    instance_id = instance_id or find_module_config(modules_config, module_name)[0]
    if instance_id not in modules_config:
        raise HTTPException(status_code=404, detail="Instance not found")
    new_state = not modules_config[instance_id].get("enabled", True)
    await set_instances_enabled({instance_id: new_state})
    # No refreshModules here: the toggle's own row is right already
    return notify(f"Module instance {'enabled' if new_state else 'disabled'}.")


@router.post("/panels/modules/move", dependencies=[Depends(require_api_key)])
async def move_module_instance(instance_id: str, direction: str | None = None, position: str | None = Form(None),
                               before: str | None = Form(None), after: str | None = Form(None)):
    """The screen map: one step up or down in the order of its band (its arrows), or to a position, last there
    (its "Move to" menu) or just before or after another instance in the order (a drop)."""
    if position is None and direction not in ("up", "down"):
        raise HTTPException(status_code=422, detail="direction is up or down")
    try:
        if position is not None:
            moved = modules_service.place_instance(instance_id, position, before, after)
        else:
            moved = modules_service.move_instance(instance_id, -1 if direction == "up" else 1)
    except KeyError:
        raise HTTPException(status_code=404, detail="Instance not found") from None
    except ValueError:
        raise HTTPException(status_code=422, detail="No such position") from None
    if not moved:
        return Response(status_code=204)  # already first or last there: nothing to save or redraw
    await module_host.reload_modules()
    return notify("Module moved.", refreshModules=True)


@router.get("/panels/modules/check-update/{module_name}", dependencies=[Depends(require_api_key)])
async def check_module_update_route(module_name: str):
    update = await check_module_update(module_name)
    if not (update and update["latest_version"]):
        return HTMLResponse(content="")
    return HTMLResponse(content=templates.get_template("module_update.html").render(**update, title=module_title(update["package_name"])))


@router.get("/panels/modules/changelog/{module_name}", dependencies=[Depends(require_api_key)])
async def get_module_changelog(module_name: str):
    """The newest releases of a module installed from GitHub, the installed one marked (always there, unlike the update's notes)."""
    return changelog_html(await changelog(module_source(module_name)))


@router.get("/panels/modules/notes/{module_name}", dependencies=[Depends(require_api_key)])
async def get_module_notes(module_name: str):
    """What changed in the update the module is offered: the notes of its GitHub releases since the installed
    one, or for a PyPI module its PyPI description."""
    ep = find_entry_point(module_name)
    if not ep:
        return HTMLResponse(content="Module not found.")

    package_name = ep.dist.name if ep.dist else module_name
    update = await check_module_update(module_name)
    owner_repo = github_owner_repo(update["target"]) if update else None
    if owner_repo:
        if not update["latest_version"]:
            return HTMLResponse(content="No update to show notes for.")
        releases = await fetch_json_cached(releases_url(*owner_repo), headers=HEADERS)
        description = release_notes(releases, update["installed"], update["latest_version"], update["prerelease"])
        if description is None:
            return HTMLResponse(content="Couldn't fetch the release notes from GitHub. Try again later.")
        summary, latest_version, package_name = module_name, update["latest_version"], update["target"]
    else:
        pypi_data = await fetch_json_cached(f"https://pypi.org/pypi/{package_name}/json")
        if not pypi_data:
            return HTMLResponse(content="Failed to fetch release notes from PyPI.")
        info = pypi_data.get("info", {})
        description = info.get("description", "No release notes available.")
        summary, latest_version = info.get("summary") or module_name, info.get("version", "0.0.0")

    return HTMLResponse(content=templates.get_template("module_notes.html").render(
        summary=summary, package_name=package_name, title=module_title(ep.dist.name if ep.dist else module_name), latest_version=latest_version, description=description))


def _shown_name(package_name: str) -> str:
    """A Git URL as people say it: .../mirrordash-weather.git@v1.2.0 -> mirrordash-weather (v1.2.0)."""
    name, _, version = package_name.rstrip("/").rsplit("/", 1)[-1].partition("@")
    name = name.removesuffix(".git")
    return f"{name} ({version})" if version else name


@router.post("/panels/modules/install", dependencies=[Depends(require_api_key)])
async def install_panel_module(package_name: str = Form(...)):
    job_id = start_job(lambda: noted(install_module(package_name=package_name), package_name))
    shown = _shown_name(package_name)
    return job_response(job_id, "Installing module", f"Installing {shown}. This can take a few minutes…",
                        f"Installed {shown}.", "modules")


@router.post("/panels/modules/uninstall", dependencies=[Depends(require_api_key)])
async def uninstall_panel_module(package_name: str = Form(...)):
    job_id = start_job(lambda: uninstall_module(package_name=package_name))
    return job_response(job_id, "Uninstalling module", f"Removing {package_name}…",
                        f"Successfully uninstalled {package_name}!", "modules")


@router.post("/panels/modules/upgrade", dependencies=[Depends(require_api_key)])
async def upgrade_panel_module(package_name: str = Form(...)):
    job_id = start_job(lambda: noted(update_modules(package_name), package_name))
    shown = _shown_name(package_name)
    return job_response(job_id, "Updating module", f"Updating {shown}. This can take a few minutes…",
                        f"Updated {shown}.", "modules")


@router.post("/panels/modules/upgrade-all", dependencies=[Depends(require_api_key)])
async def upgrade_all_modules():
    # Asked again here rather than taken from the page: only what GitHub or PyPI offers right now is installed
    updates = [update for update in (await module_updates())[0] if not update.get("needs")]
    if not updates:
        return notify("Every module is up to date.")
    names = ", ".join(update["package_name"] for update in updates)
    targets = [update["target"] for update in updates]
    job_id = start_job(lambda: noted(update_modules(*targets), *targets))
    return job_response(job_id, "Updating modules", f"Updating {names}. This can take a few minutes…",
                        f"Updated {names}. One that didn't work stays as it was and still shows its update.", "config")
