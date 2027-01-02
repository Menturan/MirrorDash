# Changelog

What's new in MirrorDash, newest first.

There are two kinds of releases:

- **App releases** (`0.4.0`) update the MirrorDash software. Existing mirrors get them through *Updates* in the admin page.
- **OS image releases** (`0.4.0-os1`) are a new system underneath MirrorDash, with the app release of the same number. Mirrors from the A/B image on get them under *Updates* too; a new mirror (or an older one) flashes the image.

## [Unreleased]

### App

- **Choose how dates are written**: the new *Date format* setting, under *Settings*, has 31 December 2026, December 31, 2026 and the number styles. *Automatic*, the default, follows the mirror's language. Modules have to be updated to use it.
- **Choose an icon from a grid**: an icon setting, for example a calendar's or a Home Assistant entity's, now opens all icons to tap on, with the common ones in groups and a search. Icons you have already chosen stay as they are.
- **Dates are chosen, not typed**: a module's setting for a day of the year, such as a birthday, can now be a day and a month to choose, and a full date a date picker. Modules have to be updated to use them.
- **Measuring the mirror no longer uses more memory every day**: with *Measure this mirror* on, MirrorDash itself grew by about 4 MB a day, because it read all saved figures every hour. They are now read in a short process of their own.

## [0.26.0-os1] - 2027-01-02

OS image with MirrorDash 0.26.0.

- **Security updates**: the screen's web engine is WPE WebKit 2.54.6 (was 2.54.5), and the system has Debian's newest security fixes.
- **Pages with several large pictures no longer crash the screen on a Raspberry Pi 3**: the web engine made picture sheets larger than its graphics chip can take.

## [0.26.0] - 2026-12-28

### App

- **Measure this mirror** (off unless you turn it on, under *Settings → Developer*): for trying test versions and finding what gets worse over days. It notes memory, temperature and restarts every 5 minutes, shows them under *Logs → Diagnostics* and in the diagnostics download, and warns in the bell about memory that keeps growing, more memory than the version before and a screen that restarted. It turns itself off after 20 days.
- **A colour picker for every colour setting**: beside the ready-made colours, a colour box opens your phone's or browser's own picker, for example for a calendar's colour. Colours you have already chosen stay as they are.
- **An update tried just after a release says to wait**: a new version can take a few minutes to reach every server it is downloaded from. A test version then showed a long error; now it says to try again in a few minutes.

## [0.25.1] - 2026-12-22

### App

- **The mirror no longer gets slower each time its screen goes off and on**: the browser kept about 60 MB of font copies every time, until a Pi 3 ran out of memory after a few days and the screen came on slowly. The font now comes as one plain file per weight. Some headings and thin texts are a few percent wider or narrower than before.

## [0.25.0] - 2026-12-20

### App

- **Changelog on the admin page**: every module from GitHub, MirrorDash and the system have a *Changelog* link showing the 5 newest releases, the installed one marked. An update in the bell has a *What's new* link with what came in it. Both read one cached list per repository, so they use few of GitHub's 60 requests an hour.
- **One button for a module update**: a module with a newer version shows one *Update to vX* button under its row instead of a badge and two buttons, which ran off the screen on a phone. It opens what's new, with *Update* at the bottom.

## [0.24.0] - 2026-12-19

### App

- **Warnings can take the news' place**: for modules that take turns, *When it has something to show* chooses whether a module shares the place with the others or is the only one shown until it has nothing more to show.
- **Cards load faster on a home network with IPv6**: a module could wait 10 seconds or more for every address it looked up before its card was shown. It now takes the way that works first.
- **An updated clock is really the one that runs**: the clock comes with the OS image, and that version kept running after a newer one was installed, while the settings showed the new one's choices.
- **A turned screen stays turned after a restart at night**: a mirror that restarted while its screen was off by the schedule, as after an automatic system update, came on unturned in the morning. The rotation and resolution are now checked each time the screen comes on, and set again only when they differ.

## [0.23.1-os1] - 2026-12-18

OS image with MirrorDash 0.23.1.

- The screen's start is simpler again: a workaround for a web engine crash with the screen off is gone, now that the engine itself is fixed. Nothing you see changes.

## [0.23.1] - 2026-12-18

### App

- **Notes on a mirror many versions behind** end with a link to all of MirrorDash's releases on GitHub, for the versions the list doesn't reach back to. Links in any update's notes open in a new tab.

## [0.23.0] - 2026-12-18

### App

- **Notes for MirrorDash and system updates**: like a module's update, a MirrorDash update and a system update under *Settings → Updates* have a *Notes* button that shows what changed in every version between yours and the new one.

## [0.22.1] - 2026-12-18

### App

