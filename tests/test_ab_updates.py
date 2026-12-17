"""A/B OS updates: the bootloader backend RAUC calls (rauc-bootloader, scripts/image/rootfs/usr/local/lib/mirrordash/) and the
admin page's choice of update bundle. The backend runs here against fake files instead of the Pi's
autoboot.txt and device tree; what the real firmware does was tested on a Pi 3B (tryboot spike)."""
import os
import re
import subprocess
from pathlib import Path

import pytest
from test_configure_image import SETUP, unit

from mirrordash_core import host
from mirrordash_core.features.updates import service

BACKEND = unit("/usr/local/lib/mirrordash/rauc-bootloader")
AUTOBOOT = "[all]\ntryboot_a_b=1\nboot_partition=2\n[tryboot]\nboot_partition=3\n"
GPIO = ("# --- MirrorDash GPIO (managed by the admin page) ---\n[all]\n"
        "dtoverlay=gpio-key,gpio=17\n# --- end MirrorDash GPIO ---\n")
GPIO_END = "# --- end MirrorDash GPIO ---\n"
# The same block at its fixed size (empty lines before its end), as a new slot gets it
GPIO_PADDED = GPIO[:-len(GPIO_END)] + "\n" * (2048 - len(GPIO)) + GPIO_END


@pytest.fixture
def pi(tmp_path):
    """A fake mirror running slot A (boot partition 2), not on trial; returns run(*args)."""
    script = tmp_path / "rauc-bootloader"
    script.write_text(BACKEND)
    (tmp_path / "autoboot.txt").write_text(AUTOBOOT)
    dt = tmp_path / "dt"
    dt.mkdir()
    current = tmp_path / "current-boot"
    current.mkdir()
    (current / "cmdline.txt").write_text("console=tty3 root=PARTUUID=27b94958-05 rootfstype=squashfs "
                                         "cfg80211.ieee80211_regdom=SE quiet\n")
    (current / "config.txt").write_text("[all]\ndisable_splash=1\n" + GPIO)
    env = {**os.environ, "MIRRORDASH_AUTOBOOT": str(tmp_path / "autoboot.txt"), "MIRRORDASH_BOOTLOADER_DT": str(dt),
           "MIRRORDASH_CURRENT_BOOT": str(current), "MIRRORDASH_VCMAILBOX": "false",  # a tryboot call would fail
           "MIRRORDASH_RAUC_STATUS": str(tmp_path / "central.raucs")}

    def run(*args, partition=2, tryboot=0):
        (dt / "partition").write_bytes(partition.to_bytes(4, "big"))
        (dt / "tryboot").write_bytes(tryboot.to_bytes(4, "big"))
        return subprocess.run(["bash", str(script), *args], env=env, capture_output=True, text=True)

    run.autoboot = tmp_path / "autoboot.txt"
    run.tmp = tmp_path
    return run


def test_which_slot_boots_and_runs(pi):
    assert pi("get-primary").stdout == "A\n"
    assert pi("get-current", partition=3).stdout == "B\n"
    assert pi("get-state", "B").stdout == "good\n"


def test_only_the_trial_of_the_slot_activated_last_is_kept(pi):
    """mark-good runs on the trial boot of the slot RAUC activated last (its own central.raucs), not on
    a trial started by hand, which would keep an older slot."""
    status = pi.tmp / "central.raucs"
    def raucs(**slots):
        status.write_text("".join(f"[slot.rootfs.{n}]\nstatus=ok\nactivated.timestamp={t}\n\n[slot.boot.{n}]\nstatus=ok\n\n"
                                  for n, t in slots.items()))
    assert pi("is-update-trial", partition=3, tryboot=1).returncode == 1  # no record at all
    raucs(**{"1": "2026-10-18T22:56:32Z"})  # B installed and activated; A came with the card
    assert pi("is-update-trial", partition=3, tryboot=1).returncode == 0
    assert pi("is-update-trial", partition=2, tryboot=1).returncode == 1  # A tried by hand: never activated
    raucs(**{"0": "2026-10-19T10:00:00Z", "1": "2026-10-18T22:56:32Z"})  # later A was installed
    assert pi("is-update-trial", partition=2, tryboot=1).returncode == 0
    assert pi("is-update-trial", partition=3, tryboot=1).returncode == 1  # B is the older one now
    assert pi("is-update-trial", partition=2).returncode == 1  # not a trial boot

