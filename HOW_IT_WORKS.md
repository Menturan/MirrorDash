# How MirrorDash Works

A map for someone new to the code: the parts, how they talk, and what happens in the three moments that matter most. It says *how* things fit together; [ARCHITECTURE.md](ARCHITECTURE.md) says *why* they were built that way (the numbers in brackets, #41, point there). Start with [CONTRIBUTING.md](CONTRIBUTING.md) to get it running.

## The big picture

```mermaid
flowchart TB
    subgraph pi["Raspberry Pi · the OS image: read-only root, data on /storage, A/B updates"]
        direction TB
        subgraph clients[" "]
            direction LR
            screen["🪞 <b>The screen</b><br/>WPE WebKit, full screen<br/><i>static/index.html</i>"]
            admin["📱 <b>The admin page</b><br/>phone or computer<br/><i>/admin</i>"]
        end
        core["<b>The core</b><br/>mirrordash.service · user pi · FastAPI<br/><i>mirrordash_core/</i>: settings, hardware, screen, admin page"]
        subgraph host["<b>The module host</b> · mirrordash-modules.service · a sandbox"]
            direction LR
            m1["clock<br/><i>user 70100</i>"] ~~~ m2["weather<br/><i>user 70101</i>"] ~~~ m3["calendar<br/><i>user 70102</i>"]
        end
    end
    screen <-- "WebSocket /ws · cards" --> core
    admin <-- "HTTP + HTMX · panels" --> core
    core <-- "unix socket · one JSON message per line" --> host

    classDef side fill:#f6f8fa,stroke:#57606a,color:#1f2328
    classDef core fill:#ddf4ff,stroke:#0969da,color:#1f2328
    classDef mod fill:#fff8c5,stroke:#9a6700,color:#1f2328
    class screen,admin side
    class core core
    class m1,m2,m3 mod
    style clients fill:none,stroke:none
    style pi fill:none,stroke:#8c959f,stroke-dasharray:4 4
    style host fill:none,stroke:#9a6700
```

- **The core** is one Python program (FastAPI). It serves the mirror's screen and the admin page, keeps the settings in `config.json`, runs the hardware (screen power, GPIO, Wi-Fi) and never runs a module's code.
- **The module host** runs the modules: the clock, the weather, a calendar. Each module comes from its own repository (made with the [SDK](https://github.com/Menturan/mirrordash-sdk)) and is installed as a Python package. On a mirror each instance runs sandboxed, as a user of its own, so a broken or hostile module can't reach the core's files, the passwords or the other modules (#41).
- **The screen** is a web page (`static/index.html`, `static/js/kiosk/core.js`, `overflow.js` for a card taller than its place, and `bands.js`, which keeps a wide card from lying over the ones beside it) in WPE WebKit, shown full screen by our own launcher (`mirrordash-screen`, ARCHITECTURE #56; a walk-through in `scripts/screen/README.md`). It draws what the core sends over one WebSocket and does nothing else (#2).
- **The admin page** (`templates/admin.html`, `static/admin/`) is where the owner changes things. Each tab is a panel the server renders as HTML; HTMX swaps it in.
- **The OS image** (`scripts/`) is Raspberry Pi OS with a read-only root (#5), the owner's data on `/storage` (#12), and updates that install to a second copy of the system and switch over only when it boots (#31).

## Words used in the code

| Word | Means |
|---|---|
| **module** | A Python package that shows something on the mirror (`mirrordash-weather`). Found through its entry point in the `mirrordash.modules` group (#3). |
| **instance** | One use of a module, with its own settings: two clocks are two instances of one module. Its id is its key in `config["modules"]`. |
| **card** | The HTML one instance shows on the screen. The core decides where it goes (its *placement*: area, carousel, size; a card never spreads over the screen, #67). |
| **the core** | `mirrordash_core`, the server. "Core's side" means code that runs in that process. |
| **module host** | The service the modules run in (`features/modules/host.py`), apart from the core. |
| **forkserver** | The module host's first process: it makes every other process as the right user (`forkserver.py`). |
| **control process** | The module host's process that answers the core: users, installs, self-checks (`host.py` `Control`). |
| **module site** | Where modules are installed: a folder per module and a folder of links to them, in two copies (site_a, site_b) like the core's venvs (`site_folders.py`). |
| **venv A/B** | The core's own Python environments: an update builds the other one and switches only if it starts (#16). |
| **overlay** | A device-tree overlay: how a button or sensor on the GPIO pins is told to the Linux kernel, in `config.txt` (#19). |
| **slice** | A feature folder under `features/`: its routes, logic and templates together (#27). |
| **rootfs** | `scripts/image/rootfs/`: every file the OS image installs as it is, at its path on the mirror. |

## Flow 1: the mirror starts

```mermaid
flowchart TB
    subgraph server["1 · The core starts"]
        direction LR
        systemd["systemd starts<br/><b>mirrordash.service</b>"] --> launch["<b>scripts/launch.sh</b><br/>picks the active venv<br/><i>broken: Safe Mode</i>"] --> main["<b>main.py</b><br/>logging, then uvicorn"] --> lifespan["<b>app.py</b> lifespan<br/>applies the saved<br/>system settings"]
    end
    subgraph started["2 · app.py starts each part on its own"]
        direction LR
        p1["<b>module_host</b><br/><i>modules/client.py</i>"] ~~~ p2["<b>display_power_manager</b><br/><i>power/</i>"] ~~~ p3["<b>gpio_inputs</b><br/><i>hardware/inputs.py</i>"] ~~~ p4["<b>internet_monitor</b><br/><i>kiosk/</i>"] ~~~ p5["<b>mqtt_bridge</b><br/><i>mqtt/</i>"]
    end
    subgraph modules["3 · The module host"]
        direction LR
        start["each enabled<br/>instance starts"] --> card["and sends<br/>its card"]
    end
    subgraph screen["4 · The screen"]
        direction LR
        cog["mirrordash-screen shows<br/><b>loading.html</b>"] --> page["the mirror's page<br/>connects to <b>/ws</b>"] --> shown["every card<br/>on the screen"]
    end
    server --> started
    started -- "module_host asks for the instances" --> modules
    modules -- "the cards, through the core" --> screen

    classDef side fill:#f6f8fa,stroke:#57606a,color:#1f2328
    classDef core fill:#ddf4ff,stroke:#0969da,color:#1f2328
    classDef mod fill:#fff8c5,stroke:#9a6700,color:#1f2328
    class systemd,launch,main,lifespan,p1,p2,p3,p4,p5 core
    class start,card mod
    class cog,page,shown side
    style server fill:none,stroke:#0969da
    style started fill:none,stroke:#0969da,stroke-dasharray:4 4
    style modules fill:none,stroke:#9a6700
    style screen fill:none,stroke:#57606a
```

1. **systemd** starts `mirrordash.service`, which runs `scripts/launch.sh`. It picks the active venv (the link `/storage/mirrordash/venv`), falls back to the image's own copy if that is broken (safe mode, #16) and starts `python -m mirrordash_core.main`.
2. **`main.py`** sets up logging (`~/.mirrordash/logs/`) and starts uvicorn with the app from **`app.py`**.
3. **`app.py`'s `lifespan`** makes `.local` names resolve (`local_names.py`, #70), applies the saved system settings (`features/settings/system_settings.py`: rotation, brightness, time zone, SSH) and starts the long-running parts, each on its own so one failure doesn't stop the rest:
   - `module_host.start_modules()` (`features/modules/client.py`) connects to the module host and asks it to start every enabled instance,
   - `display_power_manager` (`features/power/`) turns the screen on and off on schedule, and a TV with it over HDMI-CEC (`features/hardware/cec.py`); the cards fade in after the output is on and out before it goes off (`features/power/wake_fade.py`, #61),
   - `gpio_inputs` (`features/hardware/inputs.py`) listens for buttons and motion sensors,
   - `internet_monitor` (`features/kiosk/`) notices when the internet goes away,
   - `address_announcer` (`features/wifi/announce.py`) repeats the mirror's `.local` address on the network (#69),
   - `mqtt_bridge` (`features/mqtt/`) connects to the broker, if set up (#42),
   - `matter_watch` (`features/matter/`) watches the Matter node (#35),
   - `measure_watch` (`features/measure/`) notes memory and temperature over days, when turned on (#71),
   - `notification_watch` (`features/notifications/`) feeds the bell with new versions and saved logs (#57).
4. **mirrordash-screen** (`screen-kiosk.service`) shows `loading.html` until the server answers, then the mirror's page. `core.js` opens the WebSocket `/ws`, and the core sends it every card it already has (`screen.py` keeps the last one of each, #9).

## Flow 2: a module's card reaches the screen

```mermaid
%%{init: {"sequence": {"mirrorActors": false}}}%%
sequenceDiagram
    autonumber
    box rgb(255,248,197) The module host · the instance's own process
        participant M as Module<br/>render()
        participant L as HostLink<br/>instance.py
    end
    box rgb(221,244,255) The core
        participant H as ModuleHost<br/>client.py
        participant W as manager<br/>screen.py
    end
    box rgb(246,248,250) The screen
        participant S as core.js
    end
    M->>L: HTML
    L->>H: {"t": "html", "html": …} over its own connection
    Note over H: checked like input from outside:<br/>only its own card, at most 512 kB,<br/>at most two sends a second
    H->>W: broadcast(placement + HTML)
    Note over W: keeps the last card<br/>for a screen that connects later
    W->>S: WebSocket message
    Note over S: showModuleHtml: the card in its area,<br/>in a shadow root, scripts only if trusted
```

1. **In the module's own process** (`features/modules/instance.py`), the module returns HTML from `render()` (or calls its `broadcast_func`). `loader.py` started it and gave it its helpers: `self.fetch` (`module_fetch.py`), `self.render_template`, `self.translate` and more.
2. **`HostLink.html`** sends `{"t": "html", "html": ...}` over the instance's connection. The protocol is listed at the top of `host.py`.
3. **`client.py` `ModuleHost._handle`** gets it in the core. Everything an instance sends is checked like input from outside (log lines, events and GPIO requests in `from_instances.py`): its connection is who it is, so it can only fill its own card; a card over 512 kB isn't shown; at most two sends a second reach the screen (#41).
4. **`screen.py` `manager.broadcast`** adds the placement and sends it to every open screen, and keeps it for a screen that connects later.
5. **`core.js` `showModuleHtml`** puts the card in its area, inside a shadow root so the module's CSS can't touch the rest of the page, and runs its scripts only if the module is trusted (#21, #41).

A video is the other thing a module can ask for (`async with self.video_window(url=...)`, #34). The module can't open the decoder or the screen's socket, so the core runs the player, as `pi`, checks what it may play (`features/video/command.py`, #34) and tells the module how it goes:

```mermaid
%%{init: {"sequence": {"mirrorActors": false}}}%%
sequenceDiagram
    autonumber
    box rgb(255,248,197) The module host · the instance's own process
        participant M as Module
    end
    box rgb(221,244,255) The core
        participant H as ModuleHost<br/>client.py
        participant P as playback.py<br/>player.py
    end
    box rgb(246,248,250) The screen
        participant S as core.js, labwc
    end
    M->>H: video_window {url, output, volume, fullscreen, hz}
    Note over P: command.py checks every value
    P->>S: where is the card's video element?<br/>window rule into labwc, 50 Hz, the other cards held
    P-->>M: reply (the window is up)
    P->>P: play.py as pi, a status line every 2 s
    P-->>M: video: playing, then ended or failed + why
    Note over P: stopped by: the module leaving its block,<br/>its card hidden, the fade-out starting,<br/>a silent or stalled player, the module dying
```

The other way, the core sends an instance: the screen going on or off (its fetches sleep meanwhile, #29), hardware events (`event_bus.py`), calls to its own routes (`api_proxy.py`, #40) and Home Assistant commands (`on_control`).

## Flow 3: the owner saves a module's settings

```mermaid
%%{init: {"sequence": {"mirrorActors": false}}}%%
sequenceDiagram
    autonumber
    actor O as Owner
    box rgb(246,248,250) The browser
        participant A as Admin page
    end
    box rgb(221,244,255) The core
        participant R as routes.py<br/>save_module_config_route
        participant C as config.py
        participant H as ModuleHost<br/>client.py
    end
    box rgb(255,248,197) The module host
        participant X as the instance
    end
    O->>A: changes a setting, Save
    A->>R: POST the form
    Note over R: read_form · cast_values_by_schema ·<br/>validate_config (the trust boundary)
    R->>C: save_config
    Note over C: written whole,<br/>the last good copy kept
    R->>H: reload_modules()
    H->>X: stop it and start it with the new settings
    X-->>H: its new card, on to the screen (flow 2)
    R-->>A: "Settings saved."
```

1. **The admin page** shows the settings sheet, built from the module's JSON schema (`config_schema.json`) and the core's standard settings (`forms.STANDARD_SCHEMA`: placement, size, opacity, heading, schedule, carousel) by `forms.py`, without running the module. The module's own settings come first; the standard ones are folded rows below, and a module's shared settings are a block at the top (#62, #67).
2. **Save changes** posts the instance and the shared block in one request to `features/modules/routes.py` `save_module_config_route`, which:
   - reads the form (`forms.read_form`) and types each value by the schema (`cast_values_by_schema`),
   - writes the posted shared values to the module's shared values and drops the instance's copy of a shared setting it has no own value for (`features/modules/shared_settings.py`, #62),
   - checks the whole config (`features/modules/schema.py` `validate_config`, the trust boundary) and this instance's
     settings against the rules its schema sets on what is typed (`features/modules/setting_rules.py`: required,
     pattern, minimum/maximum, length; the browser checks the same ones first); every broken rule is answered at once, HTTP 422 with a message per field, which the sheet shows at each field (#67),
   - saves it (`config.py` `save_config`: written whole, the last good copy kept).
3. **`module_host.reload_modules()`** tells the screen to reload and runs `_sync`: an instance whose settings changed is stopped and started again with the new ones; the others keep running and send their cards again.
4. **The answer** is a small event for the page (`notify` in `admin.py`): "Settings saved." The settings sheet stays open.

The system settings (Hardware, Power, Developer) take the same road through `features/settings/system_settings.py`, and are applied straight away instead of restarting modules.

## The module system's files

The biggest part of the core, in `features/modules/`:

| File | Runs in | What it is for |
|---|---|---|
| `client.py` | core | `ModuleHost`: the core's side; starts and stops instances and takes what they send |
| `connection.py` | core | one connection to the module host: an instance's, or the control process's |
| `from_instances.py` | core | the checks on what an instance sends: log lines, public events, GPIO requests |
| `guard.py` | core | the screen's guard against a crash loop: pauses modules in steps (#47) |
| `api_proxy.py` | core | `/api/modules/<instance>/...` forwarded to a module's own routes |
| `defaults.py` | core | an instance's settings with its schema's defaults filled in (#52) |
| `shared_settings.py` | core | settings a module marks `"shared": true`: one value for all its instances, merged in before a module gets its settings (#62) |
| `trial.py` | core | a module update on trial: put back when it fails soon after |
| `lan.py` | core | which home-network addresses each instance may reach (and, for a video, which hosts it may play from) |
| `routes.py`, `service.py` | core | the admin page's Modules tab; installing, updating and removing modules |
| `schema.py` | core | a module's settings schema, read as a file, and `validate_config`, the check of every saved config |
| `setting_rules.py` | core | the rules a schema sets on what the owner types (#49) |
| `instances.py` | core | changes to the instances in `config.json` that more than the admin page makes |
| `screen_map.py` | core | what the admin page's screen map draws: marks, carousel stacks, wide cards |
| `releases.py` | core | which GitHub release of a module an update check offers |
| `module_requirements.py` | core | the oldest MirrorDash a module release needs (#65) |
| `discover.py` | core | the modules there are to install: the scan of PyPI and GitHub |
| `installed.py` | core | the modules that are installed, and where each one reinstalls from |
| `choice_field.py` | core | which list, search or fields setting the settings drawer asks the module about (#48, #63) |
| `settings_process.py` | core | a short-lived process of a module none of whose instances runs, for the settings drawer (#48) |
| `files.py` | core | files the owner uploads for a module (photos) |
| `module_files.py` | both | finding installed modules and reading their files without running them |
| `forkserver.py` | host | makes every process in the module host, as the right user |
| `host.py` | host | the control process: users, installs, the self-check |
| `instance.py` | host | one instance's process: the module itself |
| `loader.py` | host | starts a module and gives it its helpers |
| `module_fetch.py` | host | the module's `self.fetch`, with a saved last good answer |
| `preview.py` | host | the settings drawer's preview from sample answers (#43) |
| `choices.py` | host | a list or search setting's choices, a fields setting's boxes, from the module's `settings_list_<key>` / `settings_search_<key>` / `settings_fields_<key>` (#48, #63) |
| `fields_schema.py` | host | checks the schema properties a fields setting's method returns: which types and formats pass (#63) |
| `throwaway.py` | host | a throwaway instance made from the unsaved form, for the preview and the choices |
| `sandbox_checks.py` | host | what a module could reach that it must not |
| `site_folders.py`, `package_names.py` | host | where and as whom each module is installed |

The video feature, `features/video/`:

| File | What it is for |
|---|---|
| `playback.py` | a module's video block: checks, window, player, events to the module, and the stops (`stop`, `stop_all`) |
| `command.py` | the checks on what the module asked (address, output, volume) and the player's command line |
| `player.py` | runs `play.py`, reads its status lines and kills it when it hangs, stalls or never shows a picture |
| `play.py` | the GStreamer player itself, on the system's Python (`python3-gi`), filtering HLS playlists |
| `window.py` | the labwc window rule at the card's place, the refresh rate and the hold of the other cards |

`features/modules/video_playback.py` is the module's side of the events (`video.playing`, `video.finished`).

## Where to start for common changes

- **A new setting in the admin page (system):** its default and type in `features/settings/system_settings.py` (`SystemSettings`), its check in `_check_system_settings`, the form field in the panel's template (`features/<tab>/templates/`), and where it takes effect.
- **A new admin panel:** a folder `features/<name>/` with `routes.py` (an `APIRouter`, `require_api_key` on every route) and `templates/`, one line in `app.py`'s list, and a tab in `templates/admin.html`.
- **Something on the screen itself:** `static/js/kiosk/core.js` and `static/style.css`; what modules may use is `static/modules.css`, shown at `/design`. Follow [DESIGN.md](DESIGN.md).
- **A new command that needs root:** a script in `scripts/image/rootfs/usr/local/bin/` that checks its own arguments (the app's user calls it), a line in `scripts/image/rootfs/etc/sudoers.d/mirrordash`, and `put 0755 /usr/local/bin/<name>` in `scripts/configure_image.sh` (#36).
- **A new module:** not here; use the SDK, or the `new-module` skill in `.claude/skills/`.
- **Something the owner should hear about** (an event, not a log line): `notifications.add(level, text)` from `mirrordash_core/notifications.py`; an event of a root script is a saved log (`save-log KIND`, with its text and level in `features/logs/saved.py`), which becomes one by itself (ARCHITECTURE #57).
- **Anything that changes how something works:** read its decision in [ARCHITECTURE.md](ARCHITECTURE.md) first, and add one when you make a new choice.

Each file starts with a docstring saying what it is for: read that first, then the functions you need.
