# SPDX-License-Identifier: AGPL-3.0-only
"""Installing, updating and removing modules (into the module host's site, ARCHITECTURE #41), checking
them for updates, and the list of community modules found on PyPI and GitHub."""

import asyncio
import contextlib
import json
import logging
import re
import urllib.error
import urllib.request
from pathlib import Path

from fastapi import HTTPException

from mirrordash_core import github_token, notifications
from mirrordash_core.config import get_module_dir, load_config, save_config, version_key
from mirrordash_core.features.modules import guard, trial
from mirrordash_core.features.modules.client import module_host
from mirrordash_core.features.modules.module_files import (
    find_entry_point,
    module_entry_points,
    site_name,
)
from mirrordash_core.features.modules.module_requirements import folder_problem
from mirrordash_core.features.modules.package_names import package_key
from mirrordash_core.features.modules.releases import candidate_release
from mirrordash_core.features.modules.schema import get_module_schema
from mirrordash_core.features.modules.screen_map import (
    badges,
    band_of,
    band_rows,
    step_past,
)
from mirrordash_core.features.modules.site_folders import site_links, site_paths
from mirrordash_core.fetch import REMOTE_JSON_TTL, answered_at, fetch_json_cached
from mirrordash_core.forms import POSITIONS
from mirrordash_core.host import run_in_background, run_restart
from mirrordash_core.venv import get_venv_paths, uv_pip, venv_distributions

logger = logging.getLogger("mirrordash.core.modules")

GIT_URL = re.compile(r"^git\+https://github\.com/[a-zA-Z0-9_\-]+/[a-zA-Z0-9_\-]+(?:\.git)?(?:@[a-zA-Z0-9_\-./]+)?$")


SAFE_NAME = re.compile(r"^[a-zA-Z0-9\-_.@/]+$")  # PyPI names and local paths
# Where the OS image keeps modules bundled with it: one of these is installed from its folder
LOCAL_MODULE_DIRS = ("/opt/MirrorDash/modules", "/home/pi/mirrordash/modules")
# Modules from this GitHub account are marked Official. Only GitHub's own owner field counts:
# a PyPI package can name any repository in its metadata.
OFFICIAL_OWNER = "menturan"
GITHUB_REPO = re.compile(r"github\.com[/:]([\w.-]+)/([\w.-]+?)(?:\.git)?/?(?:@.*)?$")


def github_owner_repo(url: str | None) -> tuple[str, str] | None:
    """(owner, repo) of a GitHub repository's URL: git+https://github.com/o/r.git@tag, an html or a
    Project-URL; None for anything else."""
    match = GITHUB_REPO.search(url or "")
    return (match[1], match[2]) if match else None


def github_repo(url: str | None) -> str | None:
    """https://github.com/owner/repo for a git, html or Project-URL pointing at a repository, else None."""
    owner_repo = github_owner_repo(url)
    return f"https://github.com/{owner_repo[0]}/{owner_repo[1]}" if owner_repo else None


def github_screenshot(repo: str | None) -> str | None:
    """The screenshot.png every module keeps at its repository root (the SDK's validator asks for it).
    Built, not fetched: raw.githubusercontent.com isn't the rate-limited API, and the admin's browser loads it."""
    return repo and repo.replace("https://github.com/", "https://raw.githubusercontent.com/", 1) + "/HEAD/screenshot.png"


def _installed_repo(dist) -> str | None:
    """The GitHub repository an installed module came from: its git URL (PEP 610) or a Project-URL."""
    try:
        urls = [json.loads(dist.read_text("direct_url.json") or "{}").get("url", "")]
    except (OSError, ValueError):
        urls = []
    # A Project-URL is "Label, https://...": the address is after the comma
    urls += [project_url.split(",", 1)[-1].strip() for project_url in dist.metadata.get_all("Project-URL") or []]
    return next(filter(None, map(github_repo, urls)), None)


SVG_ICON = re.compile(r"^data:image/svg\+xml;base64,[A-Za-z0-9+/=]+$")
FA_ICON = re.compile(r"^fa-[a-z0-9-]{1,40}$")