def test_a_good_trial_boot_becomes_the_normal_one(pi):
    """mark-good on slot B while it runs on trial swaps the partitions in autoboot.txt."""
    assert pi("set-state", "B", "good", partition=3, tryboot=1).returncode == 0
    assert pi.autoboot.read_text() == "[all]\ntryboot_a_b=1\nboot_partition=3\n[tryboot]\nboot_partition=2\n"
    assert pi("get-primary").stdout == "B\n"
    assert not (pi.tmp / "autoboot.txt.tmp").exists()


def test_marking_the_normal_slot_good_changes_nothing(pi):
    assert pi("set-state", "A", "good").returncode == 0
    assert pi.autoboot.read_text() == AUTOBOOT


def test_the_slot_the_mirror_boots_is_never_overwritten(pi):
    """RAUC marks the slot it will write bad first; refusing that for the primary slot stops an
    install during an unfinished trial boot, which would leave nothing bootable if cut short."""
    refused = pi("set-state", "A", "bad", partition=3, tryboot=1)
    assert refused.returncode != 0 and "finish the trial boot" in refused.stderr
    assert pi("set-state", "B", "bad").returncode == 0


def test_set_primary_on_the_normal_slot_does_nothing(pi):
    """No tryboot call (it would fail here: MIRRORDASH_VCMAILBOX=false)."""
    assert pi("set-primary", "A").returncode == 0


def test_a_new_boot_partition_gets_this_mirrors_root_and_settings(pi):
    """The bundle's boot partition is built for slot A on no particular card: it gets its own root
    on this card, and the Wi-Fi country and GPIO block of the running slot."""
    new = pi.tmp / "new-boot"
    new.mkdir()
    (new / "cmdline.txt").write_text("console=tty3 root=PARTUUID=aaaaaaaa-05 rootfstype=squashfs "
                                     "cfg80211.ieee80211_regdom=US quiet\n")
    (new / "config.txt").write_text("[all]\ndisable_splash=1\ndtoverlay=vc4-kms-v3d\n")
    assert pi("prepare-boot", str(new), "6").returncode == 0
    assert (new / "cmdline.txt").read_text() == ("console=tty3 root=PARTUUID=27b94958-06 rootfstype=squashfs "
                                                 "cfg80211.ieee80211_regdom=SE quiet\n")
    assert (new / "config.txt").read_text() == "[all]\ndisable_splash=1\ndtoverlay=vc4-kms-v3d\n" + GPIO_PADDED
    # Run again (an old block in the new partition is replaced, not doubled)
    assert pi("prepare-boot", str(new), "6").returncode == 0
    assert (new / "config.txt").read_text() == "[all]\ndisable_splash=1\ndtoverlay=vc4-kms-v3d\n" + GPIO_PADDED
    # A running slot without a block (a card from before) leaves the new one's own: the empty one of fixed
    # size its image ships, which mirrordash-gpio-overlays then writes over in place
    shipped = "[all]\ndisable_splash=1\n" + GPIO.replace("\n# --- end", "\n" + "\n" * 50 + "# --- end")
    (new / "config.txt").write_text(shipped)
    (pi.tmp / "current-boot" / "config.txt").write_text("[all]\ndisable_splash=1\n")
    assert pi("prepare-boot", str(new), "6").returncode == 0
    assert (new / "config.txt").read_text() == shipped


def test_gpio_markers_match_the_gpio_helper():
    helper = unit("/usr/local/bin/mirrordash-gpio-overlays")
    for marker in ("# --- MirrorDash GPIO (managed by the admin page) ---", "# --- end MirrorDash GPIO ---"):
        assert marker in helper and marker in BACKEND
    assert "\nBLOCK_SIZE=2048\n" in helper and "\nGPIO_BLOCK_SIZE=2048 " in BACKEND  # one fixed size in both