- **Tell the project how MirrorDash runs on your hardware in a few clicks**: *Report your hardware* under *Settings → Updates* opens the hardware report on GitHub with your Pi, its RAM, the screen and the versions filled in, and a list of what the mirror measures (power, temperature, the screen's mode, the network, never its name) to add to. You pick the rest and send it; the mirror sends nothing itself.
- **The clock keeps ticking after *Update All***: updating the clock that came with the image left it at "--:-- Loading...", because its new version lost the right to run its script on the screen. It keeps that right now.

## [0.22.0-os1] - 2026-12-18

OS image with MirrorDash 0.22.0.

- **Security updates**: the screen's web engine is WPE WebKit 2.54.5 (was 2.54.4), and the system has Debian's newest security fixes.

## [0.22.0] - 2026-12-18

### App

- **Long explanations in the settings are short now**: the full text is behind the info button (ⓘ) next to the title, and the switches sit on the right.
- **The admin page's titles and buttons are in sentence case** and several labels read more plainly (for example *Turn on* and *Reload* under Right now, *New backup*, *Restore from a file*).
- **The admin page uses names, not codes**: paused modules, the Logs module list, GPIO use and module updates show a module's name instead of its internal id, the temperature, distance and clock settings read in full ("Celsius (°C)"), and indented groups on the Power and Devices pages show their line again.
- **A module's test version installs from its GitHub address**: an address that ends in a tag, such as `...git@v1.0.0rc1`, installs that version even when the module has no regular release yet.
- **A module's update notes are shown**: *Notes* on an update shows what changed in each new version, from the module's GitHub releases.
- **The settings are easier to use on a phone**: a module's instances are tabs, its name has its own field, and every field, switch, checkbox, slider and button is big enough to tap. An open list item is a page of its own on a phone, with a back row named after the list, and its fields use the full width. A list item is headed by its name, such as an entity's own name, instead of its first choice.
- **Width and height in exact percent**: a module's width and height go in steps of 1 %, and every slider in the settings has a box to type the exact value.
- **Move a module to another place on the mirror right in the map**: drag a module in the map on the Modules page to another place, or above or below another module; a line shows where it lands. On a phone or tablet, drag it by the dots at its left; the page scrolls along at the edges. A module dropped in an empty place in a row stays in that row, so three small ones fit side by side, and a wide one goes above or below the whole row. Each module also has a *Move to* menu, and the arrows move it one step.
- **The map on the Modules page shows what the mirror does with each module**: modules that take turns in one place are one stack, with the group's name and how often they switch, and a module shows small marks for a schedule, for being shown in privacy mode and for a size of its own.
- The map on the Modules page shows the bottom row the way the mirror does: there the first module is the lowest, and the arrows move a module the way they point. A schedule's weekdays read *Mon–Fri*.
- **A wide module no longer lies over the others**: at the top and the bottom of the mirror, a module so wide that it reaches one in another column goes past it, or the other way round. The order decides: first, a full-width news card keeps the bottom edge and the others go above it; moved up one step, it goes above the whole row of small ones. Two wide ones can lie below that row too. The map on the Modules page shows it the same way, as wide as on the mirror.
- Modules that take turns at the bottom or top center stay in the middle when a full-width module is there too; they moved to the left edge.
- **A carousel sits where its first module is**: among the cards of its area, whatever order the modules arrive in. A mirror that had a carousel after the cards that come later in its order may now show it earlier.
- The Dashboard no longer says *Not connected* when the mirror is on Wi-Fi: it asked for a new search for networks first, which often took too long.
- *What modules share* on the MQTT card names each module as the rest of the admin page does, instead of its internal name, and shows its *control* choices only while the module is shared.
- **The MQTT card shows whether the mirror is online, and can test it**: the status updates by itself while the card is open, and *Test Connection* sends a message through the broker and back and says how long it took, or what is wrong.
- **For developers: a GitHub token**, if you install and test modules so often that GitHub stops answering. Installing modules and checking for updates use GitHub's 60 requests an hour, shared by every device on your network. Save a token of your own under *Settings → Developer* and it is 5000. It also shows how many are left. The token needs no permissions, is sent only to GitHub's API, and is left out of a backup without a password. If it expires, the mirror goes on without it.

## [0.21.6] - 2026-12-17

- **Saved module settings show on the mirror in a few seconds**: on a Raspberry Pi 3 the mirror took about 13 seconds after *Save* before its cards came back; now it takes 3 to 5. A home-network address that doesn't answer (such as `homeassistant.local`) no longer holds every save up for 5 seconds.

## [0.21.5-os3] - 2026-12-13

OS image with MirrorDash 0.21.5.

- **A Raspberry Pi 3 Model B gets on Wi-Fi with the new system**: a Raspberry Pi firmware update gave its Wi-Fi chip a version that can't join a home network, so the system update went back to the old system every night. The mirror keeps the Wi-Fi firmware it had (WPA2, not WPA3) until Raspberry Pi fixes it.
- **No going back to an older system**: a system update older than the one the mirror runs is refused, so an update can't take the mirror back to a version with a known security hole. Installing the same version again still works, and the update page says why it was refused.
- **Reset Mirror removes the root key file** from the card too, so a mirror you give away has no way in for you.
- **More TV channels can play**: the system now understands MPEG-TS video, the format most international news channels (DW, tagesschau24, RTVE, Rai News, TRT, Bloomberg, ABC Australia and others) stream in, and radio streams that start with an ID3 tag. Takes effect with the next system update.
- **Root over SSH by a key file, for developers**: if a file `mirrordash-root-key.pub` with a public key is put on the first partition of the card (the one a computer can read), `root` can log in over SSH with that key, for debugging. Nothing changes unless the file is there, and the admin page, a module or the app can't create it. A reset does not remove it: delete it before giving a mirror away. See [RELEASING.md](RELEASING.md#root-on-your-own-mirror).
- **A damaged SD card's backups are really rescued now**: when the storage partition was past repair, the mirror looked for your backups in the wrong folder, found none and started as a new mirror without them. It now finds the newest automatic and hand-made backup and puts them back in the Backup list. A partition that a check repaired is also no longer reported as having lost your settings when it didn't.
- A new MirrorDash version that crashes later than ten seconds into its start (a Raspberry Pi 3 can take that long) is now rolled back too, instead of being started again and again.
- A new system is kept only when the mirror really works with it: the screen must show the mirror's page (unless the screen is off), and MirrorDash must run as itself, not in Safe mode. Before, a system with a black screen was kept.
- Making a new system the one that starts is now a single small write to the card, so a power cut at that moment can't leave a card that doesn't start.

- A damaged storage partition is handled in more cases: a newest backup that can't be read no longer comes back empty (the one before it is rescued instead), a partition that is there but can't be written to is repaired instead of stopping the mirror, and a repair that lost your settings, or errors that can't be repaired, now show on the bell. An old mirror's SD card in a USB reader is never mistaken for this mirror's storage.
- **A damaged storage partition no longer stops the mirror for good**: when it can't be repaired at start, the mirror saves the newest backups from it, makes it anew and starts as a new mirror, and the bell says to restore the backup, which brings everything back.
- A power cut while the Wi-Fi country or the Hardware tab's devices are being saved can no longer leave a mirror that doesn't start; the system's boot partition is also checked and repaired at every start.

- The mirror notices when it went off without shutting down (a power cut, or a freeze you pulled the plug on) and says so on the admin page's bell.
- A system update no longer goes back to the old system when a Raspberry Pi 3's Wi-Fi doesn't start right after the download: the new system waits for the mirror to restart the Wi-Fi first.
- **The screen's browser engine gets security fixes again**: the mirror shows its page with WPE WebKit 2.54, rebuilt each time Debian has a new one, instead of the older version (2.48) Debian no longer fixes. The Raspberry Pi 3 has a little more memory to spare with it.
- A screen turned off by the schedule or *Off until woken* no longer makes the screen's browser crash and restart every second in the background until it is turned on again.
- A module can no longer send the screen to another web page.
- The OS image is about 200 MB smaller: a compiler, a firmware tool for developers and a video editor that came with Raspberry Pi OS are gone.
- When the screen's page crashes (a module that asks for more graphics memory than the Raspberry Pi has), the screen is back by itself within seconds, instead of a white error page that stayed until the mirror was restarted. A page that freezes is restarted after about 3 minutes instead of 6–11.
- Modules can play sound, such as a radio module, through the 3.5 mm jack or a screen's own speakers over HDMI. None of them can listen to a microphone, also one plugged in later.
- The OS image's own scripts, which run with full rights, no longer read or write through a link the MirrorDash app could put in its folder, nor run what such a file holds; the screen-brightness rule lets only a brightness through.
- The script that opens the home network to modules takes only plain addresses: an address with extra text after it can no longer change the mirror's other firewall rules.

## [0.21.5] - 2026-12-04

### App

- **Modules can keep secrets out of their fetch cache**: `fetch_json(..., cache=False)` neither saves the answer nor hands back an old one, for calls such as an OAuth token endpoint whose answer holds a login. Before, every token answer was kept as a plain file in the module's cache folder.

## [0.21.4] - 2026-11-30

### App

- **`.local` devices such as Home Assistant are reached reliably on Wi-Fi** where multicast to the mirror arrives late: the mirror, and the modules for the addresses they have in their settings, now ask for the answer to be sent straight back, and fall back to the system's lookup.

## [0.21.3] - 2026-11-30

### App

- **`<name>.local` keeps working on Wi-Fi routers that delay multicast to the mirror**: the mirror now repeats its address on the home network every 30 seconds, so phones and computers have it at hand instead of waiting for a query that arrives late.

## [0.21.2] - 2026-11-29

### App

- **A module keeps its home-network access when a name lookup fails once**: when the address of a `lan-url` host (such as `homeassistant.local`, found through mDNS) can't be looked up, which happens now and then on a weak Wi-Fi, the mirror keeps the last addresses it found instead of cutting the module off for ten minutes. A lookup that works always replaces them, and a name never found yet (a mirror that starts while the lookup fails) is tried again every 30 seconds instead of every ten minutes.

## [0.21.1] - 2026-11-27

### App

- **Modules can listen to one event from every module**: a module that subscribes to `*.heads_up` gets that event from any module, without knowing their names.
- **Boxes of installed modules in a module's settings**: a setting can list the installed modules (not the module itself) as boxes to tick; a tick for a module that was uninstalled is dropped on save. With no other module installed the form says so.

## [0.21.0] - 2026-11-27

### App

- **Test versions per module**: a module's settings have a new switch, *Test versions*, off for every module. On, the module is offered its pre-releases (for example 1.10.0rc1) as updates, in its row and also at night if it updates automatically, so you can try a new version of one module before it is released for everyone. Off, you stay on a test version until a newer stable one is out; an update never takes a module back to an older version. Installing a module still gives the newest stable release. The *Test versions* setting in Settings is unchanged: it is still only for MirrorDash itself.
- **Module settings are redesigned**: a module's own settings now come first, in one column. Below them, *Placement*, *When it shows* and *Heading* are folded rows that say their current value ("Top right · 30% wide"). The shared settings (Home Assistant's address and access token) sit at the top, folded to one line unless a required one is empty, and are saved by the same **Save changes** as the instance: the separate Save is gone. Instances are chips at the top, renamed in place. *Remove from mirror* and *Uninstall* moved to a footer away from Save and from the close button, with the module-wide switches. A setting that breaks a rule is marked at its field, all at once, with a count by Save; a changed setting offers *Reset to default*; closing with unsaved changes asks first; on a phone the preview is below the settings. The carousel group suggests the names in use, and *Switch every* shows only once a group is set.
- **Cards can no longer fill the screen**: every card in the nine areas is at most half of the screen's height (inside the margins) and, on *Auto*, a width the module chooses or a third of the screen's width. *Width* and *Height* in *Placement* are now *Auto* or a share of the screen up to 100 %. A module's author can set its own default opacity, heading and *When it doesn't fit*.
- **A module can say how wide it likes to be**: on *Auto* width a module that names a preferred width (in `rem`, so it follows the text size and the screen scale) gets that width, or the whole screen's if that is less, instead of the third of the screen. A *Width* you set always wins.
- **What does not fit now scrolls**: a card taller than its place shows its top for a few seconds, scrolls slowly down to the end, waits, fades out and starts again at the top; its heading stays in place. *When it doesn't fit* in *Placement* can be set to *Fade* instead, which fades the bottom out as before; with the system's reduced-motion setting on, a card fades and never scrolls. The preview in the module's settings does the same.
- **The heading is the core's**: *Show heading* and *Heading text* (blank: the module's own title) are in every module's settings under *Heading*. Modules no longer have a setting of their own for it.
- **Renamed and removed settings**: *Max Width* and *Max Height* (`max_width`, `max_height`, CSS lengths) are replaced by *Width* and *Height* in % (`width_percent`, `height_percent`); *Opacity* (`opacity`, 0 to 1) by `opacity_percent` (10 to 100); *Z-Index* (`z_index`) is gone, modules stack in the order shown on the Modules tab's map; *Enabled* is no longer in the form (use the switch on the map or the instance). Values saved under the old names are ignored and fall back to the defaults (Auto size, 100 % opacity, heading shown): set them again once after updating. Modules that use the new heading and size settings need MirrorDash 0.21 and say so, so an older MirrorDash keeps the version you have.
- **A shared Home Assistant entity shows its event name**: with *Share with Other Modules* on, the settings now show the event name to type into another module, with a copy button.
- **Info buttons in module settings**: a setting with a longer explanation now has an *i* button after its title that opens it in a popup. A switch whose description had a long unbroken word, like an entity ID, no longer slides out of its list item.
- **Updates show at once**: Settings → Updates now shows the last check as soon as it opens, and a new system version gets a banner on the dashboard too. *Check for Updates* still checks anew.
- **Diagnostics tells more**: the download now lists the installed modules with their versions, the screen (resolution, rotation, screen scale and what the screen reports), the connection type and signal (not the network's name), and the logs saved when something failed. The long systemd security listing is gone.

## [0.20.0] - 2026-11-24

### App

- **Instances are named in Home Assistant**: a module instance shared over MQTT, and its on/off switch, now carry the name you gave it in its settings (*MirrorDash Kitchen*, *Module Kitchen*), or the admin page's name (*Home Assistant 2*) when it has none. Renaming one keeps its entities, history and automations; the new name shows in Home Assistant within a minute.
- **Shared settings have their own place**: a module's shared settings, like the address and password of a Home Assistant, now have a Shared Settings section with its own Save button, above the instances in the module's settings. In an instance the setting is only a line saying where it is set and an *Own value* switch for giving that instance its own.
- **System update checks say when GitHub's limit is reached**: when GitHub has stopped answering because too many requests came from your network (60 an hour, shared by every device on it), the check now says when to try again instead of blaming your internet connection, and it downloads far less.

## [0.19.0] - 2026-11-24

### App

- **Module order**: on the Modules tab's screen map, each module that shares a screen position with others has up and down arrows, so you can choose which stacks first. The mirror redraws at once.
- **The clock stays as you left it**: after *Rebuild environment* or an update to a newer Python, the clock module is still there (it went missing before), and a clock you uninstalled is really gone and stays gone.
- **Modules can say which MirrorDash they need**: if a module's new version needs a newer MirrorDash than yours, the mirror doesn't install or update it, keeps the version you have, and says *Needs MirrorDash X or newer: update MirrorDash first*. Modules have to name their version for this, so you see it once a module you use does.
- **Backups are checked before they're restored**: a backup with a password that was damaged or changed is refused with a clear message before anything is restored. Backups made by older versions can't be read any more: after updating, make a new backup (an old one says so).
- **The Wi-Fi password no longer shows in the system's process list** while the mirror joins a network.
- **HDMI-CEC is marked experimental**: it hasn't been tried on many TVs yet.
- **Screen Scale**: a new setting makes everything on the mirror larger or smaller, 50 to 200 % in steps of 25, like display scaling on a computer: the modules and the notices at the screen edges grow, the screen padding stays as set.
- **Settings a module builds itself**: a module can now add boxes to its settings that depend on what it finds out (for example the readings a device has, as tick boxes), and they change as you change the fields beside them. Only the boxes shown are saved, and if the module can't be reached a message shows under them and what was saved stays. Modules have to use it, so you see it once a module you use does.
- **Settings shared by all instances of a module**: a module can now mark a setting as shared (an address, an access token), so with three cards of the same module you type it once. In each card's settings it shows a note and an *Own value* switch: off, the card uses the shared value (changing it changes them all); on, it keeps its own. Modules have to mark their settings for this, so you see it once a module you use does. Backups treat a shared password like any other.
- **MQTT no longer breaks on a test version's new dependencies**: with *Test versions* on, an update let every dependency be a pre-release, and MQTT to Home Assistant stopped working when one of them (`aiomqtt` 3.0 alpha) changed. Only MirrorDash itself may be a test version now, and `aiomqtt` and `paho-mqtt` are held to the versions MirrorDash was written for.
- **The bell tells you when MQTT stops**: when its connection ends by an error (before, it stopped silently with the card stuck on *connecting*), and when the mirror hasn't been connected to the broker for 10 minutes.
- **The bell tells you when Matter stays down**: if the Matter node doesn't come back after the system's own restarts, after about three minutes.

## [0.18.0] - 2026-11-15

- The list under the bell in the admin page no longer opens outside the screen on a phone: the bell now sits at the top right there too, beside the headline.
- **A TV or video module can play a source on your home network** (a NAS, a camera): type its address in the module's settings (where a module asks for a home-network address) and it plays; an address you didn't type, this mirror's own address and the like still don't.
- A stream that offers a very small picture (such as 234 lines) as its lowest quality now starts at a sharper one when a 480 to 720 line picture is there, and a stream's server can no longer send the mirror to a home address while it fetches the playlist.
- In the admin page, a list in a module's settings that depends on the rows of another list (a channel list that includes your own sources) now refreshes when you change a row, not only after Save.

## [0.17.0] - 2026-11-13

- A video a module plays (a TV module is coming) is now started and watched by the mirror itself, so it also works with the module sandbox: it stops when the module's schedule ends, in Privacy Mode and when the screen starts to fade out, and a video that hangs is removed instead of staying frozen on the screen.
- Cards (calendar rows, the name-day, the news) could go blank while a module played a video and came back when it stopped; they now show at once and just stand still.
- **A card with nothing to show no longer leaves a gap**: a module that has nothing to show (for example nothing is playing) now takes no room on the screen, instead of leaving a small dark box and a gap between the other cards, also over a background photo. It comes back when the module has something to show.
- **The cards fade in when the mirror wakes and out when it rests**: the clock first, then the others one by one, instead of everything lighting at once; the screen turns off after the fade-out. *Power → Screen Schedule → Waking and resting* sets the style (*At once* is the old behaviour), the time between cards, the fade time, a *Start delay* for monitors that are slow to show a picture after standby, and whether the cards fade out before the screen turns off.
- The crash banner on the Dashboard now shows the date as well as the time of the crashes, so you can tell when it happened when you open the admin page days later.
- **A module on GitHub needs the `mirrordash-module` topic to show up in the Modules tab**, as well as a name starting with `mirrordash-` (`mirrordash-sdk release` adds the topic). This also keeps the WPE WebKit build (`mirrordash-wpe`) out of the list.
- The Updates card no longer says a version that doesn't work "isn't tried again": the automatic update tries it on three nights in all.
- **A module update that doesn't work is undone by itself**: when a module keeps crashing, or the screen crashes, in the first minutes after the module was updated, the mirror puts back the version it had instead of leaving an empty place, and says so on the bell. The other modules are untouched, and the nightly update waits for a newer version.
- **Catch up after a night off** (Settings → Updates, off by default): a mirror that is switched off at night misses the nightly update; with this on, it updates about ten minutes after it starts instead.
- **A MirrorDash update that is interrupted no longer costs you the version you had**: a restart or a power cut while the new version was being installed could send the mirror back to the version before the current one, or into Safe mode. The mirror now switches to the new version only once it is fully installed.
- A system update that fails to download goes on from where it stopped the next time, instead of starting the whole download over, and a download that came out incomplete is no longer handed to the install.
- A system update that can't be installed at night (no room, a download that fails) now says so on the bell, and no longer keeps MirrorDash and the modules from being updated: they go first the night after.
- The Updates card no longer says a system update "didn't start properly" when you look at it in the seconds before the mirror restarts into the new system.
- Modules that *Install Anyway* turned off for a newer Python are turned on again if the mirror goes back to the version before.
- Checking for updates again and again no longer runs into GitHub's hourly limit, and a system update is still found when many app versions came out after it.

## [0.16.0] - 2026-11-11

- A Pi 3 whose Wi-Fi chip hangs (on a long, heavy download or stream) now starts the chip again, and restarts the mirror if that doesn't help, also when the Wi-Fi connection dropped with it. Before, the mirror tried to start its setup hotspot instead and could stay offline for an hour or until it was unplugged. It now starts within 3 minutes instead of 6, also switches the chip's power off and on before it restarts the mirror, and saves the log when the Wi-Fi works again (*Logs → Saved Logs*), which tells what it took.
- **Notifications**: a bell at the top of the admin page tells what happened to your mirror in plain words: updates of MirrorDash, the system and the modules, an update that failed or waits for you, a module that kept crashing, the Wi-Fi or screen that was restarted, a power cut. Mark them read one by one or all at once. While an error is unread, the mirror shows *Error: see the admin page* at the top.
- **Give a module your own name**, such as *Kitchen Clock*: the new *Name* at the top of its settings. The name shows on the admin page and in its notifications, so with two clocks you can tell which one is meant.
- **Modules can update themselves at night too**: turn on *Update modules automatically* under *Updates*. A module you'd rather update yourself has *Update automatically* in its own settings to keep it out. One update a night: the system first, then MirrorDash, then the modules.
- A new version of MirrorDash or of a module that doesn't install or start is tried on three nights at most, as a system version already was, then waits until you install it yourself or a newer one comes.
- **Update All Modules** (and the nightly update) no longer gives up on every module when one of them doesn't work: that one stays as it was, the others are updated.
- **Automatic backups**: every week, when something has changed, the mirror makes a backup by itself at night, passwords and Wi-Fi included. It stays on the mirror (it can be restored, not downloaded), and the newest two are kept, marked *Automatic* in the Backup list.
- A backup is now written so that a power cut while it is being made never leaves a broken backup file behind.
- A module switched off on the admin page greys out at once, and a switch whose change could not be saved goes back to how it was, instead of showing a setting the mirror doesn't have.

## [0.15.1] - 2026-11-07

- A system update that didn't start properly is tried again by the automatic updates on the next nights, three times in all, instead of never: a passing fault no longer keeps a mirror off updates for good. A newer system version is always tried.

## [0.15.0] - 2026-11-07

- The admin page's icons are Font Awesome 7: the menu's labels line up.
- **A TV turns off and on with the mirror** over HDMI-CEC, as its remote would, instead of only showing "No signal". A TV showing another input is left alone, and monitors aren't affected. On by default; *Power* has a switch for it. Not yet tried on a TV: tell us how yours does.

## [0.14.0] - 2026-11-05

- **A module's settings can follow a choice**: Photos shows only the settings of the source you pick (Immich's address and key for Immich, and so on) instead of all six sources' in one long list. The others keep what you saved. Modules can also put settings in sections that open with a click.
- The choices in a module's dropdowns read as words (Open meteo) instead of in capitals (OPEN METEO) when the module doesn't name them.
- A setting a module update adds starts at its own default on a mirror that had the module already.
- The rows of a module's lists (a calendar, an entity) have the same switches, sliders and boxes as the rest of its settings, with their explanations; a colour is picked the same way everywhere.
- A backup without a password also leaves out the passwords and keys in a module's lists, and restoring it keeps this mirror's own.

