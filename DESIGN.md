# MirrorDash Design System

The rules behind how the mirror looks, and why. The components themselves, with markup to copy, are in the library at `/design` on any mirror (source: `mirrordash_core/static/modules.css`); the mirror's own UI is in `style.css`, the admin page in `static/admin/admin.css`.

## Principles

- **Black is the glass.** A black pixel is an unlit pixel, invisible behind a two-way mirror. The background is pure black, and only what should be seen gives off light. The one exception is the owner's: a module they put in the background layer (a photo) may light the screen, dimmed (see Layout).
- **The centre stays empty.** Information sits at the edges so the mirror is still a mirror. Only a temporary alert may use the centre, and privacy mode's monogram when nothing else is shown (the boot screen's, still and at half brightness).
- **Passive, not interactive.** Nobody touches the mirror: no cursor (`cursor: none`), no buttons, no hover states. Everything is changed from the admin page on a phone.
- **Calm.** Glanceable from across the room, nothing that blinks or competes for attention.

## Colours

| Token | Value | Use |
|---|---|---|
| `--color-void` | `#000000` | The background, always |
| `--color-high-contrast` | `#ffffff` | Primary values: the time, temperatures, headings. The only colour that cuts through room light |
| `--color-standard-gray` | `#999999` | Body text and secondary information |
| `--color-dimmed-charcoal` | `#666666` | Non-critical information, dividers, borders |
| `--color-ice-blue` | `#cceeff` | Cold or inactive, sparingly |
| `--color-rose-pink` | `#ffccd5` | Warm or urgent, sparingly |
| `--color-status-online` | `#a0ffba` | Online, active |
| `--color-status-warning` | `#f87171` | Warnings, a lost connection |
| `--color-error` | `#ffb4ab` | Error text |

Accents are low-saturation and rare: through glass, colour reads as noise long before white does.

## Typography