def test_a_failed_trial_boot_restarts_into_the_old_slot():
    """mirrordash-mark-good: only on a trial boot; network, then the app, then mark-good. When any
    of them fails, the trial boot's log is saved and the mirror restarts (into the old slot)."""
    mark_good = unit("/etc/systemd/system/mirrordash-mark-good.service")
    assert "ExecCondition=/usr/local/lib/mirrordash/rauc-bootloader is-update-trial" in mark_good
    assert "OnFailure=mirrordash-save-trial-log.service" in mark_good
    save = unit("/etc/systemd/system/mirrordash-save-trial-log.service")
    assert "FailureAction=reboot" in save
    assert [line for line in save.splitlines() if line.startswith("ExecStart=")] == [
        "ExecStart=-/usr/local/lib/mirrordash/save-log os-trial -b", "ExecStart=/usr/bin/systemctl reboot"]
    starts = [line for line in mark_good.splitlines() if line.startswith("ExecStart=")]
    assert [s.split()[0] for s in starts] == ["ExecStart=/usr/bin/curl", "ExecStart=/usr/bin/curl",
                                              "ExecStart=/usr/bin/rauc", "ExecStart=-/bin/sh"]
    # The app as itself and the screen's page, not just any answer (test_the_trial_start_asks_for_more_than_an_answer)
    assert starts[1].endswith(" http://localhost:8000/health?trial=1") and " -f" in starts[1]
    # The internet, not nm-online: that counts the setup hotspot as online, and an OS whose Wi-Fi
    # can't join the home network would be kept and could never be updated again
    assert starts[0].endswith(" https://github.com") and "nm-online" not in mark_good
    # It waits until the Wi-Fi watch's first round, which restarts a Wi-Fi chip that didn't start, has
    # ended: a Pi 3's chip after the update's download, which would otherwise roll every try back
    timer, watch = unit("/etc/systemd/system/mirrordash-wifi-watch.timer"), unit("/etc/systemd/system/mirrordash-wifi-watch.service")
    first_round_ends = int(re.search(r"OnBootSec=(\d+)min", timer)[1]) * 60 + int(re.search(r"TimeoutStartSec=(\d+)", watch)[1])
    assert int(re.search(r"--retry-max-time (\d+)", starts[0])[1]) > first_round_ends
    # Renewing p1 comes last, after mark-good, and can't fail the unit (the "-")
    assert "/usr/local/lib/mirrordash/update-p1 || /usr/local/lib/mirrordash/save-log p1-update" in starts[-1]


def bundle(name, size=800_000_000):
    return {"name": name, "browser_download_url": f"https://example.com/{name}", "size": size}


RELEASES = [
    {"tag_name": "v0.7.1rc1", "prerelease": True, "assets": [bundle("mirrordash-os-v0.7.1rc1-20261201-0900.raucb")]},
    {"tag_name": "v0.7.0-os1", "prerelease": False, "assets": [bundle("mirrordash-os-v0.7.0.img.xz"),
                                                               bundle("mirrordash-os-v0.7.0-20261101-1200.raucb")]},
    {"tag_name": "v0.6.9", "prerelease": False, "assets": []},
    {"tag_name": "v0.8.0", "draft": True, "assets": [bundle("mirrordash-os-v0.8.0-20270101-0000.raucb")]},
]


def test_the_newest_bundle_is_offered():
    assert service.newest_os_bundle(RELEASES, prerelease=False)["build"] == "20261101-1200"
    assert service.newest_os_bundle(RELEASES, prerelease=True)["tag"] == "v0.7.1rc1"
    assert service.newest_os_bundle([], prerelease=True) is None


def test_failed_os_update_is_reported_once(tmp_path, monkeypatch):
    pending = tmp_path / "pending"
    monkeypatch.setattr(service, "OS_PENDING_FILE", pending)
    monkeypatch.setattr(service, "TRYBOOT_FLAG", tmp_path / "tryboot")
    # Back on the old build: reported, then forgotten
    pending.write_text("20261101-1200")
    assert service.failed_os_update("20261001-0800") == "20261101-1200"
    assert service.failed_os_update("20261001-0800") is None
    # On the new build, still on trial: nothing decided yet
    pending.write_text("20261101-1200")
    (tmp_path / "tryboot").write_bytes((1).to_bytes(4, "big"))
    assert service.failed_os_update("20261101-1200") is None and pending.exists()
    # On the new build after the trial: it stuck
    (tmp_path / "tryboot").write_bytes((0).to_bytes(4, "big"))
    assert service.failed_os_update("20261101-1200") is None and not pending.exists()