## [0.13.0] - 2026-11-05

- **Module settings can be lists and searches filled by the module**, such as a list of the schools in the municipality you just picked, or a place found as you type. They work while you add a module, before it is saved, and the settings preview does too.
- A password or API key in a list in a module's settings is hidden, with a **Show** button, like the others.
- A module's list settings can have boxes to tick in each row. Home Assistant uses it: choose for each entity which of its humidity, battery, signal and voltage are shown under it (all, as before, until you untick one).
- **A module's settings say what's missing before they're saved**: a setting the module needs, a number out of its
  range or text in the wrong format is pointed out at the field, also in a folded list item, instead of being saved.
- **When the screen keeps crashing**, the mirror pauses modules until it stops: first the module you changed last, then those in Background and Foreground and video, and at last everything but the clock, with a message on the screen. The Dashboard says what was paused and when; **Show Again** brings them back, and so does saving a paused module's settings. Before, a module that crashed the screen could leave it dead until the power was cut, and crash it again after.

## [0.12.0] - 2026-11-03

- Modules can play sound, such as a radio module, through the 3.5 mm jack or a screen's own speakers over HDMI; none of them can listen to a microphone, also one plugged in later. Comes with the next OS image.
- The volume in the Hardware tab now reaches the 3.5 mm jack, and it follows how loud it sounds: before it changed nothing on a mirror.