def module_icon(name: str, schema: dict | None) -> str:
    """The module's Font Awesome class, or its icon.svg as a data: URL (get_module_schema), from its schema,
    else a guess from its name. Anything else from a schema is ignored: it lands in the admin page."""
    icon = str((schema or {}).get("icon") or "")
    if SVG_ICON.match(icon) or FA_ICON.match(icon):
        return icon
    # ponytail: the bundled modules declare no icon; any other module gets the puzzle piece
    guesses = {"clock": "fa-clock", "calendar": "fa-calendar-days", "weather": "fa-cloud-sun", "news": "fa-newspaper",
               "homeassistant": "fa-house", "namnsdag": "fa-calendar-check", "krisinformation": "fa-triangle-exclamation"}
    return next((icon for key, icon in guesses.items() if key in name), "fa-puzzle-piece")


def instance_title(instance_id: str, instance_config: dict, schema: dict | None = None) -> str:
    """An instance's name in the admin page, its notifications and the crash guard's message: the name the owner
    gave it, else its module's title (the schema's, else the id made readable) and its number: Clock, Clock 2."""
    if name := str(instance_config.get("instance_name") or "").strip():
        return name
    first_instance_id = re.sub(r"-\d+$", "", instance_id)  # "mirrordash-clock-2" -> "mirrordash-clock"
    name = (schema or {}).get("title") or \
        re.sub(r"^mirrordash[-_]", "", first_instance_id).replace("_", " ").replace("-", " ").title()
    return name if first_instance_id == instance_id else f"{name} {instance_id.rsplit('-', 1)[1]}"


def is_instance_of(instance_id: str, instance_config: dict, module_name: str) -> bool:
    """Whether the instance is of the module (- and _ count as the same)."""
    return str(instance_config.get("module", instance_id)).replace("-", "_") == module_name.replace("-", "_")


def instance_chips(module_name: str, selected_id: str, modules_config: dict, schema: dict | None) -> list[dict]:
    """The module's instances as the sheet's chips: id, title, enabled, position_label ("Top left"), selected.
    An instance not saved yet (selected_id) is the last chip."""
    instances = {instance_id: instance_config for instance_id, instance_config in modules_config.items()
                 if isinstance(instance_config, dict) and is_instance_of(instance_id, instance_config, module_name)}
    instances.setdefault(selected_id, {})
    return [{"id": instance_id, "title": instance_title(instance_id, instance_config, schema),
             "enabled": instance_config.get("enabled", True),
             "position_label": instance_config.get("position", "middle_center").replace("_", " ").capitalize(),
             "selected": instance_id == selected_id}
            for instance_id, instance_config in instances.items()]


def _placed(order: int, instance_id: str, instance_config: dict) -> dict:
    """What the screen map's rows (screen_map.py band_rows) need of an instance, from its config alone."""
    width = instance_config.get("width_percent")
    return {"id": instance_id, "order": order, "enabled": instance_config.get("enabled", True),
            "carousel_group": instance_config.get("carousel_group") or "",
            "carousel_interval": instance_config.get("carousel_interval"),
            "width_percent": width if isinstance(width, int) else 0}


def config_layout() -> dict[str, list[dict]]:
    """screen_layout() without the names and icons, which cost a read of every module's schema: enough for the
    arrows, which only need the order."""
    layout = {}
    for order, (instance_id, instance_config) in enumerate(load_config().get("modules", {}).items()):
        if isinstance(instance_config, dict):
            layout.setdefault(instance_config.get("position", "middle_center"), []).append(
                _placed(order, instance_id, instance_config))
    return layout