def test_no_os_updates_without_an_ab_image(tmp_path, monkeypatch):
    import asyncio
    monkeypatch.setattr(host, "OS_BUILD_FILE", tmp_path / "missing")
    assert asyncio.run(service.check_os_update()) == {"supported": False}


# --- Logs saved when an update fails (save-log, features/logs/saved.py) ---

@pytest.fixture
def save_log(tmp_path):
    """Runs the real save-log with a fake journalctl; returns (run, log_dir)."""
    script = tmp_path / "save-log"
    script.write_text(unit("/usr/local/lib/mirrordash/save-log"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "journalctl").write_text('#!/bin/sh\necho "journal $*"\n')
    (bin_dir / "journalctl").chmod(0o755)
    log_dir = tmp_path / "logs"
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "MIRRORDASH_LOG_DIR": str(log_dir)}

    def run(*args):
        return subprocess.run(["bash", str(script), *args], env=env, capture_output=True, text=True)
    return run, log_dir


def test_a_saved_log_holds_the_journal(save_log):
    run, log_dir = save_log
    result = run("os-trial", "-b")
    assert result.returncode == 0
    saved = Path(result.stdout.strip())
    assert saved.parent == log_dir and saved.name.startswith("os-trial-") and saved.suffix == ".log"
    assert saved.read_text() == "journal --no-pager --utc -o short-iso -b\n"
    assert not list(log_dir.glob("*.part"))


def test_only_the_newest_five_saved_logs_are_kept(save_log):
    run, log_dir = save_log
    log_dir.mkdir()
    for i in range(6):
        old = log_dir / f"app-rollback-2026010{i}-000000.log"
        old.write_text("old")
        os.utime(old, (1_000_000 + i, 1_000_000 + i))
    run("os-install", "-u", "rauc")
    names = sorted(p.name for p in log_dir.glob("*.log"))
    assert len(names) == 5
    assert "app-rollback-20260100-000000.log" not in names and "app-rollback-20260101-000000.log" not in names
    assert any(n.startswith("os-install-") for n in names)


def test_save_log_refuses_odd_names(save_log):
    run, log_dir = save_log
    assert run("../etc").returncode == 2
    assert not log_dir.exists()


def test_saved_logs_in_the_admin_page(tmp_path, monkeypatch):
    """Listed newest first, downloaded and deleted by name; nothing outside the folder is reachable."""
    from fastapi import HTTPException

    from mirrordash_core.features.logs import saved
    monkeypatch.setattr(saved, "SAVED_LOG_DIR", tmp_path)
    (tmp_path / "os-trial-20261018-1200.log").write_text("a")
    (tmp_path / "app-rollback-20261019-1200.log").write_text("b")
    os.utime(tmp_path / "os-trial-20261018-1200.log", (1_000_000, 1_000_000))
    (tmp_path.parent / "secret.log").write_text("not yours")

    logs = saved.saved_logs()
    assert [log["filename"] for log in logs] == ["app-rollback-20261019-1200.log", "os-trial-20261018-1200.log"]
    assert logs[1]["kind"].startswith("OS update")
    with pytest.raises(HTTPException):
        saved.saved_log_file("../secret.log")
    saved.delete_saved_logs("os-trial-20261018-1200.log")
    assert [log["filename"] for log in saved.saved_logs()] == ["app-rollback-20261019-1200.log"]
    saved.delete_saved_logs()
    assert saved.saved_logs() == [] and (tmp_path.parent / "secret.log").exists()


# --- Renewing p1 (update-p1) ---