- **A schedule for each module**: in its settings, under *Schedule*, choose the days and the times it's shown, such as the news on weekday mornings; outside them it's hidden. Add the same module twice for two windows. A carousel now skips the modules that are hidden, by a schedule or by privacy mode, instead of showing a blank turn.

- **Privacy mode**, for guests: only the modules you mark *Shown in Privacy Mode* stay on the screen (the clock, say); with none marked, the MirrorDash monogram or nothing. Turn it on in the Settings tab, with the mirror's button or from Home Assistant. A changed screen setting (privacy mode, modules over a background photo) now reaches the screen at once, without reloading it.

- Modules can take files you upload in their settings, such as photos for a slideshow. Photos are shrunk to your screen on your phone before they're sent, which also removes their location, and they keep their date first in their name. Uploaded files aren't in backups.

- For module developers: `on_shown(shown)` tells a module when its card is on the screen and when not (the screen off, its schedule, privacy mode), so a radio can stop playing when it's hidden.
- For module developers: what `self.fetch` and `self.fetch_json` give back now has the answer's headers too (`answer.headers.get("Retry-After")`), so a module can wait as long as a busy service asks.
- For module developers: a module's settings say `preview: True` when the admin page's preview draws it, so a module that needs a login can show its sample answers there instead of how to log in.
- For module developers: a local mirror (`MIRRORDASH_DEV=1`) comes back by itself after a restart from the admin page, and installs modules from the admin page where it finds them.
- Two new screen positions fill the whole screen: **Background**, behind the other modules, and **Foreground**, in front of them. They are for modules made for them, like a photo slideshow behind the clock or snow falling over it. The Modules map shows them as *Behind* and *In front* when a module is there. Over a background photo the other modules are see-through with their text shadowed, instead of dark boxes; the setting *Modules Over a Background Photo* (Settings tab) chooses a soft dark glow, half dark or dark instead.

## [0.11.0] - 2026-11-02