def screen_layout() -> dict[str, list[dict]]:
    """Which instances sit at each screen position. Read from the config, so turned-off instances show
    too, and so does an instance whose module is no longer installed (module is None)."""
    eps = module_entry_points()
    layout = {}
    for order, (instance_id, instance_config) in enumerate(load_config().get("modules", {}).items()):
        if not isinstance(instance_config, dict):
            continue
        ep = find_entry_point(instance_config.get("module", instance_id), eps)
        schema = get_module_schema(ep) if ep else None
        name = instance_title(instance_id, instance_config, schema)
        layout.setdefault(instance_config.get("position", "middle_center"), []).append({
            **_placed(order, instance_id, instance_config),
            "name": name,
            "icon": module_icon(ep.name if ep else instance_id, schema),
            "module": ep.name if ep else None,
            "package": ep.dist.name if ep and ep.dist else None,
            "disabled_reason": instance_config.get("disabled_reason"),  # e.g. turned off by an update to a newer Python
            "badges": badges(instance_config),
        })
    return layout


def move_instance(instance_id: str, direction: int) -> bool:
    """Move an instance one step up (-1) or down (+1) in the order of its band of the screen: past the next one at its
    position, or past a wide card or a whole row (screen_map.py step_past). False when it is already first or last
    there. KeyError if unknown."""
    instance = load_config().get("modules", {}).get(instance_id)
    if not isinstance(instance, dict):
        raise KeyError(instance_id)
    position = instance.get("position", "middle_center")
    past = step_past(band_rows(config_layout(), band_of(position)), instance_id, direction)
    return past is not None and place_instance(instance_id, position, **{"before" if direction < 0 else "after": past})


def place_instance(instance_id: str, position: str, before: str | None = None, after: str | None = None) -> bool:
    """Move an instance to a screen position: in the order just before or after another instance, wherever that one is,
    else last. False when nothing changes. KeyError if the instance or the one beside it is unknown (removed
    meanwhile), ValueError for a position that does not exist."""
    if position not in POSITIONS:
        raise ValueError(position)
    config = load_config()
    modules = config.get("modules", {})
    if not isinstance(modules.get(instance_id), dict):
        raise KeyError(instance_id)

    def band(of: dict) -> list[tuple]:
        return [(key, at) for key, value in of.items() if isinstance(value, dict)
                and (at := value.get("position", "middle_center")) in band_of(position)]
    beside = before or after
    if beside and beside not in modules:
        raise KeyError(beside)
    order = [key for key in modules if key != instance_id]
    if not beside:
        order.append(instance_id)
    elif beside == instance_id:
        order = list(modules)  # its own place in the order: only the position changes (a drop beside the row's last)
    else:
        at = order.index(beside)
        order.insert(at if before else at + 1, instance_id)
    placed = {key: modules[key] for key in order} | {instance_id: {**modules[instance_id], "position": position}}
    if band(placed) == band(modules):
        return False
    config["modules"] = placed
    save_config(config)
    return True


def check_package_name(package_name: str, allow_git: bool = True) -> None:
    """Trust boundary: a PyPI-safe name, a local path or a GitHub git+https URL, never `..`, and never
    one starting with "-", which uv would read as an option ("-r/some/file" installs what a file lists)."""
    ok = SAFE_NAME.match(package_name) or (allow_git and GIT_URL.match(package_name))
    if not ok or ".." in package_name or package_name.startswith("-"):
        raise HTTPException(status_code=400, detail="Invalid package name or URL" if allow_git else "Invalid package name")


def _local_target(package_name: str) -> str:
    """A module bundled on the device installs from its folder."""
    return next((str(Path(base, package_name)) for base in LOCAL_MODULE_DIRS if Path(base, package_name).is_dir()), package_name)


async def _pinned_to_latest_release(package_name: str) -> str:
    """A GitHub module installs its latest release, pinned (`@tag`): updates compare that tag. A URL that
    already names a tag (a test version: GitHub's latest is never one) installs as it is, without asking."""
    if "@" in package_name or not (owner_repo := github_owner_repo(package_name)):
        return package_name
    owner, repo = owner_repo

    def latest_release_tag():
        request = urllib.request.Request(
            f"https://api.github.com/repos/{owner}/{repo}/releases/latest",
            headers={"User-Agent": "MirrorDash/1.0", "Accept": "application/vnd.github.v3+json"},
        )
        with github_token.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8")).get("tag_name")

    try:
        tag = await asyncio.to_thread(latest_release_tag)
    except urllib.error.HTTPError as e:
        if e.code != 404:  # 403/429: the hourly limit
            raise HTTPException(status_code=503, detail="GitHub isn't answering right now (too many requests). Try again in an hour, or save a GitHub token under Settings → Developer.")
        tag = None
    except OSError:
        raise HTTPException(status_code=503, detail="Cannot reach GitHub. Check the mirror's internet connection.")
    if not tag:
        raise HTTPException(status_code=400, detail="Cannot install module: The GitHub repository does not have any official releases.")
    return f"{package_name}@{tag}"


