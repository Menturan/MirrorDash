# SPDX-License-Identifier: AGPL-3.0-only
"""Puts the app together: each feature under features/ brings its own routes (a vertical slice)."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from mirrordash_core import admin, local_names
from mirrordash_core.admin import PACKAGE_DIR, write_local_token
from mirrordash_core.event_bus import event_bus
from mirrordash_core.features.api import api as api_v1
from mirrordash_core.features.api import routes as api
from mirrordash_core.features.auth import routes as auth
from mirrordash_core.features.backup import routes as backup
from mirrordash_core.features.backup import setup_restore
from mirrordash_core.features.dashboard import routes as dashboard
from mirrordash_core.features.github import routes as github
from mirrordash_core.features.hardware import routes as hardware
from mirrordash_core.features.hardware.inputs import gpio_inputs
from mirrordash_core.features.kiosk import routes as kiosk
from mirrordash_core.features.kiosk.internet import internet_monitor
from mirrordash_core.features.logs import routes as logs
from mirrordash_core.features.matter import routes as matter
from mirrordash_core.features.matter.watch import matter_watch
from mirrordash_core.features.measure import watch as measure_watch
from mirrordash_core.features.modules import discover as module_discover
from mirrordash_core.features.modules import files as module_files
from mirrordash_core.features.modules import routes as modules
from mirrordash_core.features.modules.api_proxy import module_routes
from mirrordash_core.features.modules.client import module_host
from mirrordash_core.features.mqtt import routes as mqtt
from mirrordash_core.features.mqtt.bridge import mqtt_bridge
from mirrordash_core.features.notifications import routes as notifications
from mirrordash_core.features.notifications import watch as notification_watch
from mirrordash_core.features.power import buttons
from mirrordash_core.features.power import routes as power
from mirrordash_core.features.power.display_power import display_power_manager
from mirrordash_core.features.settings import routes as settings
from mirrordash_core.features.settings import system_settings
from mirrordash_core.features.updates import routes as updates
from mirrordash_core.features.updates import service as updates_service
from mirrordash_core.features.updates.catch_up import catch_up
from mirrordash_core.features.updates.known import forget as known_updates_forget
from mirrordash_core.features.wifi import routes as wifi
from mirrordash_core.features.wifi.announce import address_announcer
from mirrordash_core.host import run_in_background
from mirrordash_core.venv import confirm_venv

logger = logging.getLogger("mirrordash.core.app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    local_names.install(query=True)  # first: everything below that connects by name (#70)
    write_local_token()
    system_settings.apply_saved_system_settings_at_startup()
    updates_service.turn_modules_back_on_after_rollback()
    event_bus.subscribe("hardware.button", buttons.on_button)
    event_bus.subscribe("modules.test_versions", known_updates_forget)
    module_host.on_state = mqtt_bridge.module_state
    # Each on its own: one that fails mustn't leave the others unstarted (or unstopped)
    for step in (module_host.start_modules, display_power_manager.start, gpio_inputs.start, internet_monitor.start,
                 address_announcer.start, mqtt_bridge.start, notification_watch.start, matter_watch.start,
                 measure_watch.start):
        try:
            await step()
        except Exception as e:
            logger.error(f"Error during startup ({step.__qualname__}): {e}", exc_info=True)
    run_in_background(confirm_venv())  # an update is kept once this start has run for a minute
    run_in_background(catch_up())  # the nightly update, for a mirror that was off at night and asked for it
    yield
    for step in (measure_watch.stop, matter_watch.stop, notification_watch.stop, mqtt_bridge.stop, internet_monitor.stop, address_announcer.stop, gpio_inputs.stop, display_power_manager.stop, module_host.stop_modules):
        try:
            await step()
        except Exception as e:
            logger.error(f"Error during shutdown ({step.__qualname__}): {e}", exc_info=True)

# No /docs, /redoc or /openapi.json here: the admin page is the only client, so they'd only be attack surface.
# /api/v1 is its own app with its own description (features/api/api.py).
app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

# No CORS: the admin page and the mirror's screen come from this server, Home Assistant calls from its
# own server, and "any origin, with credentials" would let any web page use a logged-in admin session.
# While the setup hotspot is up, everything but the setup page redirects to it
app.middleware("http")(wifi.captive_portal_redirect)

for feature in (admin, system_settings, auth, backup, setup_restore, dashboard, hardware, api,
                github, kiosk, logs, matter, modules, module_discover, module_files, mqtt, notifications, power, settings, updates, wifi):
    app.include_router(feature.router)
app.mount("/api/v1", api_v1.api)
app.mount("/api/modules", module_routes)

class FontFiles(StaticFiles):
    """The fonts for any page, without credentials: the drawer's preview is a page of no site (ARCHITECTURE
    #43), and a browser fetches a font with CORS. The one exception to "no CORS" above: files anyone may read."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Access-Control-Allow-Origin"] = "*"
        return response


app.mount("/static/fonts", FontFiles(directory=str(PACKAGE_DIR / "static" / "fonts")), name="fonts")
app.mount("/static", StaticFiles(directory=str(PACKAGE_DIR / "static")), name="static")