- A module's settings open in a window over nearly the whole screen, with a preview beside them: the module as it will look on the mirror, following what you change before you save. Modules that come with sample data show it with that, without calling their services; the others show what the mirror shows now. The module's screenshot is gone from there, and Escape closes the window.
- Lists in a module's settings (Home Assistant's entities, calendars, news feeds) show one line per item, which opens when you tap it, and the short settings sit two by two.
- The OS image's own scripts, which run with full rights, no longer read or write through a link the MirrorDash app could put in its folder, nor run what such a file holds; the screen-brightness rule lets only a brightness through. Comes with the next OS image.
- config.txt with MirrorDash's GPIO start line but not its end line (a hand edit) is no longer cut off after that line when the Hardware tab saves: the tab says what to put back.
- The Hardware tab shows the devices it knows when the settings hold one it doesn't (after an update was undone), instead of failing to load.
- A module that stopped or crashed while it played a video no longer leaves the other modules updating only once a minute until the next restart.
- A module's settings open again when its saved list is in an older shape (a list of addresses that became a list of entries): the old entries are left out instead of the settings failing to load.
- With test versions on, an update that was withdrawn on PyPI is no longer offered.
- *Add modules* no longer says a module gets full access to the mirror: each one runs apart, and the warning now says what a module can still do (send what it reads to the internet).
- An icon in a module's settings (Home Assistant's custom icon) suggests icon names as you type and shows the icon beside the name; a name that doesn't exist gets a question mark.
- Saving a module's settings keeps them open, and adding a module turns the window into its settings. The settings have the module's name over them, so choosing another of its cards on the mirror shows, on a phone too.
- HDMI brightness works as before 0.10.0 again: 0.10.0 could say a brightness was set on a screen that never took it. Some screens don't take brightness from a Raspberry Pi 3 at all (a Samsung S24D300 didn't, at any bus speed); the admin page says so.
- The logs no longer show the address a module fetches from, only its server: a private calendar link (Google Calendar's secret address) was written out whole when the mirror was offline, and so ended up in saved logs and diagnostics.

## [0.10.0] - 2026-11-01

- MirrorDash has a website, [mirrordash.net](https://mirrordash.net), with the user guide. [mirrordash.net/download](https://mirrordash.net/download) always has the newest image.
- The admin page's help links open the user guide on the website, which reads better on a phone.
- The user guide starts with a five-step quick start and then follows the setup in order, from the SD card to choosing modules; everything for when something goes wrong is now in one section.
- The user guide says that Apple Home and Google Home need a home hub for Matter, and which device type to pick in Google's Developer Console. Alexa and SmartThings are marked as not tried yet.
- MirrorDash is now open source under the GNU AGPL 3.0 (a commercial license is available too), instead of the non-commercial PolyForm license.
- **MQTT**: the mirror can show up in Home Assistant by itself (*Settings* → *MQTT*), with its screen, brightness, sensors, buttons and CPU temperature, without any YAML. At first Home Assistant can only look; on the card you can let it turn the screen on and off, turn modules on and off, and control what a module offers. Every device logged in to your broker can use what you allow there, so the user guide says what to keep in mind.
- Modules can show values in Home Assistant and take commands from it, when you allow it for them.
- A module keeps to its update interval across restarts by itself, so a restart or a saved setting no longer calls a paid service again. Making a module is simpler too: one that only shows something needs no loop of its own.
- A card's *Last checked* time says when its data was fetched, not when the card was last drawn (after a restart it showed the restart's time with older data).
- A module's video now lands exactly in its place even when it starts playing while its card is still sliding in.
- A module of an installed module's name from somewhere else can no longer change that module's code while it is installed, nor take over the built-in clock's place.
- If the wall that keeps modules away from the mirror and your home network ever stops holding (after a system update, say), no module runs until it holds again, and the Dashboard says so, instead of the modules running unprotected with only a line in the log.
- Brightness now works on HDMI screens that answer only now and then (a Pi 3 with a Samsung S24D300 took about one try in three): the mirror tries a few times, and the admin page no longer says the screen can't do it.
- The Dashboard's power warning no longer comes up for a Pi that only got hot: it now shows only when the power supply really dropped too low.
- A Wi-Fi network with a `:` or `\` in its name now shows with its real name in the network list, and joining it works.
- The admin page no longer keeps asking the mirror for its screen, sensor and GPIO status while it sits in a browser tab you aren't looking at.
- A screen tool that stops answering can no longer hold up the mirror's screen settings: each one gets a few seconds.
- A backup made without a password holds no password at all: the MQTT broker's, the Matter pairing code and the modules' API keys stay out too. Restoring one keeps the ones the mirror has (it no longer forgets the MQTT password).
- In *Logs*, a module's error shows whole in that module's log (not half of it in the system log), and a module's log no longer shows another module whose name starts the same.
- If one saved setting can't be applied when the mirror starts, the others still are (the pi user's password, SSH, Matter).
- A carousel group whose name has a `"` in it no longer keeps its modules off the mirror.
- A new admin password, and a backup's password, must be at least 8 characters (one you already have keeps working).
- After 5 wrong passwords in a minute, a phone on IPv6 can no longer just take a new address and go on guessing: the lockout covers its whole network.

## [0.9.5-os2] - 2026-10-26

OS image with MirrorDash 0.9.5.

- A Pi 3 whose Wi-Fi chip hangs (it can during a long download, like an OS update) gets its Wi-Fi back by itself: the mirror starts the chip again, and restarts if that doesn't help, instead of staying offline until it's unplugged.

## [0.9.5-os1] - 2026-10-26

OS image with MirrorDash 0.9.5.

- A module's home-network address can no longer be the mirror itself, even when it is typed in its settings.
- A module can no longer hold on to the modules' memory with temporary files, getting the other modules stopped or slowing the whole mirror until it restarts.

## [0.9.5] - 2026-10-26

- A module can no longer change where another module is installed from when you install or update that one.

## [0.9.4-os1] - 2026-10-26

OS image with MirrorDash 0.9.4.

- A module that reaches a device on your home network (like Home Assistant) reaches only its own address, not another module's.

## [0.9.4] - 2026-10-26

- Each module is now installed in a folder of its own, so one module's install can no longer change another module's code or run code in it. **After this update the mirror shows no modules until you install them again** under *Modules → Add modules*; their settings are kept.
- Each module now runs on its own, as a user of its own: one module can no longer read another's settings, saved data or keys (like the Home Assistant token), and a module that crashes or uses up the modules' memory stops alone while the others keep running. After it stops three times in a row soon after starting, it stays off and the *Dashboard* names it, with *Start Modules Again*.
- Changing a module's settings restarts only that module, and moving it on the screen restarts none: the other modules keep their place and what they show.
- The *Logs* tab shows each module's lines under its own name.
- *System Language* in *Settings* lists every language again, not only five.
- Opening `mirrordash.local` on a phone or computer goes straight to the admin page. What the mirror shows is shown only on the mirror, so a module's card can't use your admin login.
- A module's scripts on the mirror (a ticking clock, a scrolling news list) run only for MirrorDash's own modules and the ones you allow in the module's settings (*Run its scripts on the mirror*): a script could read what the other modules show and send it elsewhere.
- Modules can send each other messages again, now only the ones a module makes public (for module authors: `publish(..., public=True)`).
- Needs the system update that comes with this version: on an older one no module runs, and the admin page says so.

## [0.9.3-os1] - 2026-10-25

OS image with MirrorDash 0.9.3.

- Modules have a space of their own on the SD card (a quarter of it, at most 8 GB): one that fills it can no longer fill the card. It's made at the first start of this version, which then takes a little longer.
- Modules no longer see the mirror's own system details (its processor, memory and kernel settings), only their own processes.
- Modules run apart from MirrorDash, as their own user: they can no longer read MirrorDash's settings, passwords and logins, change the mirror's system or network, or reach the devices on your home network. A module that needs one (like Home Assistant) reaches exactly the address you type in its settings; the admin page says so under that field. Modules can still use the GPIO pins, I²C and SPI, but of the I²C buses only the one on the GPIO header: a module can no longer change the screen's brightness or turn it off. A module that fills the SD card no longer keeps MirrorDash from saving its settings. A module that uses too much memory is stopped before it slows down the screen.
- Update the Home Assistant module when its new version is out: until then it can't reach Home Assistant. Type your Home Assistant address in its settings: the suggested one is only a hint now and opens nothing until you type it.
- Modules are installed by the modules' own user, apart from MirrorDash: installing or updating one never runs its code as MirrorDash. Modules installed before this version keep running, but can't be updated or removed: use *Reinstall MirrorDash* (it removes them) and install them again. The admin page logs an error if the modules' limits don't hold on your mirror.
- *Reinstall MirrorDash* (was *Reinstall MirrorDash and Modules*) reinstalls MirrorDash only; your modules stay as they are.
- Modules get only the GPIO pins they ask for, and only free ones: never the pins of the devices in the *Hardware* tab, the I²C pins while a light sensor is set up, or the Pi's own (like the SD card's).
- The mirror's screen can no longer reach devices on your home network either. A module that shows a camera at home needs a version that shows it through its own address.
- Two mirrors with Matter in one home are two devices in the home apps, not one. Resetting the pairing makes the mirror a new device.
- Safer: modules can no longer use full admin (root) rights on the mirror; the system's own leftover rule that allowed it is removed. The mirror's logs, developer logging and storage setup can no longer be tricked into overwriting system files, and Wi-Fi rights are limited to what the mirror uses.
- Backups larger than 1 MB can be uploaded through `mirrordash.local` (and the setup page).
- The mirror no longer gets stuck without Wi-Fi or setup network when several saved networks are out of range.
- *Power* → *USB*: turn the USB ports off on a Raspberry Pi 3 (or 1, 2, Zero), so the mirror runs a little cooler. The Ethernet port goes off with them, so the mirror needs Wi-Fi.

## [0.9.3] - 2026-10-25

- Fixed: a module could have a backup or a restore read or write MirrorDash's own files, by swapping one of its folders while the backup was being made.

## [0.9.2] - 2026-10-25

- Modules that keep stopping soon after they start (one using up its memory, most likely) are paused after the third time, instead of starting over every few seconds; the *Dashboard* says so and starts them again with one button.
- A new push button is suggested on GPIO 3 (pin 5), the pin that also starts the mirror after it was shut down.

## [0.9.1] - 2026-10-25

- Modules can offer their own web addresses on the home network (`http://mirrordash.local/api/modules/<module>/...`), for example for a sensor or a phone shortcut to call.
- MirrorDash no longer answers on port 8000 from the home network, only at `http://mirrordash.local` (port 80) as before.
- Fixed: a module could run code in the admin page, through its icon or the texts of its settings, and so act as you while you were logged in.
- MirrorDash never runs a module's code to show the admin page or to check an update any more.
- Saved files of modules from before this version are gone (modules keep them in a folder of their own now). Usually they only remember the last answer they fetched.
- *Settings* → *Updates* → *Check for Updates* also checks every module, lists the ones with a new version and updates them all at once with *Update All Modules* (MirrorDash restarts once). It says when it last checked.
- The *Dashboard* says when modules have new versions, not only MirrorDash.
- A backup with a password is now properly encrypted, and also holds the admin password, the SSH password and the saved Wi-Fi networks, so a new mirror can be set up from it in one step. A backup without a password holds none of them. Backups made before this version can't be restored.
- Set up a new mirror from a backup: on the Wi-Fi setup page, tap *Set up from a backup instead*. The mirror joins a Wi-Fi network from the backup and restores everything else by itself.
- A backup no longer contains your login sessions, and a crafted backup file can no longer delete folders on the mirror. A restore that fails halfway no longer damages the installed modules.
- Saving a module's settings no longer flickers the screen or briefly drops the mirror from Home Assistant and other Matter apps.
- *Logs* → *Diagnostics* shows whether the modules' limits hold, how much memory they use and how often they restarted, and downloads one file with the versions and logs to send when asking for help (no settings or passwords in it).
- Fixed: updating or adding a module when one was already installed failed with "Operation not permitted".
- Fixed: a button that bounces no longer turns a double press into a triple, or a long press into short ones first.
- Fixed: after a restart the cards of an area could show in another order than the one you set (a card that loaded faster came first).
- Fixed: the mirror screen no longer jumps back to the first slide, or stops rotating, when a module in a carousel updates often.
- Fixed: the mirror screen reloads after MirrorDash restarts (a module installed or removed, a backup restored) instead of showing old content.
- Fixed: removing a module whose uninstall fails keeps its settings.
- Fixed: the admin page and the mirror screen stay responsive while a password is checked or a module is installed, and one stuck browser no longer delays the screen.
- Fixed: the Wi-Fi API now locks out after wrong passwords, like the login.
- Fixed: turning SSH on or off says so when it fails, and a setting saved meanwhile is no longer lost.
- Fixed: a text setting can be "true" or "false", and wrong values for system settings give a clear error.
- Fixed: the "Reconnecting" badge no longer hides while the connection is still down.
- Fixed: after MirrorDash restarts with the screen off, the screen follows its schedule again; a screen on/off command that fails is no longer reported as done.
- Fixed: a system update that didn't start is no longer installed again every night.
- Fixed: sensor readings keep updating after one failed reading, and the Offline badge no longer shows on networks that only block the two test addresses.
- Fixed: the Matter on/off switch no longer flickers back to the old state, and a Wi-Fi country problem no longer reports the time zone change as failed.

