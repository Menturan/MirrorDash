# Releasing MirrorDash

There are two kinds of releases:

| | App | OS image |
| :--- | :--- | :--- |
| **What** | The Python app (`mirrordash` on PyPI): server, mirror page, admin page. | A Raspberry Pi OS SD-card image with MirrorDash set up: system packages, kiosk, Wi-Fi setup, read-only system. |
| **Version** | `vX.Y.Z` (test versions `vX.Y.ZrcN`) | `vX.Y.Z-osN`: the image with app `X.Y.Z` |
| **Reaches mirrors** | **Settings → Updates → Check for updates** in the admin page. Everything is kept. | **Settings → Updates → Check for updates** too (an A/B OS update, everything is kept). Flashing only for a new mirror, or one from before A/B updates. |

Both are made with one script, `scripts/release.py`, and every real release is something you tested first.

## Which release do I need?

| You changed… | Do this |
| :--- | :--- |
| The app (anything in `mirrordash_core/`) | [Release the app](#release-the-app): choose **1**, test it on a mirror, then **2**. |
| The OS (`scripts/configure_image.sh`, `scripts/build_image.sh`, system settings) | [Release an OS image](#release-an-os-image): choose **3**, test it on an SD card, then **4**. |
| Both | First the app (**1** → **2**), then the image (**3** → **4**). |

The SDK (`mirrordash-sdk`) and modules are released from their own repositories: the SDK with its own
`scripts/release.py`, modules with `mirrordash-sdk release` (see the SDK's [MODULE_GUIDE](https://github.com/Menturan/mirrordash-sdk/blob/master/MODULE_GUIDE.md#11-sharing-your-module)). A module version like `1.10.0rc1` is a GitHub pre-release, offered only to mirrors that switched *Test versions* on for that module.

## Before your first release (once)

1. Install the GitHub CLI (`sudo apt install gh`, or see https://cli.github.com) and log in: `gh auth login`.
2. Set up the development environment in the repository: `uv sync --extra dev --inexact`. The script runs the tests
   with it.
3. Try the script without changing anything: `python3 scripts/release.py --dry-run`. It shows every
   change and command instead of making it.
4. Optional, for faster image downloads: `sudo apt install aria2`. Without it the script downloads by
   itself, a little slower.
5. The key that signs OS updates must be in GitHub as the secret `RAUC_KEY` (`gh secret set RAUC_KEY < key.pem`).
   Mirrors install only OS updates signed with it; its certificate is `scripts/rauc/cert.pem`. Keep the
   key safe outside the repository (a password manager): without it no more OS updates can be made for
   the mirrors that are out there, and they would have to be reflashed with a new certificate.

Publishing to PyPI needs no password: GitHub Actions does it (trusted publishing, already set up).

## Release the app

**1. Make a test version.** Run the script and choose **1**:

```
$ python3 scripts/release.py
What do you want to do?
  1. Test version of the app (only test mirrors get it)
  2. Release the app for everyone
  3. Test version of the OS (only test mirrors get it)
  4. Release the tested OS for everyone
Choice: 1

Current version: 0.4.0. Test version:
  1. 0.4.1rc1
  2. 0.5.0rc1
  3. 1.0.0rc1
  4. Other version
Choice: 2
  Running the tests...

This sets the version to 0.5.0rc1, pushes to master and publishes v0.5.0rc1 on GitHub and PyPI as a test version (only mirrors with Test versions on get it).
Go ahead? [y/N] y
```

Pick `X.Y.Z+1` (`0.4.1rc1`) for fixes and `X.Y+1.0` (`0.5.0rc1`) for new features. Before it changes
anything, the script checks that you're on `master`, that it's committed and the same as GitHub, and
that the tests pass. Then it pushes, publishes, and waits for GitHub Actions to put the version on PyPI
(a few minutes). It ends with `v0.5.0rc1 is on PyPI.`

**2. Test it.** On your test mirror's admin page: **Settings → Updates → Test versions** on, then **Check for
updates**, and install. Only mirrors with Test versions on are offered it. If something is wrong, fix it
on master and choose **1** again: it suggests the next test version (`0.5.0rc2`).

With the test version installed, run the [stress test](#stress-test-a-test-version) too.

**3. Release it for everyone.** Run the script again and choose **2**. It suggests the version without
`rc` (`0.5.0`), moves the `[Unreleased]` entries in `CHANGELOG.md` into a `[0.5.0]` section (the
`### OS image` part stays for the next image), and publishes it with that section as release notes.
Every mirror is now offered the update.

## Release an OS image

The image contains the app version on master, so release the app first if it changed.

**1. Publish a test version.** Run the script and choose **3**. GitHub Actions runs the tests, builds the
image and the signed update bundle (about 8 minutes) and publishes both as the test version
`vX.Y.Z-osN`: a pre-release on GitHub. Mirrors with *Test versions* on are offered it under
**Settings → Updates → Check for updates**, as a system update, just like a test version of the app; nothing has
to be copied to a mirror by hand. At the end the script asks whether to download the image as well, to
flash a card: only the image and its checksum, from the release (over 16 connections at once, with `aria2c` if it's installed), into
`build_workspace/test-image/<run>/`).
The build also gives `mirrordash-os-vX.Y.Z.packages.txt`, the version of every apt and Python package in
the image (on a mirror: `/usr/share/mirrordash/packages.txt`), attached to the release. To see what
changed between two releases: `gh release download <tag> -p '*.packages.txt'` for each, then `diff`.

**2. Test it.** Flash the downloaded image with Raspberry Pi Imager and go through this checklist:

1. **Boot**: the MirrorDash start screen shows, no system messages or login prompt, no mouse cursor.
2. **Wi-Fi setup**: with no network, the `MirrorDash-Setup` hotspot appears within about a minute and
   the mirror shows its password and a QR code. Scanning the code joins the phone, which opens the setup
   page (otherwise go to `http://mirrordash.setup/wifi-setup`). First try a wrong Wi-Fi password:
   `MirrorDash-Setup` comes back within a minute, with the same password. Then the right one: the mirror
   connects and shows its clock without restarting. Restart it with no network: the same hotspot
   password is shown.
3. **Mirror**: the page loads, the "Loading" placeholders turn into modules, the clock ticks.
4. **Admin**: `http://mirrordash.local/admin` asks for a password to be set, then opens.
5. **Hardware tab**: moving *Brightness* dims the screen (on an HDMI monitor with DDC/CI;
   otherwise the tab says the screen can't take it). With two buttons connected, each one does what
   its own settings say.
6. **System update** (when the OS changed): on a mirror running the previous OS release, turn on
   **Settings → Developer → Developer logging** (a failure then leaves its whole log behind) and *Settings → Updates → Test
   versions*, then **Check for updates → Install system update**. The mirror comes back with everything
   kept, and `rauc status` shows the other slot booted and good.
7. **Root key** (when `sshd` or `update-p1` changed): with `mirrordash-root-key.pub` on p1 (see
   [Root on your own mirror](#root-on-your-own-mirror)) and SSH on, `ssh -i <key> root@mirrordash.local`
   logs in; without the file it is refused; and `pi`'s password login still works. After a system
   update the file is still on p1.

Steps 1–5 need a freshly flashed card (the download at the end of step 1); for a change that only
reaches mirrors as a system update, step 6 is the test.

With the test image running, also run the [stress test](#stress-test-a-test-version).

**3. Release that same test version.** Run the script and choose **4**. The pre-release you tested
becomes the release `vX.Y.Z-osN` for every mirror: the same image and bundle, nothing rebuilt or
uploaded again. If master changed since the build, it lists what the image doesn't contain and asks
before going on. Only the `### OS image` entries under `[Unreleased]` move to the image's section; app
entries stay for the next app release (they aren't in the image's app version).

**If the test version isn't good:** delete the pre-release but keep its tag (`gh release delete
vX.Y.Z-osN`), fix it, and choose **3** again: the kept tag makes the next test version take the next
number, so a number mirrors may have seen is never used for something else.

## Writing the CHANGELOG

`CHANGELOG.md` is for mirror owners, not developers. Add an entry under `## [Unreleased]` in the same
commit as any change a user would notice, in plain language: what changed for them, not how.

- Use `### Added`, `### Changed` and `### Fixed`.
- Put changes that only reach users through a new SD card image under `### OS image`.
- Leave out internal work (refactors, tests, docs, CI).

The script refuses to release when there is nothing under `[Unreleased]`. To see what changed since the
last release: `git log --oneline vX.Y.Z..HEAD`.

## Updating mirrors

**App** (keeps everything): **Settings → Updates → Check for updates** in the admin page. The new version is
installed next to the old one and the mirror restarts. If the new version crashes before it has run for a
minute, the mirror goes back to the old one by itself. Over SSH, as a fallback:

```bash
sudo -u pi HOME=/home/pi /home/pi/.local/bin/uv pip install --python /storage/mirrordash/venv --upgrade mirrordash
sudo reboot
```

**OS** (keeps everything): **Check for updates** offers an OS update when a newer bundle is
released. The mirror downloads it, installs it next to the running system, and restarts into it on trial;
if the network or the app doesn't come up, it goes back to the old system by itself and the admin page
says so.

**OS image** (erases the card; for mirrors from before A/B OS updates):

1. **Backup → Create backup** in the admin page with *Protect with a password* on, and download the
   `.mirror` file. With the password it also holds the admin password and the Wi-Fi networks.
2. Flash the new image.
3. Set the mirror up from that backup ([USER_GUIDE.md](USER_GUIDE.md#1-first-start-wi-fi-setup), *Set up a new card from a backup*).

## Root on your own mirror

For debugging (an environment variable on the screen service, `debugfs`, stopping a service). A developer feature, off until the file exists; why it is built this way: ARCHITECTURE #60.

1. `ssh-keygen -t ed25519 -f ~/.ssh/mirrordash_debug`
2. Power the mirror off, put the card in a computer and copy `~/.ssh/mirrordash_debug.pub` to the first partition (AUTOBOOT) as `mirrordash-root-key.pub`. Several people: one public key per line.
3. Boot, turn SSH on in the admin page, then `ssh -i ~/.ssh/mirrordash_debug root@mirrordash.local`.

What root changes in system files is gone at the next reboot (the root is read-only). A factory reset removes the file. A card from someone you don't trust should be flashed anew anyway.

---

## Stress test a test version

On the computer you release from, with [root on your test mirror](#root-on-your-own-mirror):

```bash
python3 scripts/stress_mirror.py                                    # --host mirrordash.local, --cycles 10
python3 scripts/stress_mirror.py --only screen --cycles 30          # one scenario, longer
```

It turns the screen off and on, then reloads the mirror's page, 10 times each, and looks for memory or open files
that keep growing, clearly more memory than the version tested before it, a restarted service, a slower wake and an
unhealthy app. It takes about 10 minutes, and leaves the screen on or off as it found it. Keep away from the mirror meanwhile if presence wakes its screen. The result
is saved in `build_workspace/stress/`, and choices **2** and **4** say whether the version you release passed;
they warn, they never stop you.

One leak is known and only mentioned: WebKit keeps about one more file open each time the screen goes off and on
(MEASUREMENTS.md, *The stress test*).

It only finds what it repeats: nothing that needs days, module updates, settings changes, video or a lost network.

---

## Reference

### How it fits together

Everything is committed straight to `master`: there are no branches or pull requests of our own. GitHub Actions runs the tests on every push. The only pull requests are Dependabot's weekly ones for the GitHub Actions the workflows use (`.github/dependabot.yml`): read the notes, merge.

```mermaid
flowchart LR
    subgraph you["You run"]
        direction TB
        push["git push<br/>to master"]
        r12["release.py<br/><b>1</b> test · <b>2</b> real"]
        r3["release.py <b>3</b><br/>OS test version"]
        r4["release.py <b>4</b><br/>OS release"]
    end
    subgraph github["GitHub Actions"]
        direction TB
        tests["<b>Tests</b>"]
        publish["tag vX.Y.Z / vX.Y.ZrcN + release<br/>→ <b>Publish to PyPI</b><br/>Tests → build → publish"]
        build["<b>Build OS Image</b><br/>Tests → build, about 8 min<br/>→ pre-release vX.Y.Z-osN"]
        promote["the same pre-release becomes<br/>the vX.Y.Z-osN release<br/><i>nothing is rebuilt</i>"]
    end
    subgraph mirrors["The mirrors"]
        direction TB
        app["update the app<br/><i>a test version: only those with Test versions on</i>"]
        testos["test mirrors install it<br/>or you flash the image"]
        allos["every mirror is offered<br/>the system update"]
    end
    push --> tests
    r12 --> publish --> app
    r3 --> build --> testos
    r4 --> promote --> allos
    build -.-> promote

    classDef side fill:#f6f8fa,stroke:#57606a,color:#1f2328
    classDef core fill:#ddf4ff,stroke:#0969da,color:#1f2328
    classDef mod fill:#fff8c5,stroke:#9a6700,color:#1f2328
    class push,r12,r3,r4 side
    class tests,publish,build,promote core
    class app,testos,allos mod
    style you fill:none,stroke:#57606a
    style github fill:none,stroke:#0969da
    style mirrors fill:none,stroke:#9a6700
```

| Workflow (`.github/workflows/`) | Started by | What it does | Result |
| :--- | :--- | :--- | :--- |
| `test.yml` (*Tests*) | Every push to `master`; the *Tests* job is also called by the two below. | `uv sync --frozen`, `pytest`, `ruff check`, a syntax and `shellcheck` check of `scripts/*.sh` and of the scripts the image installs, and `actionlint` on the workflows. Two more jobs on an ARM runner: `scripts/sandbox-check` (the module sandbox under systemd) and `scripts/storage-check`. | Green or red in the Actions tab. |
| `publish.yml` (*Publish to PyPI*) | A published GitHub release whose tag starts with `v` and has no `-os`. | Tests, checks the tag is `v` + the `pyproject.toml` version, builds, then publishes from a separate job. | `mirrordash` on PyPI. |
| `build-os-image.yml` (*Build OS Image*) | `release.py` option 3 (or *Run workflow* in the Actions tab). | Tests, then `scripts/build_image.sh` on an ARM runner (about 8 min), and with a tag (option 3 gives one) the result becomes that test version, a pre-release. One build at a time. | Artifact `mirrordash-os-image`: `.img.xz` + `.sha256` + the signed `.raucb` update bundle. |
| `check-security.yml` (*Check security*) | Every Tuesday (or *Run workflow*). | Four checks, all run: the newest `Menturan/mirrordash-wpe` release against the WPE WebKit in the newest OS build (test versions too); that build's Debian packages against Debian's security tracker (`scripts/security_check/debian.py`); `uv.lock` with `pip-audit`; `matter/package-lock.json` with `npm audit`. | Red when something is waiting: a WPE release or a Debian fix no OS build carries (option 3, try it on a test mirror, option 4), or a vulnerable Python/npm dependency (update the lock, release the app). Nothing is broken: the run's summary lists what and what to do. Raspberry Pi's own packages (kernel, firmware) are only listed, never red. |

The only secret in GitHub is `RAUC_KEY`, which signs the OS update bundle. PyPI trusts the `publish` job in the `pypi` environment (trusted
publishing, OIDC); renaming `publish.yml` or the environment breaks that until it is changed on pypi.org
too.

### What is pinned, and how to bump it

Every build takes every patch and security fix; a new minor only where the project is stable enough
for it. Not pinned: the apt packages (Debian's stable release: the build upgrades all of them, so
security fixes come with every build), WPE WebKit (the newest Menturan/mirrordash-wpe release, smoke
tested before it is released), the clock module (its newest release) and the app's dependencies (`>=`
in `pyproject.toml`; `uv.lock` takes the newest at each test version, which the tests and a test
version check). Series, with their patches coming by themselves: Python (3.14.x; mirrors upgrade the
patch with every app update) and uv (`UV_SERIES` in `scripts/configure_image.sh`; 0.x, where a minor can
break). What is pinned below is bumped on purpose, with a test image (option 3) afterwards. The image's
`*.packages.txt` shows what each build got.

| What | Where | Next value |
| :--- | :--- | :--- |
| Raspberry Pi OS base image and its SHA-256 | `TARGET_URL`, `TARGET_SHA256` in `scripts/build_image.sh` | `curl -sLI -o /dev/null -w '%{url_effective}' https://downloads.raspberrypi.org/raspios_lite_arm64_latest`; the checksum is that URL + `.sha256`. |
| uv series in the image | `UV_SERIES` in `scripts/configure_image.sh` | The next minor (`0.14`), after reading its breaking changes. The build takes the newest patch of it. |
| Python dependencies (app and image) | `uv.lock` | Option 1 (test version) runs `uv lock --upgrade` before the tests and commits it, so it takes the newest (`pyproject.toml` only sets floors). The image installs these exact versions. |
| Python of `base_venv` (Safe mode) | `--python 3.14` in `scripts/configure_image.sh` | Mirrors keep their own Python on `/storage` (ARCHITECTURE #16), so this only changes Safe mode. |
| Python the app needs | `requires-python` in `pyproject.toml`, and `.python-version` (what the tests and CI run, so the same as the mirrors) | Raising the minor makes every mirror install that Python with the update and try each module with it first (ARCHITECTURE #16). Bump both together; try it on a test version first. |
| Actions from outside GitHub | Commit SHA after `uses:`, version in the comment | Dependabot opens the pull request (`.github/dependabot.yml`); by hand: `git ls-remote --tags https://github.com/<owner>/<action>.git`, take the commit of the newest tag. GitHub's own `actions/*` use version tags. |

### Bumping the Raspberry Pi OS base image

A new Pi OS reaches mirrors as an OS update, so a mistake here reaches every mirror. The build stops by
itself when something it depends on is missing or renamed:

- the boot files (`kernel8.img`, `initramfs8`, `kernel_2712.img`, `initramfs_2712`, and the Pi 3
  firmware `bootcode.bin`, `start.elf`, `fixup.dat` that also goes on p1)
- overlayroot, squashfs and the boot theme inside both initramfs files
- the Wi-Fi country in `cmdline.txt`, and `ddcutil`
- Pi OS's `rpi-resize.service`, `userconfig.service` and `rpi-swap`, which the setup turns off or configures
- a root too big for its slot (1.5 GiB)

What only a Pi can show: flash the test image on a card and go through the checklist above. On a
Pi 3, also renew p1 by hand (`sudo /usr/local/lib/mirrordash/update-p1 --force`), restart, and check
that it starts and that `sudo reboot "0 tryboot"` still boots the other slot once (a trial started by
hand is never kept: the next restart is back on the slot that boots). Then, on
a mirror running the previous release, install the new bundle (checklist step 6) and check that it
comes back with everything kept. If a trial boot fails, the mirror goes back by itself and its log is
under **Logs → Saved logs**.

### When something fails

- **The script stopped**: read its last line, `Stopped: …`. It says what's wrong and what to do (for
  example "switch to master first", "the tests failed"). If it stopped before asking `Go ahead?`,
  nothing was changed; fix it and run the script again.
- **Tests are red after a push**: open the run in the Actions tab (or `gh run view --log-failed`), fix
  it on `master`, push. Nothing reaches mirrors from a push alone.
- **Publish to PyPI failed**: the tag and the GitHub release already exist, but PyPI doesn't have the
  version. Fix the cause and use *Re-run jobs* on that run; don't make a new tag. If the code itself was
  wrong, release the next version instead.
- **Build OS Image failed**: usually the runner or a download. Choose 3 again. A *checksum* error means
  the base image download was broken or changed; it is deleted, so another try downloads it again.
