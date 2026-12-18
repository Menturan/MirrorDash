# Architecture Patterns

## Design System

The rules and tokens are in `DESIGN.md`; the components are in the `/design` library (`static/design.html`). The mirror's own UI is `mirrordash_core/static/style.css`, what modules may use is `modules.css`.

- **Never put module-specific CSS in `style.css`.** It goes in a `<style>` block in the module's own template.
- **Keep `DESIGN.md` design-system-only:** principles, colours, type, layout, shapes. A module's own settings and options belong in its README or the SDK's `MODULE_GUIDE.md`.
- **No outer borders on modules** (the grid-less "floating light" look).
- The custom properties in `:root` in `style.css` are available in module templates.

## Core Modifications

The core is split by feature (vertical slices, ARCHITECTURE #27):

- **A feature is a folder:** `mirrordash_core/features/<feature>/` holds its routes (`routes.py`), its logic and its `templates/`. A new feature is a new folder plus one line in `app.py`; changing a feature should touch one folder.
- **Shared code sits at the package root** (`admin.py`, `config.py`, `forms.py`, `venv.py`, `host.py`, `fetch.py`, `screen.py`, `notifications.py`, `event_bus.py`, …). Only what two or more features use goes there, and it imports no feature (see Layers).
- **No route without a caller.** The admin panels call feature functions directly; add an HTTP route only for something that requests it (a template, the kiosk, Home Assistant). Every admin route has the `require_api_key` dependency, except the ones that must work before or without a login: the page shell (`GET /admin`), `/admin/auth/status|setup|login|logout|recover`, `POST /admin/auto-update` (loopback only: the nightly timer), and the old open `POST /admin/screen` (kept for existing Home Assistant automations; new ones use the token-protected `/api/v1/screen`, ARCHITECTURE #24).
- **`screen.py`:** Frame cache (`latest_messages`) only stores messages with both `"module"` and `"html"` keys. `clear_cache()` is called by `reload_modules()` (`features/modules/client.py`), before the screen reloads.
- **Package changes** go into a copy that is switched in only when it works: the app's own through `venv.venv_swap()`, modules (install, update, uninstall) through `module_host.packages()` (the next module site, `features/modules/client.py`). Never straight into the active venv or site.

## Layers

Which part of the core may import which (ARCHITECTURE #59); `tests/test_import_layers.py` checks it over every import, also the ones inside a function.

- **The package root imports no feature.** Only `app.py` (puts the app together) and `main.py` (starts it) do.
- **No two features import each other.** A feature imports the root, and another feature only if that one doesn't import it back. The one exception is `modules` and `power`: one topic in two folders, imports inside functions only.
- **When the test fails**, don't add to its lists (they only shrink). Instead:
  - both features need the same thing: move it down to the root (`host.py`, `screen.py`) or to the feature that owns it (as `features/modules/installed.py`);
  - a lower part has to tell a higher one something: send an event (`event_bus.publish`) or add a hook, and connect it in `app.py` (`event_bus.subscribe("hardware.button", buttons.on_button)`, `module_host.on_state = mqtt_bridge.module_state`);
  - a route sits in the wrong feature: move it to the one whose logic it runs (as `features/backup/setup_restore.py`).
- **An import inside a function** is for a slow or optional library, not for hiding a circle.