## [0.9.0-os1] - 2026-10-23

OS image with MirrorDash 0.9.0.

- Node.js and the Matter node (matter.js), off until Matter is turned on in the admin page (about 90 MB on the card).
- The admin page shows the system's release (e.g. v0.8.2-os1) next to its build date, from the next OS image on.
- uv, which installs MirrorDash and the modules, is the newest 0.13.x, and its bug fixes come with each image.
- Safer: the app can no longer get full control of the system through its own few admin rights. It sets only the pi user's password, and the screen brightness and Wi-Fi without admin rights at all.
- The pi user has no default password any more (it was `raspberry`); turning SSH on sets yours.
- A network cable plugged in during the Wi-Fi setup stops the setup network at once, so the admin page opens without setting up Wi-Fi or restarting.

## [0.9.0] - 2026-10-21

- MirrorDash runs on FastAPI 0.158 and uvicorn 0.54, and from now on gets their bug fixes by itself, without a new MirrorDash version for each.
- Every MirrorDash update also brings the newest bug-fix version of its Python (3.14.x).
- Matter: add the mirror to Apple Home, Google Home, Alexa, SmartThings or Home Assistant and turn its screen on and off from there. Turn it on under *Settings* → *Matter* and scan the code (from the next OS image on).
- Fixed: changing a setting from Home Assistant or the *Power* tab could turn SSH on at the next restart, with the system's default password. SSH now only ever starts after you set your own password for it under *Settings*.
- *Add modules* marks the modules made by MirrorDash as *Official*, and says before installing any other that it gets full access to the mirror. A package on PyPI can no longer take the name of an official module.

## [0.8.1-os1] - 2026-10-21

OS image with MirrorDash 0.8.1.

- Each OS image comes with a list of the versions of all its packages (`mirrordash-os-*.packages.txt` with the release, `/usr/share/mirrordash/packages.txt` on the mirror), to compare builds when something breaks.
- Every OS image gets the newest system packages, certificates and uv when it is built, and a test version of the app the newest Python packages. This also brings the fix for the compromised eMudhra certificates (2026-10-20).

## [0.8.1] - 2026-10-21

- The mirror starts again: in 0.8.0 it stayed on "MirrorDash didn't start" after every start, while MirrorDash was running fine underneath.
- Creating or uploading a backup works on a new or reset mirror. Before, it failed with an error until the mirror had a backups folder, which only older mirrors had.

## [0.8.0-os1] - 2026-10-21

OS image with MirrorDash 0.8.0.

- The mirror can play sound and video for modules (radio, TV, a doorbell camera), with the Pi's own video decoder. It adds about 15 MB to the system.

- After a restart without internet, the mirror's clock starts at the last time it knew instead of the date the system was built, so times and secure connections are right sooner.

- If the storage partition (settings, modules, Wi-Fi) has errors after a power cut, the mirror repairs it at start and keeps the log. Before, it could start as if new and forget everything at the next restart; now, if it can't be repaired, the screen says so.
- The automatic restart of a frozen screen or app (0.7.1) comes with the OS image.
- A system update no longer deletes your modules or your MirrorDash updates when it brings a new Python: MirrorDash's Python now lives with your settings, and a system update doesn't touch it.
- If MirrorDash can't start on a new system version, the mirror goes back to the old system and keeps MirrorDash as it was. Before, it took the older MirrorDash, or Safe mode, and could keep the broken system.
- A system update is kept only if the mirror reaches the internet with it. Before, an update whose Wi-Fi didn't work could be kept because the setup hotspot counted as a connection, and the mirror then couldn't get the update that fixed it.
- A mirror that has put up `MirrorDash-Setup` (for example after a power cut, when the router starts after the mirror) goes back to your Wi-Fi by itself within a few minutes. Before, it kept putting the hotspot back up and stayed there until it was restarted.

## [0.8.0] - 2026-10-21

- Security: the admin page no longer keeps your password in the browser or sends it with every click. You log in once per device (for 30 days), there is **Log Out on This Device**, a new password logs out every other device, and after five wrong passwords the mirror waits a minute. Other web pages can no longer talk to the admin page on your behalf.

- **Reset Mirror** at the bottom of Settings makes the mirror as new, for giving it away or starting over, without reflashing (it needs the next system version).

- Updates install themselves at night (Settings → Updates → *Install updates automatically*, on unless you turn it off), with the same safety as the buttons: an update that doesn't work is undone and isn't tried again by itself.

- A wrong password for an encrypted backup now always says so. Before, about one wrong password in 256 was reported as a broken backup file.

- Security: a backup file or a community module's PyPI page could put script into the admin page (a crafted module name, release notes, or file name). Everything they bring is now shown as text only.

- Installing or updating a module, or MirrorDash, now stops at once with a clear message when the mirror's storage is nearly full. Before, it could fail halfway.

- When a new MirrorDash needs a newer Python, the mirror installs it with the update and first checks that every module works with it. If some don't, nothing changes: the update lists them and you choose whether to install anyway (they're turned off, with their settings kept) or wait.
- In Safe mode, **Reinstall MirrorDash and Modules** now really brings your modules back. Before, it reinstalled MirrorDash without them, and the modules were then gone for good.

## [0.7.1] - 2026-10-19

- A settings file damaged by a power cut no longer resets the mirror to its defaults: it goes back to the last good settings, and keeps the damaged file next to them.
- If the mirror's screen freezes or the app stops answering, the mirror restarts it by itself within about 6 minutes and keeps the log under **Logs → Saved Logs**.

## [0.7.0-os2] - 2026-10-19

OS image with MirrorDash 0.7.0.

- The system part of the SD card is now compressed (squashfs): about 1.3 GB to flash instead of 3.7 GB, and locked from the very first start, so the mirror no longer restarts once by itself when it's new.
- After a kernel crash the mirror restarts after 10 seconds instead of staying black.
- mirrordash.local works right after Wi-Fi setup. Before, the mirror could end up as mirrordash-2.local until the next restart.
- The system underneath MirrorDash can now be updated from **Settings → Check for Updates**, without reflashing the card and keeping everything. The mirror tries the new version first and goes back to the old one by itself if the network or MirrorDash doesn't start with it. This image is the last one you need to flash; it needs an SD card of at least 8 GB.
- A broken system update falls back within about half a minute instead of more than three.
- When an update goes wrong, the mirror keeps the log that explains why under **Logs → Saved Logs**, where it can be downloaded or deleted. Otherwise nothing is saved, so the SD card doesn't wear out.
- A mirror whose Wi-Fi stays connected but stops passing traffic now notices within about 6 minutes, keeps the log under **Logs → Saved Logs** and reconnects by itself. Before, it could stay unreachable until it was restarted.
- When the Wi-Fi chip doesn't start (it happens now and then on a Pi 3), the mirror starts it again by itself within a few minutes, and restarts as a last resort if it has no network at all. Before, it stayed without Wi-Fi until someone restarted it.
- On a Raspberry Pi 3, a system update also renews the Pi's start-up firmware (once the new system has started properly), so it keeps up with the new Linux version. It's written next to the old one and switched in one step, so a power cut can't leave it half-written.
- **Settings → Developer → Developer logging** keeps the whole system log across restarts, for finding out why something went wrong. It turns itself off after 7 days, so the SD card isn't worn by a forgotten switch.

## [0.7.0] - 2026-10-19

### Fixed
- The *Offline* badge on the mirror shows only when the mirror really can't reach the internet. Before, it could show while the mirror was online (and stay away while nothing got through).

## [0.6.3] - 2026-10-19

### Changed
- **Settings → Updates** shows MirrorDash and the system in two parts, each with its installed version and its own install button. When both have an update, the system goes first.
- The messages after a failed update say what happened in plain words: *Update Undone* when the new version didn't start and the old one is back, *Safe Mode* when MirrorDash started without your modules, each with a pointer to the saved log. The button to fix it is now **Reinstall MirrorDash and Modules**.

## [0.6.2] - 2026-10-12