# Releases an update refused because they need a newer MirrorDash: {target: (version, message)}. Found only
# after the download (requires_mirrordash is a file in the release), so the update list shows "needs MirrorDash
# X" from the first refusal until the next restart. ponytail: in memory, so each start tries once more.
too_new: dict[str, tuple[str, str]] = {}


def release_problem(target: str) -> tuple[str, str] | None:
    """(version, message) when the module just installed from target in the next site needs a newer MirrorDash
    than this one (requires_mirrordash, module_requirements.py), or its field is malformed; else None."""
    folder = site_links(site_paths()[2]).get(package_key(target) or "")
    return folder_problem(get_module_dir() / "pkgs" / folder) if folder else None


async def _change_packages(what: str, *changes: list[str]) -> None:
    """Run uv pip changes, one module each, in the next module site (module_host.packages, ARCHITECTURE
    #41); keep it only if uv succeeds."""
    try:
        async with module_host.packages() as site:
            for uv_arguments in changes:
                code, err = await site.pip(*uv_arguments)
                if code != 0:
                    logger.error(f"{what} failed: {err}")
                    raise HTTPException(status_code=500, detail=f"{what} failed: {err}")
                if uv_arguments[0] == "install" and (problem := release_problem(_local_target(uv_arguments[-1]))):
                    raise HTTPException(status_code=409, detail=problem[1])  # nothing is switched in
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{what} failed: {e}")
    run_in_background(run_restart())


def _set_listed(key: str, name: str | None, listed: bool) -> None:
    """Put the module installed in site/<name> in config's list `key`, or take it out."""
    config = load_config()
    names = set(config.get(key, []))
    if name and (name in names) != listed:
        config[key] = sorted(names | {name} if listed else names - {name})
        save_config(config)


def allow_scripts(name: str | None, allowed: bool) -> None:
    """Whether the module installed in site/<name> runs its card's scripts on the screen (scripts_allowed)."""
    _set_listed("module_scripts", name, allowed)


def allow_auto_update(name: str | None, allowed: bool) -> None:
    """Whether the nightly update may update the module installed in site/<name> (modules_to_auto_update)."""
    _set_listed("module_auto_update_off", name, not allowed)


def allow_test_versions(name: str | None, allowed: bool) -> None:
    """Whether update checks offer the module installed in site/<name> its pre-releases (config's "module_test_versions")."""
    _set_listed("module_test_versions", name, allowed)


async def modules_to_auto_update(config: dict) -> list[dict]:
    """What the nightly update may install (module_updates' dicts): every module with a newer release,
    but not the ones the owner turned off in their settings (config's "module_auto_update_off")."""
    held = set(config.get("module_auto_update_off", []))
    updates, _ = await module_updates()
    return [update for update in updates if not update.get("needs")
            and ((ep := find_entry_point(update["module_name"])) is None or site_name(ep) not in held)]


async def noted(work, *packages: str):
    """An install or update, then each package noted for the crash guard (its step 1: the module changed last)."""
    result = await work
    # only what was really upgraded: update_modules puts back one that didn't work
    for package in result.get("updated", packages) if isinstance(result, dict) else packages:
        guard.note("installed", package)
    return result


