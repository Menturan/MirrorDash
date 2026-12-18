---
trigger: always_on
---

# General Rules

## Table of Contents

- [Development Environment](#development-environment)
- [Design & Architecture](#design--architecture)

## Development Environment

0. **Always consider the development environment.** Local dev machines run on amd64 with a regular terminal, not on the Pi. Code must work in both: a subprocess may prompt for a `sudo` password (no TTY in background processes), CDNs may be blocked offline, NetworkManager or systemd may not be running. Don't hardcode production-only paths.

0b. **Build and image scripts are declarative DevOps.** `build_image.sh`, `configure_image.sh` and what they install (`scripts/image/rootfs/`) are written like a production IoT system: no source code, editable installs, debug flags or dev credentials on the device, and every step runs as if a non-expert did it.
- **Never** wait by polling (`sleep` in a loop until something looks ready), scrape HTML for URLs (`grep | cut`), or add terminal autologins or `.bash_profile` injections. A loop over data (`while read`, deleting the oldest until under a cap) is fine; a loop over time is not.
- **Always** wait on events and let systemd do the ordering: `nm-online`, `After=`/`Wants=`, `udevadm wait`, native services and timers (`PAMName=login`, `OnUnitInactiveSec=`), canonical flags (`curl -w '%{url_effective}'`, `--retry`).

Build scripts must give the same result every run, without races and without relying on timing; where the platform forces a timeout (a router that is slow to come back), say why next to it. `tests/test_configure_image.py` checks some of this.

## Design & Architecture

1. **Follow the global configuration** (language, timezone, time format, units, location) in core features, as modules do (`MODULE_AGENTS.md`).

2. **New modules come from the SDK's `create-module`,** never a hand-made folder: the `new-module` skill has the whole flow.

3. **The device runs for years unattended.** No memory leaks, no filesystem corruption, no command line needed: every owner-facing page, the Wi-Fi setup wizard included, must work for a non-technical person.

4. **Disk space on `/storage`.** The venvs (`venv_a`, `venv_b`) and the module sites (`site_a`, `site_b`) live there. An app update goes through `venv.venv_swap()`, which refuses to start with less than `MIN_FREE_BYTES` free, so a full card can't leave a half-built venv; a module change goes through `module_host.packages()` into the site that isn't running. The Dashboard and Modules tabs warn below 500 MB free (`get_disk_usage()` in `host.py`).

5. **Docs and code are one truth.** When you change one, change the other in the same commit: `DESIGN.md` and `style.css`, `USER_GUIDE.md` and the admin page, `ARCHITECTURE.md` and the code, a module's README and its source. Which file owns which topic: `documentation.md`.
