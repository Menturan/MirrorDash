# Coding Rules

## Table of Contents

- [Python](#python)
- [Frontend](#frontend)
- [Git](#git)

## Python

1. **No late-binding closures in loops.** A function defined inside a `for` loop that uses the loop variable sees the last value when it runs later. Capture the value with a factory function (in `features/modules/loader.py`: anything defined inside the `start_modules()` loop).
   ```python
   # WRONG: every callback sees the last `instance`
   for instance in instances:
       def translate(key): return instance.translations.get(key)

   # CORRECT: the factory binds its own instance
   def make_translate(bound):
       def translate(key): return bound.translations.get(key)
       return translate
   ```

2. **Never write files to arbitrary OS paths.** The OS root is read-only in production (overlayroot). Everything that must stay goes under `~/.mirrordash/` (a link to `/storage` on a mirror, see `config.py`). Writing to `/etc`, `/var` or other root paths loses the data at reboot. The folders a module may write to are in the SDK's `MODULE_AGENTS.md`.

3. **Strict sudo allow-list.** Debian Trixie has no passwordless sudo by default. Every `sudo` call the app makes is listed in `scripts/image/rootfs/etc/sudoers.d/` (`/etc/sudoers.d/` on the mirror). Never add a `sudo` command without adding it there.

Rules for module code (`self.fetch_json`, `CancelledError`, config fallback order) are in the SDK's `MODULE_AGENTS.md`, not here.

## Frontend

7. **No framework on the mirror's screen** (React, Vue, Alpine, …) unless vanilla JS can't do it; then record the reason in `ARCHITECTURE.md`. The admin page uses HTMX.

8. **No browser alert popups.** Never use native browser dialogs like `alert()`, `confirm()`, or `prompt()` in the admin dashboard user interface. Use custom, sleek inline styling or custom overlays consistent with DESIGN.md instead. `hx-confirm` is fine: a global `htmx:confirm` handler routes it to `showConfirm()`.

8b. **Loading states come from HTMX, never from `onclick`.** Show spinners with `.htmx-indicator` / `.htmx-normal` spans and `hx-disabled-elt="this"`, so they end when the request ends (and never start if a confirm is cancelled). Anything that takes longer than a few seconds or restarts the app (package installs, updates, restores) must run via `start_job()` and answer with `job_response()`.

8c. **Server feedback via page events, not `<script>` tags.** Admin panel routes report results with `notify()` / `ui_events()` (an `HX-Trigger-After-Swap` header that `admin.html` listens for). Returning `<script>showGlobal(...)</script>` into `#global-status` crashed htmx mid-swap and is also never run with `hx-swap="none"`. Errors raised as `HTTPException` are shown automatically by the global `htmx:responseError` handler.

8d. **Every password field has Show/Hide.** Wrap it as `<div class="pw-field"><input type="password" id="x" …><button type="button" class="pw-reveal" data-reveal="x" aria-controls="x" aria-pressed="false">Show</button></div>`; the handler in `admin.html` is delegated, so fields HTMX loads later work too. Never a bare `type="password"`: `tests/test_admin_passwords.py` fails on one.

9. **All JSON received over WebSocket must be parsed with try/catch.** See the existing `socket.onmessage` handler in `static/js/kiosk/core.js`.

10. **Icons** are in `DESIGN.md` (Lucide on the mirror, Font Awesome in the admin page). After injecting HTML with `data-lucide` icons from JS, call `lucide.createIcons()` so they draw.

11. **Panel routes never block.** A tab's route must return at once: no network or update check inside it. Load slow parts afterwards with `hx-get="…" hx-trigger="load"`.

12. **Browser tests in the right engine.** The `test_visual_*.py` files run on demand, not in `uv run pytest -q` (commands: [CONTRIBUTING.md](../../CONTRIBUTING.md#tests)). Admin pages run in Chromium (the file's default). The mirror's own pages (kiosk, `loading.html`, modules) are marked `@pytest.mark.only_browser("webkit")`: WebKit is the mirror's engine (WPE WebKit). It still isn't the Pi (no GPU compositing), so check animations on the mirror too.

## Git

13. **Conventional commits:** `<type>(<scope>): <what changes for the mirror or the reader>`.
    - **Types:** `feat`, `fix`, `refactor`, `perf`, `style`, `test`, `docs`, `build`, `ci`, `chore`.
    - **Scopes** say where the change is, so `git log` can be read by area:
      - a feature folder: `api`, `auth`, `backup`, `dashboard`, `github`, `hardware`, `homeassistant`, `kiosk`, `logs`, `matter`, `modules`, `mqtt`, `notifications`, `power`, `settings`, `updates`, `video`, `wifi` (e.g., `fix(wifi): …`);
      - the shared core and the pages: `core`, `config`, `admin` (the admin page), `mirror` (the mirror's own page), `design`;
      - the OS image and releasing: `image` (anything that ends up in the OS image), `release`, `ci`;
      - documentation: `docs(<file or area>)`, e.g. `docs(agents)`, `docs(changelog)`.
    - Leave the scope out when a change spans many areas.