async def install_module(package_name: str) -> dict:
    """Install a module (a PyPI name, a bundled one's name or a GitHub URL) and restart."""
    check_package_name(package_name)
    if package_name.startswith("git+https://github.com/"):
        package_name = await _pinned_to_latest_release(package_name)
    logger.info(f"Installing package: {package_name}")
    await _change_packages("Installation", ["install", _local_target(package_name)])
    # Its card's scripts run on the screen if it came from MirrorDash's own GitHub; one of that name from
    # anywhere else loses the yes (ARCHITECTURE #41). Saved before the restart _change_packages scheduled.
    owner_repo = github_owner_repo(package_name) if package_name.startswith("git+https://github.com/") else None
    allow_scripts(package_key(_local_target(package_name)), bool(owner_repo) and owner_repo[0].lower() == OFFICIAL_OWNER)
    return {"status": "success", "message": f"Installed {package_name}. Restarting..."}


def _name_spellings(package_name: str) -> list[str]:
    """A module's name as - and as _ (its entry point may use either); a git URL's package is named after
    the repository (mirrordash-calendar)."""
    owner_repo = github_owner_repo(package_name) if package_name.startswith("git+https://github.com/") else None
    name = owner_repo[1] if owner_repo else package_name
    return [name, name.replace("-", "_"), name.replace("_", "-")]


async def _put_back(site, package_names) -> None:
    """Reinstall these modules in the changed site as they are in the running one (where they came from)."""
    from mirrordash_core.features.modules.installed import (
        installed_modules,
        module_target,
    )
    running = {package_key(module["package_name"]): module for module in installed_modules()}
    for package_name in package_names:
        module = running.get(package_key(_local_target(package_name)))
        code, err = await site.pip("install", *module_target(module)) if module else (1, "it isn't installed now")
        if code != 0:
            raise HTTPException(status_code=500, detail=f"Putting {package_name} back failed, nothing was changed: {err}")


async def update_modules(*package_names: str) -> dict:
    """Upgrade one or more modules in one change of the module site, so MirrorDash restarts once (Settings →
    Updates → Update All, and the nightly update). Each must install and load on its own, by the module host
    in its sandbox, never as the core's user: one that doesn't is put back as it was and the others still go.
    When none does, nothing is changed. Returns which were upgraded ("updated")."""
    for package_name in package_names:
        check_package_name(package_name)
    logger.info(f"Upgrading packages: {', '.join(package_names)}")
    # A module in the core's venv (the image's clock) runs its scripts without a yes; its upgrade lands in the
    # module site, so it takes that yes along (scripts_allowed), or the card stops at its placeholder.
    in_venv = {package_name for package_name in package_names
               if any((ep := find_entry_point(name)) and site_name(ep) is None for name in _name_spellings(package_name))}
    updated, failed = [], {}
    try:
        async with module_host.packages() as site:
            for package_name in package_names:
                code, err = await site.pip("install", "--upgrade", _local_target(package_name))
                if code == 0 and (problem := release_problem(_local_target(package_name))):
                    too_new[package_name], code, err = problem, 1, problem[1]
                if code == 0:
                    code, err = await site.check(_name_spellings(package_name))
                if code == 0:
                    updated.append(package_name)
                else:
                    logger.warning(f"Upgrade of {package_name} failed, it stays as it was: {err}")
                    failed[package_name] = err.strip()
            for package_name in failed:
                notifications.add("warning", f"{module_title(_name_spellings(package_name)[0])} couldn't be updated "
                                  f"and stays as it was{': ' + failed[package_name] if package_name in too_new else ''}")
            if not updated:
                raise HTTPException(status_code=500, detail=f"Verification failed. Rolled back successfully. Error: {'; '.join(failed.values())}")
            await _put_back(site, failed)
            if failed or len(updated) > 1:  # a dependency one of them moved can break another
                code, err = await site.check([name for package_name in updated for name in _name_spellings(package_name)])
                if code != 0:
                    raise HTTPException(status_code=500, detail=f"Verification failed. Rolled back successfully. Error: {err}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upgrade failed: {e}")
    for package_name in in_venv.intersection(updated):
        allow_scripts(package_key(_local_target(package_name)), True)
    # On trial from here: one that fails soon after the restart gets its version before back (trial.py)
    trial.start([name for package_name in updated if (name := package_key(_local_target(package_name)))])
    run_in_background(run_restart())
    kept =f" {', '.join(failed)} didn't work and stayed as it was." if failed else ""
    return {"status": "success", "message": f"Upgraded {', '.join(updated)}.{kept} Restarting...", "updated": updated}


