# MirrorDash User Guide

From a blank SD card to a mirror on the wall. The admin page explains its own settings where you change them; this guide covers the rest.

## Quick start

You need a Raspberry Pi 3 B or newer, an SD card of 8 GB or more, the official power supply, a screen with HDMI, and a two-way mirror with a frame. The [README](README.md#get-started) has the whole list, with what to look for.

1. **Download** the newest image at [mirrordash.net/download](https://mirrordash.net/download) and flash it onto an SD card with [Raspberry Pi Imager](https://www.raspberrypi.com/software/) (*Choose OS* → *Use custom*). All versions are under [Releases](https://github.com/Menturan/MirrorDash/releases): an image is a release whose name ends in `-os1`, `-os2`, ….
2. **Start** the Pi with the card, the screen and the power plugged in. It shows the Wi-Fi setup.
3. **Join** `MirrorDash-Setup` on your phone by scanning the QR code on the screen, and pick your home Wi-Fi.
4. **Open** `mirrordash.local/admin` on your phone, choose a password and save the recovery code.
5. **Choose** what the mirror shows under *Modules* → *Add modules*.

- [1. First start: Wi-Fi setup](#1-first-start-wi-fi-setup)
- [2. The admin page](#2-the-admin-page)
- [3. Choosing what the mirror shows](#3-choosing-what-the-mirror-shows)
- [4. When the screen is on](#4-when-the-screen-is-on)
- [5. Connecting hardware](#5-connecting-hardware)
- [6. Smart home: Matter, the API and Home Assistant](#6-smart-home-matter-the-api-and-home-assistant)
- [7. Updates and backups](#7-updates-and-backups)
- [8. When something is wrong](#8-when-something-is-wrong)
- [9. Safety: your home and the SD card](#9-safety-your-home-and-the-sd-card)

---

## 1. First start: Wi-Fi setup

With a network cable plugged in there is no Wi-Fi setup: open `http://mirrordash.local/admin` right away. A cable plugged in later stops the setup network within seconds.

A new mirror (or one that can't find its Wi-Fi) starts its own network for the setup:

1. **Join `MirrorDash-Setup`** on your phone. The mirror shows its password with a QR code: point the camera at it, or type the password. It stays the same until the card is flashed again or the mirror is reset.
2. **Sign in**: the phone says you need to sign in to the network, like on a hotel Wi-Fi. Tap it and the setup page opens. If it doesn't ask, open `http://mirrordash.setup`.
3. **Choose your Wi-Fi**, type its password and tap **Connect the mirror**.
4. The mirror shows its clock in a moment. Put your phone back on your home Wi-Fi and open `mirrordash.local`. If the password was wrong, `MirrorDash-Setup` comes back within a minute: join it and try again.

<details>
<summary>Set up a new card from a backup</summary>

In step 3, tap **Set up from a backup instead**, choose a backup made with a password, and type that password. The mirror joins a Wi-Fi network saved in the backup and restores everything else by itself, then restarts (a few minutes: the modules are downloaded again). Log in with the admin password from the backup.

</details>

<details>
<summary>Time zone and Wi-Fi country</summary>

The time zone is taken from your phone. It also sets the country for Wi-Fi (which channels may be used) from the next restart; until then, networks on channel 12 or 13 don't show up.

</details>

**Changing Wi-Fi later:** *Settings → Wi-Fi* in the admin page; then put your phone on the same network and open `mirrordash.local`. If the mirror can't join, it goes back to the network it was on, and the card says why.

---

## 2. The admin page

Open **`http://mirrordash.local/admin`** on a phone or computer on the same Wi-Fi as the mirror. If your device can't find `mirrordash.local`, use the mirror's IP address instead (shown in your router).

The first time, you choose an admin password, and the admin page shows a **recovery code** (`XXXX-XXXX-XXXX`) once. Save it in your password manager or write it down.

**Logging in:** each phone or computer logs in once and stays logged in for 30 days; *Log out on this device* is under *Settings → Admin password*. After five wrong passwords in a minute, the mirror waits a minute before it accepts another try.

Forgot the password? See [Forgot the password?](#forgot-the-password).

> **Tip:** Put the admin page on your phone's home screen, so it opens like an app. iPhone: open it in Safari, tap *Share* → *Add to Home Screen*. Android: open it in Chrome, tap the menu (⋮) → *Add to Home screen*.

---

## 3. Choosing what the mirror shows

The clock comes with the mirror; everything else is a module. Open *Modules* → *Add modules* and tap **Install** on the ones you want. A module's own settings, such as the city for the weather or the link to your calendar, open from it in the Modules tab.

### Where things go on the screen

The screen has nine areas: top, middle and bottom, each left, center and right. Two more fill the whole screen: **Background**, behind the others (for photos), and **Foreground**, in front of them (for things like falling snow). A module's *Position*, size and look are under *Placement* in its settings; the map in the Modules tab shows where everything sits, and its info button says how to move things.

The order of the map is the order on the mirror, one for the whole of top, middle or bottom. A wide module goes above or below a whole row of small ones, and modules that take turns in one place sit where the first of them is.

*   A module can be added more than once, for example two clocks in different time zones, each with its own settings.
*   **Taking turns (carousel):** give modules in the same area the same *Take turns with* name under *When it shows*, and they show one at a time.
*   **Only at some times (schedule):** also under *When it shows*, such as the news on weekday mornings. A hidden module keeps updating, so it's current when it comes back. For two windows, add the module twice. A carousel skips the modules that are hidden.
*   **Privacy mode** (*Settings* tab) stays on through a restart.

---

## 4. When the screen is on

The Power tab chooses *Always on*, *On a schedule* or *Off until woken*. Outside the schedule, and in *Off until woken*, the screen can still be woken for a while by someone in front of the mirror (with a motion or presence sensor), a button press set to *Wake the screen*, **Turn on**, a home app over Matter, or Home Assistant (see [6](#6-smart-home-matter-the-api-and-home-assistant)).

*   Turning the screen off by hand keeps it off until something wakes it again or the schedule starts.
*   While the screen is off, the modules don't fetch new data (saving API calls). When it comes back on, those whose update was due fetch it right away.

Use **Shut down** (Power tab) before unplugging the mirror. To start it again, unplug the power and plug it back in, or use a button on GPIO 3 (see the *Hardware* tab).

---

## 5. Connecting hardware

Add buttons, sensors and a fan in the Hardware tab under *Sensors & inputs*; it shows how to wire each one. Some things it doesn't say:

*   **Brightness on an HDMI screen** goes over the cable (DDC/CI). Some monitors have it turned off in their own menu: turn it on there and move the slider again. The official 7" touchscreen and other DSI screens use their backlight instead.
*   **Sound** (for a module that plays, like a radio) comes out of the **3.5 mm jack**, for powered speakers or headphones, or over **HDMI** if the screen has speakers; the module chooses which (the radio has a setting for it). A screen without speakers stays silent without saying so. *Volume* in the Hardware tab is the whole mirror's.

---

## 6. Smart home: Matter, the API and Home Assistant

### Smart home (Matter)

Matter makes the mirror's screen a light in your home app. Turning it on wakes the screen for the screen timeout, just like someone walking by.

Apple Home and Google Home need a home hub for Matter: a HomePod or Apple TV for Apple, a Nest speaker or display for Google.

1. In the admin page, *Settings* → *Matter*, turn on **Show in home apps**. After a few seconds the card shows a QR code and an 11-digit code.
2. In your home app, add a device (Apple Home: *+* → *Add Accessory*) and scan the QR code, or type the code. The phone has to be on the same network as the mirror; no Bluetooth is needed.
3. The app warns that the device isn't certified (certification costs far more than a hobby project has). Choose **Add Anyway**.

<details>
<summary>Google Home: one-time developer console setup</summary>

Google Home only adds uncertified devices it has been told about, once: in the [Google Home Developer Console](https://console.home.google.com), create a project, add a Matter integration with vendor ID `0xFFF1`, product ID `0x8000` and the device type *Light*, and use the same Google account in the Home app.

</details>

<details>
<summary>More than one home app, or starting over</summary>

**More than one home app:** pair the mirror with the first one, then turn on pairing mode for it there (Apple Home: the light's settings → *Turn On Pairing Mode*) and use that new code in the next app.

**Starting over:** *Reset pairing* on the card starts the pairing from scratch. Turning Matter off keeps the pairing for when you turn it on again.

If Matter stops running and doesn't come back (the system restarts it by itself after a crash), the bell on the admin page says so after about three minutes.

</details>

### MQTT

With MQTT the mirror appears in Home Assistant by itself, with nothing to paste into `configuration.yaml`. You need an MQTT broker: the **Mosquitto broker** add-on in Home Assistant is the usual one, with its MQTT integration set up.

1.  **A login for the mirror**: in the Mosquitto add-on's *Configuration*, under `logins`, add one (for example `username: mirrordash` and a long password of its own). Use a login of the add-on, not a Home Assistant user: plain MQTT sends the password unencrypted on your network, and a Home Assistant user's password also opens Home Assistant itself.
2.  **Connect**: in the mirror's admin page, *Settings* → *MQTT*, type the broker (`homeassistant.local` or Home Assistant's IP address), the user and the password, and **Save and connect**. The card says *Online* (*Test connection* sends a message through the broker and back), and the mirror shows up in Home Assistant under *Settings* → *Devices*.
3.  **Choose what Home Assistant may do.** At first it can only look; allow what you need on the card, no more, and save after each change.

Buttons show up as events (single, double, triple, long press) that you can use as automation triggers. Any device logged in to your broker could fake a press or the motion sensor, so don't let them unlock a door or turn an alarm off.

If the mirror hasn't been connected to the broker for 10 minutes (the broker or Home Assistant is off, or the password is wrong), the bell on the admin page says so, with the reason the MQTT card shows. It does the same if MQTT stops because of an error.

<details>
<summary>Who else is on your broker, locking it down, TLS</summary>

**Who else is on your broker.** MQTT can't tell who sent a message: every device logged in to your broker can send the mirror what you allowed on the card. The mirror connects with a client ID of its own that nobody else knows, so another client can only throw it off the broker if it guesses that. The card's *Lock the broker down* says what an ACL file can do on a broker of your own.

Don't add `use_username_as_clientid` to the Mosquitto add-on's `customize` folder: the add-on then doesn't start (tried with add-on version 7.1.3).

**TLS**: tick it on the card when your broker has a certificate a browser would trust (port 8883); a self-signed one isn't accepted. Without TLS, someone on your network can read the mirror's MQTT password and what it sends, and pass for the broker; keep the mirror's login for the mirror alone.

</details>

### The API

Other systems can read the mirror's status and sensors, turn its screen on and off and set its brightness. They need a token: in the admin page, *Settings* → *API* → **Create**. Every call is described, and can be tried with your token, at `http://mirrordash.local/api/v1/docs`.

Every call needs the header `Authorization: Bearer <token>`. `POST /admin/screen` takes the same body as `POST /api/v1/screen` without a token; it is only kept for older automations.

### Home Assistant

With MQTT above you don't need this.

<details>
<summary>Home Assistant without MQTT (REST)</summary>

1.  **Save the token in Home Assistant**: with the token from *Settings → API* (**Create**), add this line to `secrets.yaml`, with `Bearer`, a space and your token:
    ```yaml
    mirrordash_token: "Bearer paste-your-token-here"
    ```
2.  **Add the mirror**: paste this into `configuration.yaml` and restart Home Assistant. Delete the sensors you don't have connected (temperature, humidity, light, motion). If Home Assistant can't find `mirrordash.local`, use the mirror's IP address instead.

```yaml
rest:
  - resource: http://mirrordash.local/api/v1/status
    headers:
      Authorization: !secret mirrordash_token
    scan_interval: 30
    sensor:
      - name: "Mirror CPU temperature"
        value_template: "{{ value_json.cpu_temperature_c }}"
        unit_of_measurement: "°C"
        device_class: temperature
      - name: "Mirror brightness"
        value_template: "{{ value_json.brightness }}"
        unit_of_measurement: "%"
      - name: "Mirror room temperature"
        value_template: "{{ value_json.sensors.temperature_c }}"
        unit_of_measurement: "°C"
        device_class: temperature
      - name: "Mirror humidity"
        value_template: "{{ value_json.sensors.humidity }}"
        unit_of_measurement: "%"
        device_class: humidity
      - name: "Mirror light"
        value_template: "{{ value_json.sensors.lux }}"
        unit_of_measurement: "lx"
        device_class: illuminance
    binary_sensor:
      - name: "Mirror screen on"
        value_template: "{{ value_json.screen_on }}"
      - name: "Mirror motion"
        value_template: "{{ value_json.sensors.motion }}"
        device_class: motion

rest_command:
  mirror_screen:
    url: http://mirrordash.local/api/v1/screen
    method: POST
    headers:
      Authorization: !secret mirrordash_token
    content_type: application/json
    payload: '{"state": "{{ state }}"}'
  mirror_brightness:
    url: http://mirrordash.local/api/v1/brightness
    method: POST
    headers:
      Authorization: !secret mirrordash_token
    content_type: application/json
    payload: '{"value": {{ value | int }}}'

switch:
  - platform: template
    switches:
      mirror_screen:
        friendly_name: "Mirror screen"
        value_template: "{{ is_state('binary_sensor.mirror_screen_on', 'on') }}"
        turn_on:
          action: rest_command.mirror_screen
          data:
            state: "on"
        turn_off:
          action: rest_command.mirror_screen
          data:
            state: "off"

template:
  - number:
      - name: "Mirror screen brightness"
        state: "{{ states('sensor.mirror_brightness') | int(100) }}"
        min: 10
        max: 100
        step: 10
        unit_of_measurement: "%"
        set_value:
          - action: rest_command.mirror_brightness
            data:
              value: "{{ value }}"
```

</details>

---

## 7. Updates and backups

*   **Automatic updates** run between 03:30 and 04:30, one a night: the system first, MirrorDash the next night, and the modules once both are up to date.
*   **A backup** (Backup tab) made with a password sets up a new card on the Wi-Fi setup page (section 1). A backup that was damaged, changed or made by an older MirrorDash is refused before anything is restored, and the mirror says so.
*   **Automatic backups** can't be downloaded and are not encrypted. If the storage partition is ever damaged beyond repair, they are what brings your mirror back (section 8). For a copy somewhere else, make a backup yourself and download it.

<details>
<summary>What happens when an automatic update fails</summary>

A system version that didn't start properly, or a new version of MirrorDash or of a module that doesn't install or start, is tried again on the next nights, three times in all. Then it waits until you install it on the card or a newer version comes. A module that doesn't work holds back no other. A MirrorDash that some of your modules don't work with waits until you choose on the card. A module update that makes the module or the screen crash in its first minutes is undone by itself: the version before comes back, and the bell says so.

</details>

---

## 8. When something is wrong

*   **"The power supply is too weak" on the Dashboard:** the mirror slows down and the SD card can be damaged. Use the official Raspberry Pi power supply (5.1 V, 2.5 A for a Pi 3).
*   **Modules are empty or missing:** check the mirror's internet connection, and the Logs tab for errors.
*   **"MirrorDash isn't responding" on the mirror:** it lost contact with its software for more than two minutes and keeps trying. If it doesn't come back, use **Restart MirrorDash** in the Power tab, or unplug and plug in the mirror.
*   **"MirrorDash didn't start" on the mirror:** if a system update was just installed, wait a few minutes: the mirror goes back to the previous system by itself. Otherwise unplug it and plug it in again. If it keeps happening, the SD card may need a fresh MirrorDash image (restore your backup afterwards).
*   **The bell at the top of the admin page** tells what happened to the mirror: updates, an update that failed or waits for you, a module that kept crashing, a power cut. Grey is news, yellow something that fixed itself, red something that needs you; while a red one is unread, the mirror shows *Error: see the admin page*. Mark it read once you've dealt with it. The newest 50 are kept.
*   **To find out why something went wrong:** *Logs → Saved logs* has the log of every update that failed, of Wi-Fi that stopped passing traffic, of a screen or app that froze and was restarted, and of a storage partition that was repaired or made anew (the newest 5).
*   **"The storage partition was damaged beyond repair and was made anew" on the bell:** the mirror started as a new one, so join `MirrorDash-Setup` and set it up again (section 1), then restore the newest backup in the *Backup* tab: it brings back your settings, modules and passwords. A password-protected one asks for its password; if you've forgotten it, restore the automatic one. If this happens again, the SD card is wearing out: flash a new one and restore a downloaded backup. For a problem that keeps coming back, turn on *Settings → Developer → Developer logging* (it wears the SD card a little, so it turns itself off after 7 days).
*   **"The screen crashed several times" on the mirror, or a red banner on the Dashboard:** the mirror's page kept crashing, so it paused modules, one more for each crash: first the one you changed last, then those in Background and Foreground and video, at last everything but the clock. It's usually a module asking for more graphics memory than the Raspberry Pi has. Lower its settings or update it, then press **Show them again** on the Dashboard (saving a paused module's settings brings that one back).
*   **If an update doesn't start**, the mirror goes back to the version before by itself and shows *Update Undone*. If even that fails, it starts in *Safe Mode* with the version that came with the system, without your modules: use **Reinstall MirrorDash** in the admin page's banner to install it again; your modules come back with it. Either way, the log that shows why is under *Logs → Saved logs*.

### When the Wi-Fi goes away

*   **The internet is down, the router is on:** nothing happens; the modules show their last data until it's back.
*   **The router is off for a while** (a power cut, a restart): the mirror joins again by itself when it's back. If the mirror started first and put up `MirrorDash-Setup`, it tries your Wi-Fi again every few minutes and goes back to it.
*   **Your Wi-Fi is gone for good** (a new router or password): within a few minutes the mirror starts `MirrorDash-Setup`; set it up as in [1](#1-first-start-wi-fi-setup).

<details>
<summary>The Wi-Fi chip hangs (Pi 3)</summary>

**The Wi-Fi chip doesn't start** (now and then on a Pi 3): within a few minutes the mirror starts it again by itself, and if that doesn't help and it has no network at all, it restarts (at most once an hour). The log is kept under *Logs → Saved logs*.

**The Wi-Fi is connected but nothing gets through** (it happens with the Pi 3's Wi-Fi now and then): within about 6 minutes the mirror notices, joins the Wi-Fi again and keeps the log under *Logs → Saved logs*. When it's the chip that hangs (a Pi 3 can, during a long download like an OS update), the mirror starts the chip again instead, and if that doesn't help after two more tries a few minutes apart, it restarts (at most once an hour).

</details>

### Forgot the password?

Tap **Forgot password?** on the login page, enter the recovery code and choose a new password. The code then stops working, and you get a new one to save.

#### Lost the recovery code too?

Then you need the mirror's SD card. Your settings stay; only the admin password is removed, and the admin page asks for a new one. Choose it right away: until then, anyone on your Wi-Fi could choose it.

Shut the mirror down (*Power → Shut down*) and put its SD card in a Linux computer. Windows and macOS can't read the settings partition (ext4) without an extra tool. On the partition named `mirrordash-data`, remove the `"admin_auth"` entry from `mirrordash/data/data/config.json`, for example:

```bash
sudo python3 -c "import json, sys; p = sys.argv[1]; c = json.load(open(p)); c.pop('admin_auth', None); json.dump(c, open(p, 'w'), indent=2)" /media/$USER/mirrordash-data/mirrordash/data/data/config.json
```

Then put the card back and start the mirror.

### Starting over

To give the mirror away or start over, use *Reset mirror* at the bottom of the Settings tab. Download a backup first if you want to keep anything. A reset also removes a root key file that someone put on the card (see [Root on your own mirror](RELEASING.md#root-on-your-own-mirror)); a card you don't trust should still be flashed anew.

---

## 9. Safety: your home and the SD card

- **The admin page uses plain HTTP**, like most devices at home (printers, routers). On your own Wi-Fi that is fine, but someone who can listen in on that network could see the admin password. Don't use the same password anywhere else, and don't make the mirror reachable from the internet (no port forwarding to it).
- **A module is a small program that runs on the mirror.** Each one runs apart, as a user of its own, in a folder of its own: it can't read MirrorDash's settings or passwords, another module's settings or keys (like the Home Assistant token), or change another module's code, and it reaches your home network only at the address you type in its settings. A module can still send what it reads to the internet, so install ones that aren't marked **Official** only from people you trust, and read their README first.
- **MQTT is only as closed as your broker.** Home Assistant can only look at the mirror until you allow more on the MQTT card, and it can never change settings, install anything or restart it (see [MQTT](#mqtt)).
- **A guest network is the safest place** for the mirror if your router has one: the mirror only needs the internet, and then a module can't reach your computers.

### How the SD card is protected

<details>
<summary>How it works</summary>

The system part of the SD card is read-only: everything written there during use is gone at the next start, so the system can't wear out or slowly break. There are two copies of it: a system update is written to the one that isn't running, and the mirror keeps the old one until the new one has started properly. Your settings, modules and Wi-Fi are kept on a separate storage partition. That is the part a sudden power cut can damage, which is why you should use **Shut down** before unplugging. Every file there is written so a power cut leaves the old or the new version, and the partition is checked and repaired at each start. What no mirror survives is a card that dies or that loses blocks in its system part: then the card has to be flashed again, so keep a downloaded backup. The system log stays in memory, so nothing is written to the card all day; only a failed update leaves a log behind, unless *Developer logging* is on.

</details>