@pytest.fixture
def p1(tmp_path):
    """The real update-p1 with fake disk tools: p1 starts where p1.start says; returns run(*args) -> (rc, calls)."""
    script = tmp_path / "update-p1"
    script.write_text(unit("/usr/local/lib/mirrordash/update-p1"))
    firmware, autoboot, new = tmp_path / "firmware", tmp_path / "autoboot", tmp_path / "new"
    for d in (firmware, autoboot):
        d.mkdir()
        for name in ("bootcode.bin", "start.elf", "fixup.dat"):
            (d / name).write_bytes(b"same " + name.encode())
    (autoboot / "autoboot.txt").write_text(AUTOBOOT.replace("boot_partition=2\n[tryboot]", "boot_partition=3\n[tryboot]"))
    state, log, bin_dir = tmp_path / "start", tmp_path / "calls.log", tmp_path / "bin"
    state.write_text("8192")
    bin_dir.mkdir()
    fakes = {
        "sfdisk": f"""echo "sfdisk $*" >> {log}
if [ "$1" = --dump ]; then echo "/dev/fake-disk : x"; echo "/dev/fake-diskp1 : start=        $(cat {state}), size=       65536, type=c"; exit 0; fi
read -r line; echo "${{line%%,*}}" > {state}; echo "sfdisk input $line" >> {log}""",
        "losetup": f'echo "losetup $*" >> {log}; [ "$1" = -d ] || echo /dev/loop9',
        "mkfs.vfat": f'echo "mkfs.vfat $*" >> {log}',
        "mount": f'echo "mount $*" >> {log}',
        "umount": f'echo "umount $*" >> {log}',
        "partx": f'echo "partx $*" >> {log}',
        "udevadm": "exit 0",
    }
    for name, text in fakes.items():
        (bin_dir / name).write_text(f"#!/bin/bash\n{text}\n")
        (bin_dir / name).chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "MIRRORDASH_DISK": "/dev/fake-disk",
           "MIRRORDASH_FIRMWARE_DIR": str(firmware), "MIRRORDASH_AUTOBOOT_DIR": str(autoboot),
           "MIRRORDASH_P1_NEW_DIR": str(new)}

    def run(*args):
        result = subprocess.run(["bash", str(script), *args], env=env, capture_output=True, text=True)
        return result.returncode, (log.read_text().splitlines() if log.exists() else [])
    run.firmware, run.autoboot, run.new, run.state, run.bin = firmware, autoboot, new, state, bin_dir
    return run


def test_p1_is_left_alone_when_its_firmware_is_current(p1):
    rc, calls = p1()
    assert rc == 0 and calls == []


def test_newer_firmware_builds_a_new_p1_in_the_other_half_and_switches(p1):
    (p1.firmware / "start.elf").write_bytes(b"newer start.elf")
    rc, calls = p1()
    assert rc == 0
    assert "losetup --find --show --offset 37748736 --sizelimit 33554432 /dev/fake-disk" in calls  # 73728 * 512
    # The new p1 has the new firmware and the autoboot.txt as it was (slot B primary stays primary)
    assert (p1.new / "start.elf").read_bytes() == b"newer start.elf"
    assert (p1.new / "autoboot.txt").read_text() == (p1.autoboot / "autoboot.txt").read_text()
    switch = calls.index("sfdisk input 73728,65536,c")
    assert calls[switch - 2] == f"umount {p1.autoboot}"  # p1 let go of first, then the one MBR write
    assert calls[switch + 1:] == ["partx --delete --nr 1 /dev/fake-disk", "partx --add --nr 1 /dev/fake-disk",
                                  f"mount {p1.autoboot}"]
    assert p1.state.read_text().strip() == "73728"
    # And back to the first half the next time
    rc, calls = p1("--force")
    assert rc == 0 and p1.state.read_text().strip() == "8192"


def test_the_root_key_file_survives_a_p1_renewal_and_none_is_no_error(p1):
    (p1.firmware / "start.elf").write_bytes(b"newer start.elf")
    rc, _ = p1()
    assert rc == 0 and not (p1.new / "mirrordash-root-key.pub").exists()  # none before, none after
    (p1.autoboot / "mirrordash-root-key.pub").write_text("ssh-ed25519 AAAA debug\n")
    rc, _ = p1("--force")
    assert rc == 0 and (p1.new / "mirrordash-root-key.pub").read_text() == "ssh-ed25519 AAAA debug\n"


def test_p1_outside_its_reserved_place_is_never_touched(p1):
    p1.state.write_text("10000")
    rc, calls = p1("--force")
    assert rc == 1 and not any(c.startswith(("losetup", "sfdisk input", "umount")) for c in calls)