async def check_module_update(module_name: str, max_age: float = REMOTE_JSON_TTL) -> dict | None:
    """An installed module (entry point name) against its latest release: GitHub's when it was installed from
    there (PEP 610 direct_url.json), else PyPI's. None when it isn't installed, else {"module_name", "package_name",
    "current_version", "latest_version" (None when up to date or nobody answered), "target" (what update_modules installs),
    "needs" (the message of a release an update refused for needing a newer MirrorDash, else None), "prerelease" (the target is a test version), "notes" (the update has release notes to show), "installed" (GitHub modules: the version the notes start after), "checked_at" (when the answer was fetched, seconds since 1970)}."""
    ep = find_entry_point(module_name)
    if not ep:
        return None
    package_name = ep.dist.name if ep.dist else module_name
    current_version = ep.dist.version if ep.dist else "0.0.0"
    result = {"module_name": module_name, "package_name": package_name, "current_version": current_version,
              "latest_version": None, "target": package_name, "notes": True, "checked_at": None, "needs": None, "prerelease": False}

    # Where pip/uv installed it from (PEP 610): a git URL and commit for a module from GitHub
    direct_url_info = None
    if ep.dist:
        with contextlib.suppress(Exception):
            direct_url_info = json.loads(ep.dist.read_text("direct_url.json") or "null")

    if direct_url_info and "vcs_info" in direct_url_info:
        vcs_info, url = direct_url_info["vcs_info"], direct_url_info.get("url", "")
        owner_repo = github_owner_repo(url) if vcs_info.get("vcs") == "git" else None
        if not owner_repo:
            return result
        test_versions = bool(site_name(ep) in load_config().get("module_test_versions", []))
        release, result["checked_at"] = await candidate_release(owner_repo[0], owner_repo[1], test_versions, max_age)
        if not release:
            return result
        tag_name = release["tag_name"]
        latest_version = tag_name.lstrip("v")
        # Installed from exactly this release (upgrades install git+url@tag): up to date,
        # even when the package's own version doesn't match the tag (v1.0.0 shipped 0.1.0).
        on_latest = vcs_info.get("requested_revision") == tag_name
        # Only ever upwards: on a test version with the switch off, nothing is offered until a newer stable one is out
        installed = max(version_key(current_version), version_key((vcs_info.get("requested_revision") or "").lstrip("v")))
        if not on_latest and version_key(latest_version) > installed:
            result.update(latest_version=latest_version, target=f"git+{url}@{tag_name}", installed=str(installed),
                          prerelease=bool(release.get("prerelease")))
            result["needs"] = too_new.get(result["target"], (None, None))[1]
        return result

    pypi_url = f"https://pypi.org/pypi/{package_name}/json"
    pypi_data = await fetch_json_cached(pypi_url, max_age=max_age)
    result["checked_at"] = answered_at(pypi_url)
    if pypi_data:
        latest_version = pypi_data.get("info", {}).get("version", current_version)
        if version_key(latest_version) > version_key(current_version):
            result["latest_version"] = latest_version
            refused_version, result["needs"] = too_new.get(package_name, (None, None))
            if refused_version != latest_version:
                result["needs"] = None
    return result


async def module_updates(max_age: float = REMOTE_JSON_TTL) -> tuple[list[dict], float | None]:
    """Every installed module with a newer release (check_module_update's dicts), and when the oldest
    answer was fetched: the honest "checked at" for all of them."""
    names = sorted({ep.name for ep in module_entry_points()})
    checked = [update for update in await asyncio.gather(*(check_module_update(name, max_age) for name in names)) if update]
    answer_times = [update["checked_at"] for update in checked if update["checked_at"]]
    return [update for update in checked if update["latest_version"]], min(answer_times, default=None)


