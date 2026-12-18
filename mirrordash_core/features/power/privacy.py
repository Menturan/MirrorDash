# SPDX-License-Identifier: AGPL-3.0-only
"""Privacy mode (ARCHITECTURE #45): only the modules the owner marked "Show in privacy mode" stay on the
screen (the clock, the weather, a guest album); with none marked, the MirrorDash monogram or nothing.
Turned on and off from the Settings tab, the mirror's button and Home Assistant (MQTT). Turning the screen off
was already there and is the most neutral a mirror can be; this keeps what's harmless.

What the screen shows of it comes in one message with the other screen-wide settings, {"type": "screen"}:
when the page connects (kiosk/routes.py), when the settings are saved, when the mode changes and when the
modules' schedules hide others (display_power.py)."""

from mirrordash_core.config import load_config, save_config
from mirrordash_core.features.power.display_power import (
    display_power_manager,
    local_now,
    scheduled_out,
)
from mirrordash_core.features.power.wake_fade import fade_message

# How the anchors' cards look while a module is in the background layer (style.css); the first is the default
CARDS_OVER_PHOTO = ("see_through", "halo", "half", "solid")
SCREEN_SCALES = (50, 75, 100, 125, 150, 175, 200)  # percent; 100 is the default
PRIVACY_SHOWS = ("monogram", "nothing")  # with no module marked; the first is the default


def privacy_on(config: dict | None = None) -> bool:
    """Whether it's on. Kept apart from "globals", which the Settings tab saves whole from its form."""
    privacy = (config if config is not None else load_config()).get("privacy")
    return isinstance(privacy, dict) and privacy.get("on") is True


def screen_message(config: dict | None = None) -> dict:
    """The screen-wide settings js/kiosk/core.js puts on <html>: privacy mode and what it shows, and how
    the modules look over a background photo (an unknown value: the default); the screen scale in percent
    (anything but an exact step: 100); and the module instances
    their schedules hide now, which it marks on their cards; and whether the screen rests, with how the cards
    fade (wake_fade.py): every message says both, so a page that missed one is right with the next."""
    from mirrordash_core.features.modules import guard
    config = config if config is not None else load_config()
    globals_config = config.get("globals") or {}
    shows, cards = globals_config.get("privacy_shows"), globals_config.get("cards_over_photo")
    scale = globals_config.get("screen_scale")
    return {"type": "screen", "privacy": privacy_on(config),
            "privacy_shows": shows if shows in PRIVACY_SHOWS else PRIVACY_SHOWS[0],
            "cards_over_photo": cards if cards in CARDS_OVER_PHOTO else CARDS_OVER_PHOTO[0],
            "screen_scale": scale if type(scale) is int and scale in SCREEN_SCALES else 100,
            "scheduled_out": scheduled_out(config, local_now(config)),
            "resting": display_power_manager.resting,
            "fade": fade_message(config.get("system", {}).get("display_control") or {}),
            **guard.screen_part(config)}  # the crash guard's step, and at the top step its message


def hidden_instances(config: dict) -> set[str]:
    """The module instances whose cards the screen hides now: their schedule, or privacy mode unless marked
    for it. Each is told (`on_shown`), so a radio stops when its card goes."""
    hidden = set(scheduled_out(config, local_now(config)))
    if privacy_on(config):
        hidden |= {name for name, cfg in (config.get("modules") or {}).items()
                   if isinstance(cfg, dict) and cfg.get("show_in_privacy") is not True}
    return hidden


async def broadcast_screen(config: dict) -> None:
    """The screen message to every page, and to the module instances whether their cards are hidden."""
    from mirrordash_core.features.modules.client import module_host
    from mirrordash_core.screen import manager
    await manager.broadcast(screen_message(config))
    await module_host.set_hidden(hidden_instances(config))


async def set_privacy(on: bool) -> None:
    """Privacy mode on or off: saved (it outlasts a restart while the guests are still there), and the
    screen told at once. Home Assistant's switch reads it at the bridge's next pass."""
    config = load_config()
    if privacy_on(config) != on:
        config["privacy"] = {"on": on}
        save_config(config)
    await broadcast_screen(config)


async def toggle_privacy() -> None:
    await set_privacy(not privacy_on())