def test_a_bad_copy_switches_nothing(p1):
    """The new p1 is checked file by file before the MBR points at it."""
    (p1.firmware / "start.elf").write_bytes(b"newer start.elf")
    (p1.bin / "sync").write_text(f"#!/bin/bash\n[ -f {p1.new}/start.elf ] && echo broken > {p1.new}/start.elf\nexit 0\n")
    (p1.bin / "sync").chmod(0o755)
    rc, calls = p1()
    assert rc == 1 and not any(c.startswith("sfdisk input") for c in calls)
    assert p1.state.read_text().strip() == "8192"
    assert "losetup -d /dev/loop9" in calls  # cleaned up



def test_the_os_update_interface_stays_the_same():
    """Every mirror out there installs OS updates only this way, frozen in its image: its sudo rule,
    RAUC 1.13's bundle format, its compatible string, the certificate in its keyring, the bundle
    name its app looks for. A new app or build that changes one leaves those mirrors unable to install
    the very update that would change it on them: a deadlock only reflashing gets out of. If one
    really has to change, the old way has to keep working too (both in the build, the app accepting
    both) until no mirror has an image from before the change."""
    import hashlib
    from pathlib import Path

    from mirrordash_core.features.updates import service
    root = Path(__file__).parent.parent
    build = (root / "scripts" / "build_image.sh").read_text()
    assert "pi ALL=(ALL) NOPASSWD: /usr/bin/rauc install /storage/mirrordash/os-update.raucb" in unit("/etc/sudoers.d/mirrordash-rauc")
    assert Path("/storage/mirrordash/os-update.raucb") == service.OS_BUNDLE_FILE
    assert "compatible=mirrordash-rpi\n" in unit("/etc/rauc/system.conf") and "compatible=mirrordash-rpi\n" in build
    assert "[bundle]\nformat=verity\n" in build
    assert "[image.rootfs]\nfilename=rootfs.img\n\n[image.boot]\nfilename=boot.vfat\n" in build
    assert "[keyring]\npath=/etc/rauc/ca.cert.pem\n" in unit("/etc/rauc/system.conf")
    assert "cp /opt/MirrorDash/scripts/rauc/cert.pem /etc/rauc/ca.cert.pem" in SETUP
    assert hashlib.sha256((root / "scripts" / "rauc" / "cert.pem").read_bytes()).hexdigest() == \
        "e92e17fba0cf758cca576825f1a92dc3e755163bec394bcd3f2d15b569f1a9f4"
    assert 'BUNDLE="mirrordash-os-v${VERSION}-${OS_BUILD}.raucb"' in build
    assert "OS_BUILD=$(date -u +%Y%m%d-%H%M)" in build
    # The release tag goes from CI's input through sudo into the image, for the admin page
    workflow = (root / ".github" / "workflows" / "build-os-image.yml").read_text()
    assert "OS_TAG: ${{ inputs.tag }}" in workflow and "--preserve-env=RAUC_KEY,OS_TAG" in workflow
    assert f'"$MOUNT_DIR{host.OS_VERSION_FILE}"' in build
    assert service.BUNDLE_NAME.match("mirrordash-os-v0.7.0-os2-20261019-1024.raucb").group(1) == "20261019-1024"
    assert service.RELEASES_URL.startswith("https://api.github.com/repos/Menturan/MirrorDash/releases")


def test_test_versions_skip_a_withdrawn_release(monkeypatch):
    import asyncio
    import io
    import json
    releases = {"0.9.0": [{"requires_python": ">=3.14"}], "0.10.0rc1": [{"requires_python": ">=3.14", "yanked": True}]}
    answer = json.dumps({"info": {"version": "0.9.0"}, "releases": releases}).encode()
    monkeypatch.setattr(service.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(answer))
    monkeypatch.setattr(service, "prerelease_enabled", lambda: True)
    assert asyncio.run(service.check_core_update())["latest_version"] == "0.9.0"