### Added
- A Reload Screen button in the Power tab loads the mirror's page again, for example if it looks wrong.
- Every password field in the admin page has Show/Hide.
- Change the admin password under *Settings → Admin Password*.
- Change the mirror's Wi-Fi under *Settings → Wi-Fi*. If it can't join the new network, it goes back to the old one and says why.
- When its Wi-Fi is gone for good (a new router or password), the mirror starts `MirrorDash-Setup` within a few minutes, without a restart. *Needs the new OS image.*
- A recovery code, shown once when you set the admin password. *Forgot password?* now takes this code instead of a PIN on the mirror's screen, so standing in front of the mirror is no longer enough to take over the admin page. Lost the code too? The user guide shows how to reset the password over SSH or on the SD card.
- While the screen is off, the modules stop fetching data, which saves calls to paid or rate-limited services. When the screen comes back on, a module whose update was due fetches it right away; the others keep to their own schedule.
- Modules can fetch any kind of data through the mirror (RSS, calendars, POST APIs), not only JSON, so all of them get the sleep above and keep showing their last answer when the internet is gone. The calendar and news modules now use it.
- Saving a setting no longer makes every module fetch its data again, and a module on the screen no longer redraws (flickers) when nothing in it changed.
- The dashboard shows the CPU's load next to its temperature, and marks a module on the screen that is set up but no longer installed.

### Changed
- The Modules tab starts with a map of the mirror: its top, middle and bottom, with every module where it sits. Tap one to change it, or switch it on and off right there. Below it, the installed modules are a short list that says where each one is and whether an update is waiting, and *Add modules* shows each community module's screenshot, author, stars and last update before you install it.
- The admin page has one quiet look: white is the only accent, colour only means a status, and the MirrorDash monogram is at the top (also on a phone).
- SSH (now under *Developer*) and the Home Assistant token (*API*) moved from Hardware to Settings. Hardware is the screen and what's connected to the Pi.