async def _uninstall_from_venv(package_name: str) -> None:
    """The image's clock lives in the core's venv, not the module site: uninstalling it removes it there too,
    so it stays gone (updates/clock.py only carries a clock over that the old venv had)."""
    if package_name not in guard.CLOCK_MODULES or not (paths := get_venv_paths()):
        return
    venv = paths[0]
    if not next(iter(venv_distributions(venv, name=package_name)), None):
        return
    code, _, err = await uv_pip(str(venv / "bin" / "python"), "uninstall", package_name)
    if code != 0:
        logger.error(f"Uninstall from the core's environment failed: {err}")
        raise HTTPException(status_code=500, detail=f"Uninstall failed: {err.strip()}")


async def uninstall_module(package_name: str) -> dict:
    """Uninstall a module, delete its instances' settings, and restart."""
    check_package_name(package_name, allow_git=False)
    logger.info(f"Uninstalling package: {package_name}")
    await _uninstall_from_venv(package_name)
    # (uv succeeds for a package the site doesn't have, so a clock that was only in the venv goes through)
    await _change_packages("Uninstall", ["uninstall", "-y", package_name])
    # Its instances go too, once it is gone (a failed uninstall keeps them); a reinstall starts from defaults.
    # _change_packages only schedules the restart, so this is saved before it.
    config = load_config()
    modules_config = config.get("modules", {})
    instances = [instance_id for instance_id, instance_config in modules_config.items()
                 if isinstance(instance_config, dict)
                 and instance_config.get("module", instance_id).replace("-", "_") == package_name.replace("-", "_")]
    for instance_id in instances:
        logger.info(f"Removing configuration for module instance '{instance_id}' on uninstall")
        del modules_config[instance_id]
    shared = config.get("module_settings")  # the shared settings (#62) go with the module
    shared = shared if isinstance(shared, dict) else {}
    gone = [module for module in shared if module.replace("-", "_") == package_name.replace("-", "_")]
    for module in gone:
        del shared[module]
    if instances or gone:
        save_config(config)
    allow_scripts(package_key(package_name), False)
    allow_test_versions(package_key(package_name), False)
    return {"status": "success", "message": f"Uninstalled {package_name}. Restarting..."}


async def list_modules() -> dict:
    """List all discovered entry-point modules and their config status (for the Modules panels)."""
    eps = module_entry_points()
    config = load_config()
    modules_config = config.get("modules", {})
    result = {}
    for ep in eps:
        name = ep.name

        schema = get_module_schema(ep)

        # The panels only read title, icon and description; with no description they fall back to the package summary
        if not schema:
            schema = {"title": name.replace("mirrordash-", "").replace("mirrordash_", "").title()}

        instances = []
        for instance_id, instance_config in modules_config.items():
            if not isinstance(instance_config, dict):
                continue
            instance_module = instance_config.get("module", instance_id)
            if instance_module.replace("-", "_") == name.replace("-", "_"):
                instances.append({
                    "id": instance_id,
                    "enabled": instance_config.get("enabled", True),
                    "position": instance_config.get("position", "middle_center"),
                    "title": instance_title(instance_id, instance_config)
                })

        result[name] = {
            "installed": True,
            "configured": len(instances) > 0,
            "enabled": instances[0]["enabled"] if instances else False,
            "position": instances[0]["position"] if instances else None,
            "package_name": ep.dist.name if ep.dist else name,
            "version": ep.dist.version if ep.dist else "0.0.0",
            "summary": ep.dist.metadata["Summary"] if ep.dist else None,  # fallback when the schema has no description
            "repo": (repo := _installed_repo(ep.dist) if ep.dist else None),
            "screenshot": github_screenshot(repo),
            "schema": schema,
            "icon": module_icon(name, schema),
            "instances": instances
        }
    return {"modules": result}


def module_title(package_name: str) -> str:
    """"mirrordash-weather-radar" -> "Weather Radar"."""
    return package_name.replace("mirrordash-", "").replace("mirrordash_", "").replace("-", " ").title()
