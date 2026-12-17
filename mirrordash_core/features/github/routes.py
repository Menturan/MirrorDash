# SPDX-License-Identifier: AGPL-3.0-only
"""The GitHub token in the Developer card (Settings): save or remove the owner's GitHub token (github_token.py), and what is left of the limit."""

import asyncio
import datetime
import json
import urllib.error
import urllib.request

from fastapi import APIRouter, Depends, Form, Request

from mirrordash_core.admin import events_header, require_api_key, templates
from mirrordash_core.config import load_config, save_config
from mirrordash_core.github_token import API_HOST, github_token

router = APIRouter(prefix="/admin")


def _rate_limit(token: str) -> dict:
    """GitHub's limit for the token, or for the network without one: {"limit", "remaining", "reset"}. Asking costs nothing."""
    headers = {"User-Agent": "MirrorDash/1.0", "Accept": "application/vnd.github+json"}
    request = urllib.request.Request(API_HOST + "rate_limit", headers=headers)
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")  # never follows a redirect elsewhere
    with urllib.request.urlopen(request, timeout=8) as response:
        return json.loads(response.read().decode("utf-8"))["resources"]["core"]


async def check(token: str) -> tuple[dict | None, str]:
    """(GitHub's limit for the token, or None; why there is none, for the owner)."""
    try:
        return await asyncio.to_thread(_rate_limit, token), ""
    except urllib.error.HTTPError as e:
        return None, "GitHub refused the token: it is wrong or has expired." if e.code == 401 else f"GitHub answered {e.code}."
    except (OSError, ValueError, KeyError):
        return None, "GitHub didn't answer. Check the mirror's internet connection."


async def _setting(request: Request, message: str = "", kind: str = "success"):
    limit, problem = await check(github_token())
    return templates.TemplateResponse(
        request=request, name="admin_github_token.html",
        context={"saved": load_config().get("github", {}).get("saved", ""), "has_token": bool(github_token()),
                 "limit": limit, "problem": problem,
                 "reset": datetime.datetime.fromtimestamp(limit["reset"]).strftime("%H:%M") if limit else ""},
        headers=events_header(**{"md-notify": {"message": message, "kind": kind}}) if message else None,
    )


@router.get("/panels/system/github", dependencies=[Depends(require_api_key)])
async def get_github_token(request: Request):
    return await _setting(request)


@router.post("/panels/system/github/save", dependencies=[Depends(require_api_key)])
async def save_github_token(request: Request, token: str = Form(...)):
    """Saved only once GitHub has taken it, so a token typed wrong is told at once."""
    token = token.strip()
    if not token.isascii() or not token.isprintable() or " " in token or not 0 < len(token) <= 255:  # it goes in a header
        return await _setting(request, "That isn't a GitHub token.", "error")
    limit, problem = await check(token)
    if limit is None:
        return await _setting(request, problem, "error")
    config = load_config()
    config["github"] = {"token": token, "saved": datetime.date.today().isoformat()}
    save_config(config)
    return await _setting(request, f"Token saved: {limit['limit']} requests an hour.")


@router.post("/panels/system/github/remove", dependencies=[Depends(require_api_key)])
async def remove_github_token(request: Request):
    config = load_config()
    config.pop("github", None)
    save_config(config)
    return await _setting(request, "Token removed.")