def run_guard(tmp_path, running, bundle_version):
    """The pre-install handler RAUC runs (scripts/image/rootfs/usr/local/lib/mirrordash/rauc-pre-install) with a fake
    build file and logger: (exit code, what it told RAUC, what it logged)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "logger").write_text(f'#!/bin/bash\necho "$*" >> {tmp_path}/logged\n')
    (bin_dir / "logger").chmod(0o755)
    build = tmp_path / "os-build"
    if running is not None:
        build.write_text(running + "\n")
    script = tmp_path / "guard"
    script.write_text(unit("/usr/local/lib/mirrordash/rauc-pre-install"))
    # As RAUC 1.13 runs a handler: the bundle mounted with its manifest, and no RAUC_MF_* (only a bundle's install
    # hooks get those). A version that would pass in RAUC_MF_VERSION must not count.
    mounted = tmp_path / "bundle"
    mounted.mkdir(exist_ok=True)
    if bundle_version is not None:
        (mounted / "manifest.raucm").write_text(f"[update]\ncompatible=mirrordash-rpi\n{bundle_version}\n\n"
                                                "[bundle]\nformat=verity\n\n[image.rootfs]\nversion=0.0.0-29991231-2359\n")
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "MIRRORDASH_OS_BUILD_FILE": str(build),
           "RAUC_BUNDLE_MOUNT_POINT": str(mounted), "RAUC_MF_VERSION": "9.9.9-29991231-2359"}
    done = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True)
    logged = tmp_path / "logged"
    return done.returncode, done.stderr, logged.read_text() if logged.exists() else ""


@pytest.mark.parametrize("running, bundle_version, allowed", [
    ("20261101-1200", "version=0.17.0-20261113-0900", True),   # newer
    ("20261101-1200", "version=0.17.0-20261101-1200", True),   # the same build: a reinstall
    ("20261101-1200", "version=0.17.0-20261101-1201", True),   # a minute later
    ("20261101-1200", "version=0.16.0-20261031-2359", False),  # older
    ("20261101-1200", "version=0.17.0-20261101-1159", False),  # a minute earlier
    ("20261101-1200", "version=0.10.1rc2-20261001-0800", False),  # an old rc
    ("20261001-0800", "version=0.10.1-20261101-1200", True),   # a release after its rc
])
def test_the_install_guard_refuses_only_an_older_os(tmp_path, running, bundle_version, allowed):
    code, error, logged = run_guard(tmp_path, running, bundle_version)
    assert (code == 0) == allowed
    if not allowed:
        assert "Refusing an older OS" in error and "Refusing an older OS" in logged  # logged: the admin page shows it


@pytest.mark.parametrize("running, bundle_version", [
    (None, "version=0.17.0-20261113-0900"),            # no build file: an image from before A/B
    ("garbage", "version=0.17.0-20261113-0900"),       # unreadable stamp
    ("20261101-1200", "version=0.17.0"),               # a bundle version without a stamp
    ("20261101-1200", ""),                             # a manifest without a version
    ("20261101-1200", None),                           # no manifest where RAUC says the bundle is
    ("20261101-1200", "version=0.17.0-2026110-1200"),  # a malformed stamp
])
def test_the_install_guard_lets_unknown_versions_through_and_says_so(tmp_path, running, bundle_version):
    code, _, logged = run_guard(tmp_path, running, bundle_version)
    assert code == 0 and "not checking for a downgrade" in logged


def test_the_install_guard_is_in_the_image_and_not_in_the_bundle():
    assert "pre-install=/usr/local/lib/mirrordash/rauc-pre-install\n" in unit("/etc/rauc/system.conf")
    assert re.search(r"put 0755 /usr/local/lib/mirrordash/rauc-pre-install\n", SETUP)
    assert "pre-install" not in (Path(__file__).parent.parent / "scripts" / "build_image.sh").read_text()


def test_a_refused_os_update_shows_the_guards_reason(tmp_path, monkeypatch):
    """RAUC's own last line says only that a handler failed: the admin page shows the guard's logged reason."""
    import asyncio
    from unittest.mock import AsyncMock

    from fastapi import HTTPException
    monkeypatch.setattr(service, "OS_BUNDLE_FILE", tmp_path / "os-update.raucb")
    monkeypatch.setattr(service, "OS_PENDING_FILE", tmp_path / "pending")
    monkeypatch.setattr(service, "download", lambda *a: None)
    monkeypatch.setattr(service, "save_log", AsyncMock())
    calls = []

    async def fake_run(*command, **kwargs):
        calls.append(command)
        if command[0] == "sudo":
            return 1, "", "Installing failed: Handler error"
        return 0, "Refusing an older OS (build 1) over the running one (build 2).\n", ""
    monkeypatch.setattr(service, "run_command", fake_run)
    with pytest.raises(HTTPException) as refused:
        asyncio.run(service.update_os({"build": "20261001-0800", "tag": "v0", "url": "u", "size": 1}))
    assert refused.value.detail == "Installing the OS update failed: Refusing an older OS (build 1) over the running one (build 2)."
    assert calls[1][:3] == ("journalctl", "-t", "mirrordash-os-guard")


# --- Asking GitHub for releases: pages, and its rate limit ---

def release(tag, bundle=None, prerelease=False):
    assets = [{"name": f"mirrordash-os-v{tag}-{bundle}.raucb", "browser_download_url": "u", "size": 1}] if bundle else []
    return {"tag_name": tag, "prerelease": prerelease, "assets": assets}


def pages_of(monkeypatch, pages, prerelease=False):
    """Serves release pages (a failed page is None); returns the page numbers asked for."""
    import asyncio
    asked = []

    async def fake_fetch(url, headers=None, max_age=0):
        number = int(url.rsplit("page=", 1)[1])
        asked.append(number)
        return pages[number - 1] if number <= len(pages) else []

    monkeypatch.setattr(service, "fetch_json_cached", fake_fetch)
    monkeypatch.setattr(service, "prerelease_enabled", lambda: prerelease)
    monkeypatch.setattr(service, "rate_limit_reset", lambda url: None)
    return asked, lambda: asyncio.run(service.find_os_bundle())


def full(*first):
    return list(first) + [release(f"app{i}") for i in range(20 - len(first))]


def test_releases_stop_at_the_first_page_with_a_bundle(monkeypatch):
    asked, find = pages_of(monkeypatch, [full(release("1", "20261101-1200")), full()])
    assert find()["build"] == "20261101-1200" and asked == [1]


def test_releases_go_on_when_a_page_has_only_app_releases(monkeypatch):
    asked, find = pages_of(monkeypatch, [full(), full(release("1", "20261101-1200"))])
    assert find()["build"] == "20261101-1200" and asked == [1, 2]


def test_releases_stop_at_a_short_page(monkeypatch):
    asked, find = pages_of(monkeypatch, [full(), [release("app")], full()])
    assert find() is None and asked == [1, 2]


def test_releases_are_read_five_pages_at_most(monkeypatch):
    asked, find = pages_of(monkeypatch, [full()] * 8)
    assert find() is None and asked == [1, 2, 3, 4, 5]


def test_releases_skip_test_versions_unless_wanted(monkeypatch):
    pages = [full(release("2rc1", "20261102-1200", prerelease=True)), full(release("1", "20261101-1200"))]
    asked, find = pages_of(monkeypatch, pages)
    assert find()["build"] == "20261101-1200" and asked == [1, 2]
    asked, find = pages_of(monkeypatch, pages, prerelease=True)
    assert find()["build"] == "20261102-1200" and asked == [1]


def test_a_failed_later_page_is_an_error_not_no_update(monkeypatch):
    from fastapi import HTTPException
    _, find = pages_of(monkeypatch, [full(), None])
    with pytest.raises(HTTPException) as error:
        find()
    assert error.value.status_code == 502 and "GitHub didn't answer" in error.value.detail


def test_a_used_up_rate_limit_says_when_to_try_again(monkeypatch):
    import time

    from fastapi import HTTPException
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    try:
        _, find = pages_of(monkeypatch, [None])
        monkeypatch.setattr(service, "rate_limit_reset", lambda url: 1793012400.0)  # 2026-10-26 11:00 UTC
        with pytest.raises(HTTPException) as error:
            find()
    finally:
        monkeypatch.undo()
        time.tzset()
    assert error.value.status_code == 503
    assert error.value.detail == ("GitHub's limit for update checks is used up (without a GitHub token 60 an hour, "
                                  "shared by every device on your network). Try again after 11:00, or save a token "
                                  "under Settings → Developer.")