### Fixed
- *Add New* under a module's instances gives the new one its own name (Clock 2) and says it is new, with *Add to Mirror* instead of Save. Before, it could reuse the first instance's name and looked like nothing happened.
- A module that is set up but no longer installed (removed outside the admin page, or from a backup of another mirror) can be removed from the map on the Modules tab. Before, only editing `config.json` cleared it.
- *Rebuild environment* no longer loses modules installed from GitHub or added more than once: it reinstalls exactly what was installed, and if one of them can't be installed it keeps the old environment.
- The SDK for writing modules (`mirrordash-sdk`) no longer shows up as a module to install.
- After a power cut, the mirror no longer stays on `MirrorDash-Setup` when it started before the router: it tries your Wi-Fi again every few minutes. *Needs the new OS image.*
- *Forgot password?* no longer lets anyone on the home network lock you out: it used to remove the password before a new one was chosen.
- Turning on SSH says so: the button shows that it's working, then "SSH is on" with how to log in, or why the password was refused. Before, the click often did nothing visible, and a refused password still left SSH marked as on.
- The Modules tab no longer becomes wider than a phone's screen.
- A module setting with a quote (") in it no longer breaks the module's settings form.
- After an update the admin page loads its new look and script right away, instead of what the phone had cached.
- After a MirrorDash update the screen shows the new version right away; before, the mirror's page kept the old version's look and behaviour until the mirror was restarted.
- Updating MirrorDash right after a new version is published installs that version. Before, it could reinstall the current one, say it had updated and restart for nothing; now it says the new version isn't available yet and stays as it is.
- Discover New Modules lists every module on GitHub again (weather, calendar, Home Assistant, …), not just the clock. It now asks GitHub once per refresh instead of once per module, which used up GitHub's hourly limit for the home network. When GitHub refuses anyway, the page says the refresh failed instead of quietly showing only the clock.
- The clock (or any module) no longer keeps pulsing when the mirror's screen switches to the mirror page right after setup.

## [0.6.0-os1] - 2026-10-08

OS image with MirrorDash 0.6.0.

### OS image
- Wi-Fi follows the country of the mirror's time zone (taken from your phone during Wi-Fi setup), from the next restart. Before, every mirror used the US rules, and could not see networks on channel 12 or 13, which are common in Europe.
- Settings, Wi-Fi, installed modules and updates are kept when the mirror restarts. Before, the read-only protection also covered the storage partition, so everything saved after the first start was lost at the next restart.
- The Wi-Fi password is no longer written in plain text to the system log (also shown on the admin page's Logs tab).
- The mirror uses compressed memory as swap, so it no longer runs out of memory as easily. Before, swap failed to start and a failing system service was retried every time something started.
- Brightness on HDMI screens (ddcutil).
- Allows a second, third and fourth push button.
- Each mirror gets its own password for the MirrorDash-Setup network instead of `mirrordash`. The mirror shows it during Wi-Fi setup, and it stays the same until the SD card is flashed again.
- Includes `zip`, which creating a backup needs.
- Comes with clock module 1.1.1, where the clock ticks again (each clock on the screen keeps its own time) and no longer shifts sideways or shimmers as the seconds change. Before, the mirror offered the old clock as an "update".
- No mouse pointer in the top left corner of the screen.
- No package lists downloaded in the background (the app updates itself, the OS comes as a new image).
- The start, restart and shutdown screens show a slowly breathing monogram, so a long start never looks frozen.
- A sharp, pure-black start screen with the MD monogram, instead of a grainy picture that was scaled down (and blurry) on smaller screens. Restarting and shutting down now show their own screens; before, the screen just went black.
- Phones say "Sign in to network" when they join MirrorDash-Setup, like on a hotel Wi-Fi, and open the setup page by themselves. No address needs to be typed (if needed: http://mirrordash.setup).
- Allows shutting down and setting the button and sensor pins from the admin page (needed for the features above).
- Updates and installed modules are no longer undone when the mirror restarts.
- On first start without Wi-Fi, the Wi-Fi setup screen is shown right away.
- The SD card is now protected automatically: the mirror switches to read-only mode by itself after its first start (this takes one extra restart), and only once the storage partition is ready. This also works when the mirror has no Wi-Fi yet at its first start; before, it then silently stayed writable.
- Wi-Fi no longer stalls for long periods on the Raspberry Pi 3 (Wi-Fi power saving is turned off).
- The browser no longer crashes a couple of times on every start-up.
- Every image contains exactly the app version it is released with, built from fixed versions of its tools.
- Source code and developer settings are no longer included in the image.

## [0.6.0] - 2026-10-08

### Added
- Home Assistant can show the mirror's status and sensors, turn the screen on and off and set the brightness. Create a token under Hardware → API Access; the user guide has a ready setup to paste.
- Up to four push buttons, each with its own actions.
- Choose how long a long press is (1, 1.5, 2 or 3 seconds). It is 1.5 seconds to begin with; before, it was 1 second.
- Add the admin page to your phone's home screen and it opens full screen, with the MD icon (also on iPhone).
- A "Turn on SSH" button next to the new SSH password; before, only Enter saved it.
- The MD monogram on the Wi-Fi setup screens and the admin password screens.

### Changed
- Messages in the admin page float over it, instead of pushing the whole page down and back up.
- When the phone wakes up with the admin page open, it says "Reconnecting to the mirror…" and only says it can't reach the mirror after 20 seconds without an answer.
- After Wi-Fi setup the mirror no longer restarts: it shows its clock right away. With a wrong Wi-Fi password, MirrorDash-Setup comes back within a minute (same password) instead of after a restart.
- Installing or updating a module names it plainly, for example "mirrordash-clock (v1.0.1)", instead of showing its full web address.

### Fixed
- Brightness works on HDMI screens that understand DDC/CI (most computer monitors). Before, the setting did nothing on HDMI; now the Hardware tab says when a screen can't take it. Needs the new OS image.
- The progress window while a module is installed, updated or removed, MirrorDash is updated or restarted, was invisible, so nothing seemed to happen. It shows again.

## [0.5.0] - 2026-10-08

### Added
- The Wi-Fi setup screen on the mirror shows a QR code: point your phone's camera at it to join the setup network without typing.
- Try new versions of MirrorDash before everyone else: turn on "Test versions" under Settings → MirrorDash Updates.
- Connect a push button and choose what a single, double, triple and long press does: turn the screen on or off, restart MirrorDash, restart the mirror, or shut it down. Replaces the old screen on/off button setting.
- See the room's temperature, humidity and light level on the dashboard.
- Restart and shut down the mirror from the Power tab.
- A screen timeout: the screen can be "off until woken", or off outside its schedule, and light up for a while when someone is in front of the mirror, the button is pressed, or Home Assistant calls `/admin/screen` (optionally with its own time). Choose whether every new activity keeps it on longer or it stays on a fixed time. The Power tab explains each choice.
- Connect a fan that cools the Pi by CPU temperature: on/off (2 or 3 wires, with a transistor) or a 4-wire PWM fan with speed steps.
- A "Sensors & Inputs" list in the Hardware tab: add a push button, a PIR motion sensor, an mmWave presence sensor (also notices someone standing still), a DHT11 temperature & humidity sensor or a BH1750 light sensor, with wiring hints for each.
- Modules can react to the push button, presence and the room sensors (for module developers: the `hardware.button`, `hardware.motion`, `hardware.climate` and `hardware.light` events).
- A button on GPIO 3 can also start the mirror again after it has been shut down (shown as a tip in the Hardware tab).

### Changed
- For module developers: `self.fetch_json(url, headers=…)` fetches data with a timeout and falls back to the last answer when it fails, and every component on the design page (`/design`: data lists, forecast and agenda lists, gauges, stats, callouts, `.module-message` and more) now works inside modules: copy its markup into the module's template. The forecast and agenda components on the design page have their styling back.
- Installing a module by hand under Modules now asks for its GitHub address (Git URL) instead of a package name.
- For module developers: on a local mirror started with `mirrordash-sdk start`, saving a template, setting or translation file shows the change by itself, and the mirror no longer asks for your computer's password.
- For module developers: a module's script now gets its own part of the screen as `root`, so it no longer needs `document.currentScript` (which never worked there). Each copy of a module can keep its own timers there.
- Hardware and Power settings are applied as soon as you change them; the Apply buttons are gone.
- Installing, updating and removing modules shows progress right away, with a timer, and the page knows exactly when the mirror is back. If something goes wrong you see what failed.
- The admin page opens faster, also when the mirror has no internet connection.
- Update checks are remembered for 10 minutes instead of being repeated on every page view.
- The System Analytics values on the dashboard (temperature, memory, network, uptime and more) update every 10 seconds while the Dashboard tab is open.
- Settings are saved as soon as you change them, like Hardware and Power.
- Restart MirrorDash has moved from the top of every page to the Power tab, next to Restart Mirror and Shut Down, with a short explanation of the difference.
- Clearer, plain-language headings and descriptions on every tab, including what a backup does and doesn't contain.
- The Modules tab gets straight to the point: no banner, clearer filter buttons, and storage is only mentioned when it runs low.
- Modules without their own description show their package description.
- The MD monogram is now the icon everywhere (browser tab, home screen), and the first screen after start looks exactly like the start screen before it.
- It's always visible that something is happening: a moving line while the mirror starts, a loading line at the top of the admin page while a tab loads, and animated dots on the Wi-Fi setup page.
- If MirrorDash doesn't start within 4 minutes, the mirror says so and what to do. If the mirror loses MirrorDash for more than 2 minutes, it shows "MirrorDash isn't responding" instead of reconnecting silently forever.
- A new Wi-Fi setup page for the first start: tap your network in a list, type the password (with a Show button), and the page tells you where to find the mirror afterwards (mirrordash.local). The time zone is taken from your phone. The text on the mirror during setup is simpler too.
- The dashboard shows which module sits where on the screen (turned-off modules dimmed), not just which positions are in use.
- Logs: errors and warnings are coloured, a filter box shows only matching lines, and the log fills the screen.

### Fixed
- Loading spinners no longer keep spinning after a task has finished or was cancelled.
- On phones, all tabs fit in the bottom bar, only the selected tab is highlighted, and the Backup page no longer hides the tab bar.
- On phones, the saved backups' Restore, Download and Delete buttons are no longer cut off, the dashboard values fit two per row, and the screen buttons in the Power tab no longer run off the edge.
- Help texts are easier to read (higher contrast).
- Restoring a backup keeps the admin password of the mirror you restore on; before, the old mirror's password came back after the restart. Backups no longer contain the admin password at all.
- After restoring a backup, the push button, sensors and fan work again: the mirror sets their pins and restarts itself.
- Modules installed from GitHub are installed again when you restore a backup (before, they went missing).
- The global settings (language, time zone, units) load on every mirror; before, they could fail to load when no installed module happened to include a language list.
- Switching tabs quickly no longer sometimes shows the previous tab.
- Log text is always shown as plain text in the admin page.
- Wi-Fi setup no longer ends with "Network request failed" when the mirror leaves its setup network to connect.
- A wrong Wi-Fi password during setup no longer leaves the mirror without any network until it's unplugged: it restarts and opens MirrorDash-Setup again.
- The Wi-Fi setup page always lists the networks the mirror found, and never its own MirrorDash-Setup network.
- Modules no longer show "Update available" again right after being updated.
- The update banner on the dashboard is only about MirrorDash itself and opens Settings, where the update is installed. Module updates are shown on each module in the Modules tab.
- The screen layout overview on the dashboard shows the real 3×3 grid on phones.
- Confirmation questions use the admin page's own dialog instead of the browser's pop-up.
- The admin page no longer shows system details (network, IP address, modules) before you have logged in.
- Error messages are always shown in the admin page; some failed actions used to show nothing at all.
- The PIR motion sensor works again: it never did on the OS image, because the app's Python had no GPIO library. The screen can now also be controlled by an mmWave presence sensor.
- Modules no longer receive the same event several times after settings have been saved.
- On first start without Wi-Fi, the mirror switches to the Wi-Fi setup screen by itself instead of staying on the admin password screen, and phones that join the setup hotspot are sent straight to Wi-Fi setup.

## [0.4.0-os1] - 2026-10-06

OS image with MirrorDash 0.4.0.

### Added
- The clock module comes pre-installed and enabled.

## [0.4.0] - 2026-10-06

### Added
- Use several copies of the same module, for example two clocks in different time zones.
- Modules float freely in their screen area, with optional maximum width and height, layering and transparency per module.
- Screen margin setting for each edge, for frames that cover part of the screen.
- Forgot your admin password? A recovery PIN is shown on the mirror screen. The same works if the password settings get damaged.
- Modules can have their own icons in the admin page.

### Changed
- The clock is now a separate module instead of being built in.
- Module updates from GitHub only use published releases.
- Confirmation messages in the admin page match the rest of the design instead of using browser pop-ups.

### Fixed
- The admin page no longer freezes while the list of community modules loads.
- Modules no longer overflow the screen height.
- Fixed login loops and a crash when opening module settings.

## [0.3.4-os1] - 2026-07-01

OS image with MirrorDash 0.3.4.

### Fixed
- The mouse pointer is hidden on the mirror.
- Saved Wi-Fi networks are no longer damaged.

## [0.3.4] - 2026-06-29

### Added
- Phones that join the setup hotspot open the Wi-Fi setup page automatically.
- A restart screen in the admin page while the mirror restarts.

## [0.3.3-os1] - 2026-06-29

OS image with MirrorDash 0.3.3.

### Fixed
- Wi-Fi passwords are stored safely and survive restarts.
- Several fixes for creating the storage partition on first start.

## [0.3.3] - 2026-06-29

### Added
- An "Offline" notice on the mirror when the internet connection is lost.
- A refresh button for the community module list.

### Fixed
- Setting up Wi-Fi from the setup hotspot works again.
- No more black screen at start-up while the mirror checks for Wi-Fi.
- Fixed crashes in the module settings panel and when restoring the system password.

## [0.3.2-os1] - 2026-06-28

OS image with MirrorDash 0.3.2.

### Fixed
- The storage partition is created automatically on first start.
- The mirror no longer gets stuck in recovery mode or on a black screen during start-up.
- The browser cache is cleared every hour so the mirror doesn't run out of memory.
- The browser no longer gives up after crashing a few times during start-up.

## [0.3.2] - 2026-06-28

### Added
- Community modules published on GitHub show up in the admin page.

### Fixed
- Screen on/off scheduling works right after start-up.

## [0.3.1-os1] - 2026-06-25

OS image with MirrorDash 0.3.1.

### Changed
- Start-up rebuilt for reliability: the screen, browser and Wi-Fi setup start in a fixed order, and an update that fails to start is rolled back automatically.

## [0.3.1] - 2026-06-25

### Fixed
- Updates and backup restores are more reliable.

## [0.3.0-os2] - 2026-06-23

OS image with MirrorDash 0.3.0.

### Fixed
- Fixed boot files being installed in the wrong place, which could stop the image from starting.

## [0.3.0-os1] - 2026-06-23

OS image with MirrorDash 0.3.0.

### Fixed
- Automatic login to the mirror screen works.

## [0.3.0] - 2026-06-23

### Added
- Community modules from PyPI are listed in the admin page.
- The admin page remembers which tab you were on.

### Changed
- The admin page was rebuilt and loads faster.
- Clearer instructions on the Wi-Fi setup screen.
- Modules can no longer break each other's styling.
- Icons and fonts work without an internet connection.

## [0.2.4-os1] - 2026-06-16

OS image with MirrorDash 0.2.4.

### Added
- First OS image built automatically, with a checksum file to verify the download.
- Quiet start-up without boot messages on the screen.

## [0.2.4] - 2026-06-15

### Added
- Wi-Fi setup and the loading screen work without an internet connection.

### Fixed
- Saved Wi-Fi networks survive restarts.

## [0.2.3] - 2026-06-14

### Fixed
- Settings and styling fixes.

## [0.2.2] - 2026-06-12

### Fixed
- Installing MirrorDash from PyPI works.

## [0.2.1] - 2026-06-12

Maintenance release; no changes for users.

## [0.2.0] - 2026-06-12

First release.

- Reach the mirror at `mirrordash.local`, with no IP address or port number.
- The mirror asks you to set an admin password on first start.