**Inter**, bundled with the mirror (`static/fonts/`), so no network is needed. One file per weight, 100 to 700, never the variable font: WebKit piles up copies of it ([MEASUREMENTS.md](MEASUREMENTS.md#the-screens-engine)). Large text is thin so it doesn't glare; small text is heavier so the glass doesn't wash its strokes out.

| Class | Size / weight |
|---|---|
| `.display-xl` | 75px / 100 |
| `.display-lg` | 64px / 300 |
| `.headline-md` | 32px / 500 |
| `.body-base` | 20px / 400 |
| `.body-sm` | 16px / 400 |
| `.label-caps` | 14px / 600, uppercase, tracked, with a 1px `#666666` line below |

A module starts with a `label-caps` heading; separators are horizontal 1px lines, never vertical (use space instead).

## Layout

- **Safe margin:** 60px from every edge (`--safe-margin-*`, adjustable per mirror in the admin page), for the bezel and the frame.
- **Nine anchors:** `top_left` … `bottom_right`, each pinned to its corner, edge or centre. Modules grow away from their edge: top and middle regions downward, bottom regions upward (the first module hugs the edge). Regions are independent; nothing clips or pushes.
- **Two full-screen layers:** `background`, behind the nine anchors, and `foreground`, in front of them. A module there fills the screen edge to edge (no safe margin) and its card is see-through, with no card background or padding. Only the owner puts a module there, and the module gives the owner the choices: how bright, a dark vignette towards the edges so the anchors' text stays readable, how much and how often something moves. Defaults are calm: a background photo at about half brightness, a sparse and dim foreground. The foreground never takes input (`pointer-events: none`) and stays under the connection and offline indicators. While a module is in the background, the anchors' near-black cards would be dark rectangles in the photo (holes of glass on the mirror), so they follow the owner's *Modules over a background photo* setting: see-through with a dark shadow under the text (the default), a soft dark glow, half dark, or dark as always. A card there carries `--md-layer-size: 100%`, which the module's own CSS reads to fill the screen there and keep its box size elsewhere (`width: var(--md-layer-size, 40vw)`).
- **Rhythm:** 30px between stacked modules (`--widget-gap`), 16px inside (`--internal-padding`), 8px between a label and its value (`--label-gap`).
- **Flexible widths:** no fixed-width columns. Swedish or German strings are much longer than English, so use flex or grid with `min-width`/`flex: 1` and ellipsis.

## Depth and shape

Shadows are invisible in a mirror; depth comes from opacity and light.

- **Cards and alerts:** 93% black (`rgba(0, 0, 0, 0.93)`), hiding just enough of the reflection to make the text readable.
- **Glow** (`.glow`, a faint 4px white drop shadow) only for critical alerts; ambient data stays flat.
- **Behind a modal,** the modules are blurred 2px and dimmed to half brightness.
- **Corners:** 4px for ambient containers (`--radius-default`), 16px for alerts and system messages (`--radius-alert`), full for dots and dials.

## Motion, loading and errors

Loading is always visible: anything that waits shows calm motion (the breathing monogram during boot, the gliding line in `loading.html`, the pulsing connection dot, the admin's loading line, the Wi-Fi page's three dots). Anything that fails stops moving and says what happened and what to do; a wait that never ends turns into an error (`loading.html` after 4 minutes, the mirror's connection status after 2). Motion respects `prefers-reduced-motion` by slowing down, never by disappearing.

## Monogram and boot screens

- **Monogram:** the line monogram "MD" (`static/favicon.svg`; path in `scripts/render_boot_images.py`), white on pure black. Small sizes (favicon) use a heavier stroke so it stays legible.
- **The monogram says "you are in MirrorDash"** and is always on our own surfaces: the favicon and app icon, the admin page (sidebar, and the top of the page on a phone), its login, the Wi-Fi setup, the boot, restart and shutdown screens, `loading.html`, the README and the website (`docs/`, in the mirror's palette and type). It is never on the mirror's screen next to the modules: there the mirror should look like a mirror.
- **Boot, restart and shutdown:** Plymouth shows `splash.png` (the monogram alone), `restart.png` and `shutdown.png` (monogram plus one quiet word), all rendered by `scripts/render_boot_images.py`. They are small and pure black, so Plymouth shows them at their own size on any screen (never scaled, never a visible box). The kiosk's first page, `static/loading.html`, draws the monogram at exactly the same size and place, so the handover from Plymouth to the mirror is seamless; its only motion is a slow breathing pulse.

## Icons

- **The mirror and modules:** [Lucide](https://lucide.dev/icons) outlines (`<i data-lucide="cloud-rain"></i>`), 1.5px stroke, no fill, in the text colour. No emoji and no coloured icons.
- **The admin page:** the bundled Font Awesome (`static/fontawesome/`).
- **Choosing one** (a module's icon setting): one box with the icon, its name and a chevron, never typed in. It opens *Choose an icon*, the whole screen on a phone and a dialog on a computer: a search on top, then groups of eight, then all icons, each at least 80 px wide with its name in muted type under it and a white outline on the chosen one. A tap chooses and closes; *Remove icon* empties a setting that isn't required.
- **A day of the year** (a setting without a year, such as a birthday): two drop-downs in one row, the day narrow and the month's name taking the rest, in the order of the mirror's Date format.

## The admin page

The admin page is designed mobile first: the base rules are for a phone and wider layouts come in media queries. Every control is at least about 44 px to tap (a switch, checkbox or small icon button gets the size from a transparent hit area, the look stays), form text is 16 px so iOS Safari does not zoom in, and the fields of a list item sit in one column on a phone, two from 601 px up.

A phone page, not the mirror, but the same family: near-black, white type, **white as the only accent** (the active tab, a primary button, focus rings). Colour means status only: `#a0ffba` fine, `#f59e0b` needs a look, `#f87171` wrong or destructive. One filled white button per card is its main action; everything else is outlined. A card's title names what's in it, never the page it's on.

What is on the mirror is always drawn the same way, as `screen_map.html`: three bands (top, middle, bottom), each with left, center and right, whose height follows what is in them. Each module is a tile with its icon and name, and small muted marks (icon and text, no colour) for a schedule, privacy mode and a size of its own; on the Modules tab it also has its on/off switch. Modules that take turns in one place are one stack with a *layer-group* header (the group's name and how often they switch), and a card wider than its column lies across the band at its place in the order, as wide as on the mirror (the bottom band's rows go upward, as there). A turned-off tile is outlined only; a dashed tile saying *Not installed* in the warning colour is set up but missing. On the Modules tab a tile moves by drag and drop (the whole tile with a mouse, the grip dots at its left with a finger), and a line above or below a tile, or a dashed outline in an empty place, shows where it lands; the keyboard uses the *Move to* menu with its check button, and two chevrons move it one step.

The bell at the right of the page's heading counts the unread notifications in a red badge; its list opens under it (across the screen on a phone). Each row has its level's icon in its status colour (info grey, warning `#f59e0b`, error `#f87171`), the text white while unread and dimmed once read, the time under it, and a round outlined check to mark it read. On the mirror, an unread error shows as a pill under Offline at the top edge, in the error colour with a circle-alert icon and *Error: see the admin page*: still, as calm as Offline. The row of an update has a *What's new* link (muted, underlined) that opens the release notes between the old and the new version in the notes modal.

A module's row in Installed (when it came from GitHub) and the Updates card's MirrorDash and System lines have a muted, underlined *Changelog* link (a finger's size through a transparent hit area) that opens the notes modal with the 5 newest releases, the installed one marked with a small outlined *Installed* pill beside its heading, and *All releases on GitHub* in the footer. An update waiting for a module shows in its row as one outlined *Update to vX* button, on a line of its own under the whole row, lined up with the name, that opens what's new with *Update* in its footer.

A module's settings open in a modal over nearly the whole screen (the whole screen on a phone), with the module's icon, name, its position in muted type and a close button in its header and no screenshot (the preview shows the module itself): the settings on the left, the card on the right on black, as on the mirror, with one plain line saying what it shows (*Preview, with sample data* or *On the mirror now*). On a phone the preview sits below the settings. From the top: the *Shared settings* block when the module has any, folded to one row with a summary (open while a required one is empty); the instances as a strip of tabs, the last one *+ Another*, with the selected tab underlined, then a *Name of this one* field and the *On the mirror* switch on one row; the module's own settings in one column, switches right-aligned; then three folded rows, *Placement*, *When it shows* and *Heading*, each with a one-line summary of its current value on the closed row. All folded rows, shared block and list sections included, share one accordion style: a sentence-case title, its summary dimmed, a chevron; no all-caps labels. *Save changes* (the one filled button) saves everything at once and keeps the modal open. Under a divider, a quiet footer holds the destructive and module-wide actions apart from Save and from close: *Remove <instance> from mirror* and *Uninstall <module>* as danger-coloured text buttons, and the module-wide switches (*Run its scripts on the mirror*, *Update automatically*) under a line saying they apply to every instance. A broken setting is marked at its field, in the error colour, with its message under it; the first is scrolled into view and a count ("2 fields need fixing") sits next to Save. A changed setting offers a small *Reset to <default>* link on its label row. Closing with unsaved changes asks inline, *Keep editing* or *Discard changes*. A slider has a small number box beside it for the exact value (typing moves the slider, moving it fills the box), and at its minimum the box can show a word instead of a number (*Auto*, greyed, as its placeholder), and a number can end in its unit (*seconds*, *%*). A list shows one line per item (its name, and the next filled field dimmed under it) that opens to its fields; a new item opens by itself, and the list's add button names the item (*Add entity*); on a phone an open item is its own page, with a back row named after the list above it.

Titles, labels and buttons on the admin page are in sentence case (*Admin password*, *Check for updates*); only proper nouns (MirrorDash, Home Assistant, Wi-Fi, MQTT) keep capitals, and the tab names stay single words.

The admin page is in English only, also what modules write there; a module's translations are for the mirror (ARCHITECTURE #48). A list or search setting whose choices come from the module goes across, its status in plain text under it (an error in red); a search's suggestions open under its box, the name white and its detail dimmed.
