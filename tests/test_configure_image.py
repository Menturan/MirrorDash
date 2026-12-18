"""How configure_image.sh and the files it installs (scripts/image/rootfs/) lock the mirror. Nothing here can run off a Pi, so this guards the lines
that once made /storage a RAM overlay (lost at every reboot) and the Wi-Fi password land in the log."""
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent
SETUP = (ROOT / "scripts" / "configure_image.sh").read_text()
ROOTFS = ROOT / "scripts" / "image" / "rootfs"
# Everything the setup puts on the mirror, for checks that something is *not* there anywhere
EVERYTHING = SETUP + "".join(p.read_text() for p in sorted(ROOTFS.rglob("*")) if p.is_file())


def unit(path: str) -> str:
    """A file the setup installs, without its last newline: from scripts/image/rootfs/ (put), or a
    heredoc still in configure_image.sh (the ones with build-time values)."""
    if (ROOTFS / path.lstrip("/")).is_file():
        assert "put 0" in SETUP and re.search(rf"put 0\d+ {re.escape(path)}\n", SETUP), f"{path} is never installed"
        return (ROOTFS / path.lstrip("/")).read_text().removesuffix("\n")
    return re.search(rf"cat << 'EOF' > {re.escape(path)}\n(.*?)\nEOF\n", SETUP, re.S).group(1)


def test_only_the_root_is_overlaid():
    """An image is locked from its first boot: a squashfs root under overlayroot, set in the build.
    recurse=0 keeps /storage on the card."""
    image_opts = re.search(r'if \[ -n "\$\{BUILDING_IMAGE:-\}" \]; then\n\s*target_opts\+=\((.*?)\)', SETUP).group(1)
    assert image_opts == ('"rootfstype=squashfs" "overlayroot=tmpfs:recurse=0" "systemd.condition_first_boot=false"'
                          ' "rootdelay=20"')
    assert "enable_overlayfs" not in EVERYTHING
    assert "boot=overlay" not in EVERYTHING  # not the parameter overlayroot reads
    assert "ConditionKernelCommandLine=!overlayroot" in unit("/etc/systemd/system/systemd-remount-fs.service.d/mirrordash.conf")


def test_repart_finds_the_root_partition_under_overlayroot():
    """`/` is an overlay on a locked mirror, so repart reads root= from the kernel command line;
    overlayroot= comes first there and must not be taken for it."""
    expr = re.search(r"findfs \"\$\(sed -n '(.*?)' /proc/cmdline\)\"", unit("/usr/local/bin/mirrordash-repart.sh")).group(1)
    for cmdline in ("overlayroot=tmpfs:recurse=0 console=tty3 root=PARTUUID=27b94958-02 rootfstype=squashfs rootwait",
                    "root=PARTUUID=27b94958-02 quiet"):
        assert subprocess.run(["sed", "-n", expr], input=cmdline + "\n", capture_output=True, text=True).stdout == "PARTUUID=27b94958-02\n"


def test_first_boot_units_dont_run_on_every_boot():
    """What Pi OS does on a first boot is done in the build or kept on /storage: an image has no first boot."""
    assert "touch /etc/cloud/cloud-init.disabled" in SETUP
    assert "userconf.txt\n" not in EVERYTHING and "usermod -s /bin/bash -p" in SETUP
    assert "rm -f /etc/ssh/sshd_config.d/rename_user.conf" in SETUP
    assert "ssh-keygen -A -f /storage/mirrordash/ssh" in unit("/usr/local/bin/mirrordash-hydrate.sh")
    assert "HostKey /storage/mirrordash/ssh/etc/ssh/ssh_host_ed25519_key" in unit("/etc/ssh/sshd_config.d/mirrordash-hostkeys.conf")


def test_hydrate_never_fills_a_ram_storage():
    """On an image a /storage that didn't mount is a folder in the RAM overlay: hydrate repairs the
    partition, and stops before writing anything there if it still isn't mounted."""
    hydrate = unit("/usr/local/bin/mirrordash-hydrate.sh")
    stop = hydrate.index("! mountpoint -q /storage; then\n    echo \"Error: /storage could not be mounted")
    first_write = hydrate.index("\nowned_folder pi:pi 755 /storage/mirrordash\n")  # the first at the top level
    assert hydrate.index('-p "$DATA_PART"') < stop < first_write
    # Before it, only the repair writes there: its write test only on a mounted /storage, and putting the
    # rescued backups back only after that test (or a rebuild's mount)
    assert "{ mountpoint -q /storage && mkdir -p /storage/mirrordash" in hydrate
    assert ('if [ -z "$REBUILT" ] && storage_works; then\n    # Repaired after all (it works): what e2fsck may have '
            'cleared of the rescued backups goes back\n    if compgen -G "$RESCUE/*.mirror"') in hydrate


def test_swap_is_zram_only():
    assert unit("/etc/rpi/swap.conf.d/mirrordash.conf") == "[Main]\nMechanism=zram"


def test_no_hobbyist_patterns_in_the_build():
    """general_rules.md 0b (DevOps): no polling, no scraping human-readable output, no commands that don't
    exist hidden behind `|| true`."""
    build = (ROOT / "scripts" / "build_image.sh").read_text()
    for script in (EVERYTHING, build):
        assert "sleep " not in script
        assert "nmcli device wait" not in script  # not an nmcli command
        assert "/proc/cmdline | grep" not in script and "unit s print | awk" not in script
        assert "grep -m 1 '^version" not in script
    assert "cache-purge" not in EVERYTHING
    assert "dev wifi list --rescan yes" in unit("/usr/local/bin/mirrordash-wifi-check.sh")
    assert "plymouth/themes/mirrordash/mirrordash.script" in build
    assert "cfg80211.ieee80211_regdom=" in build



def test_app_watch_restarts_what_hangs(tmp_path):
    """Four silent rounds restart the app, two the kiosk, and again every so many rounds while it stays."""
    script = tmp_path / "app-watch"
    script.write_text(unit("/usr/local/lib/mirrordash/app-watch"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "curl").write_text('#!/bin/bash\n[ -n "$HEALTH" ] || exit 7\necho "$HEALTH"\n')
    (bin_dir / "systemctl").write_text(f'#!/bin/bash\necho "$*" >> {tmp_path}/restarts\n')
    (bin_dir / "logger").write_text("#!/bin/bash\n")
    for f in bin_dir.iterdir():
        f.chmod(0o755)

    def rounds(health: str, n: int) -> list[str]:
        (tmp_path / "restarts").write_text("")
        env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HEALTH": health, "MIRRORDASH_WATCH_STATE": str(tmp_path / "state")}
        for _ in range(n):
            subprocess.run(["bash", str(script)], env=env, check=True, capture_output=True)
        return (tmp_path / "restarts").read_text().splitlines()

    assert rounds("", 3) == []  # an app starting for an update: minutes on a Pi 3
    assert rounds("", 1) == ["restart mirrordash.service"]  # the fourth in a row (the count goes on)
    assert rounds('{"status":"ok","screen_seen_seconds_ago":30}', 3) == []  # an answer resets the count
    assert rounds('{"status":"ok","screen_seen_seconds_ago":140}', 3) == []  # a missed "alive" isn't a hang
    assert rounds('{"status":"ok","screen_seen_seconds_ago":160}', 2) == ["restart screen-kiosk.service"]
    assert rounds('{"status":"ok","screen_seen_seconds_ago":null}', 4) == []  # screen off


def test_a_crashed_renderer_ends_the_screen_so_systemd_starts_a_new_one():
    """A browser's default after a renderer crash is an error page it stays on (2026-11-04, out of GPU
    memory): the mirror then needed a restart. Exiting lets systemd start a fresh screen, which frees it."""
    screen = unit("/etc/systemd/system/screen-kiosk.service")
    assert "ExecStart=/usr/local/bin/mirrordash-screen" in screen
    assert "Restart=always" in screen and "StartLimitIntervalSec=0" in screen
    launcher = (ROOT / "scripts" / "screen" / "mirrordash-screen.c").read_text()
    assert '"web-process-terminated"' in launcher and "g_main_loop_quit" in launcher
    assert "scripts/screen/mirrordash-screen.c" in SETUP and "-o /usr/local/bin/mirrordash-screen" in SETUP


def test_the_screen_never_changes_site_on_its_own_and_stays_on_the_mirrors_page():
    """A module's script could send the page anywhere: only the server and the loading page are allowed.
    (A change of site while the screen is off aborted WPE 2.54.0-2.54.2; fixed in 2.54.3, so the loading
    page is a plain file:// page again.)"""
    launcher = (ROOT / "scripts" / "screen" / "mirrordash-screen.c").read_text()
    assert 'ORIGIN = "http://localhost:8000/"' in launcher
    assert "webkit_web_view_load_uri(view, loading_uri ? loading_uri : ORIGIN)" in launcher and "load_html" not in launcher
    assert '"decide-policy"' in launcher and "g_str_has_prefix(uri, ORIGIN)" in launcher
    assert "g_str_equal(uri, loading_uri)" in launcher


def test_a_screen_started_while_it_is_off_waits_for_it_before_making_the_view():
    """A view made without a screen never draws, and stayed black once the screen came on (2026-11-06)."""
    launcher = (ROOT / "scripts" / "screen" / "mirrordash-screen.c").read_text()
    waiting, view = launcher.index("wpe_display_get_n_screens(display) == 0"), launcher.index("WEBKIT_TYPE_WEB_VIEW")
    assert waiting < view and '"screen-added"' in launcher


def test_hydrate_moves_the_apps_python_to_storage(tmp_path):
    """A venv that uses the root's Python gets a copy of it on /storage and is pointed at that, so an
    OS update with another Python never leaves the venvs unable to start (it used to delete them)."""
    hydrate = unit("/usr/local/bin/mirrordash-hydrate.sh")
    assert "rm -rf /storage/mirrordash/venv " not in hydrate  # nothing of the app is thrown away
    block = hydrate[hydrate.index("PY_ROOT="):hydrate.index('[ -d "$PY_STORAGE" ] && chown')]
    root, storage, venvs = tmp_path / "root", tmp_path / "python", tmp_path / "storage"
    full = root / "cpython-3.14.8-linux-aarch64-gnu"
    (full / "bin").mkdir(parents=True)
    (full / "bin" / "python3.14").write_text("#!/bin/sh\n")
    (root / "cpython-3.14-linux-aarch64-gnu").symlink_to(full)  # uv's minor link, absolute
    minor = root / "cpython-3.14-linux-aarch64-gnu"
    for name in ("venv_a", "venv_old"):
        (venvs / name / "bin").mkdir(parents=True)
        (venvs / name / "pyvenv.cfg").write_text(f"home = {minor}/bin\nimplementation = CPython\nversion_info = 3.14\n")
        (venvs / name / "bin" / "python").symlink_to(minor / "bin" / "python3.14")
        (venvs / name / "bin" / "python3").symlink_to("python")
    env = {"PATH": "/usr/bin:/bin", "MIRRORDASH_PY_ROOT": str(root), "MIRRORDASH_PY_STORAGE": str(storage),
           "MIRRORDASH_VENVS": str(venvs)}
    for _ in range(2):  # every boot: the second run finds nothing to do
        subprocess.run(["bash", "-euo", "pipefail", "-c", block], env=env, check=True)
    assert (storage / "cpython-3.14.8-linux-aarch64-gnu" / "bin" / "python3.14").is_file()
    assert os.readlink(storage / "cpython-3.14-linux-aarch64-gnu") == "cpython-3.14.8-linux-aarch64-gnu"
    for name in ("venv_a", "venv_old"):
        assert (venvs / name / "pyvenv.cfg").read_text().startswith(f"home = {storage}/cpython-3.14-linux-aarch64-gnu/bin\n")
        assert os.readlink(venvs / name / "bin" / "python") == f"{storage}/cpython-3.14-linux-aarch64-gnu/bin/python3.14"
        assert os.readlink(venvs / name / "bin" / "python3") == "python"
    # The root's Python can now change (an OS update): the venvs still find theirs
    shutil.rmtree(full)
    assert (venvs / "venv_a" / "bin" / "python").resolve().is_file()


def test_every_file_in_rootfs_is_installed_and_every_put_has_its_file():
    """A file added under scripts/image/rootfs/ but never put would silently be missing on the mirror;
    a put without its file stops the build an hour in."""
    files = {"/" + str(p.relative_to(ROOTFS)) for p in ROOTFS.rglob("*") if p.is_file()}
    puts = re.findall(r"^\s*put (0\d{3}) (\S+)$", SETUP, re.M)
    assert sorted(files) == sorted(path for _, path in puts)
    for mode, path in puts:  # a script must be executable, a sudo rule must not be (sudo refuses it)
        text = (ROOTFS / path.lstrip("/")).read_text()
        assert (mode == "0755") == text.startswith("#!"), path
        assert mode == "0440" if path.startswith("/etc/sudoers.d/") else True, path


def test_the_clock_starts_at_the_last_saved_time(tmp_path):
    """No clock battery: the time is saved on /storage once NTP has set it, and a start moves the
    clock forward to it, never back."""
    script = tmp_path / "clock"
    script.write_text(unit("/usr/local/lib/mirrordash/clock"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "timedatectl").write_text('#!/bin/bash\necho "$SYNCED"\n')
    (bin_dir / "date").write_text(f'#!/bin/bash\n[ "$1" = +%s ] && {{ echo "$NOW"; exit; }}\n'
                                  f'[ "$1" = -s ] && echo "$2" >> {tmp_path}/set\nexit 0\n')
    for f in bin_dir.iterdir():
        f.chmod(0o755)
    saved = tmp_path / "clock-file"

    def run(*args, synced="yes", now=1_000):
        env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "MIRRORDASH_CLOCK_FILE": str(saved), "SYNCED": synced, "NOW": str(now)}
        subprocess.run(["bash", str(script), *args], env=env, check=True, capture_output=True)

    run("save", synced="no")
    assert not saved.exists()  # a time NTP hasn't confirmed is never saved
    run("save")
    os.utime(saved, (5_000, 5_000))
    run("restore", now=1_000)  # an old time at start: forward to the saved one
    run("restore", now=9_000)  # NTP is already ahead: left alone
    assert (tmp_path / "set").read_text() == "@5000\n"


def test_factory_reset_leaves_only_the_logs(tmp_path):
    """Everything of the owner's goes (settings, Wi-Fi, modules, keys); the saved logs stay, and the
    mirror restarts. It does nothing without --yes."""
    storage = tmp_path / "storage"
    for name in ("data/config.json", "system-connections/Home.nmconnection", "venv_a/x", "python/x", "ssh/key",
                 "clock", "logs/os-trial-1.log"):
        (storage / name).parent.mkdir(parents=True, exist_ok=True)
        (storage / name).write_text("x")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "systemctl").write_text(f'#!/bin/bash\necho "$*" >> {tmp_path}/systemctl\n')
    (bin_dir / "logger").write_text("#!/bin/bash\n")
    for f in bin_dir.iterdir():
        f.chmod(0o755)
    script = tmp_path / "reset"
    script.write_text(unit("/usr/local/bin/mirrordash-factory-reset"))
    autoboot = tmp_path / "autoboot"
    autoboot.mkdir()
    (autoboot / "mirrordash-root-key.pub").write_text("ssh-ed25519 AAAA debug\n")
    (autoboot / "autoboot.txt").write_text("[all]\n")
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "MIRRORDASH_STORAGE": str(storage), "MIRRORDASH_AUTOBOOT_DIR": str(autoboot)}
    assert subprocess.run(["bash", str(script)], env=env, capture_output=True).returncode == 2
    assert (storage / "data" / "config.json").exists() and (autoboot / "mirrordash-root-key.pub").exists()
    subprocess.run(["bash", str(script), "--yes"], env=env, check=True, capture_output=True)
    assert [p.name for p in storage.iterdir()] == ["logs"] and (storage / "logs" / "os-trial-1.log").exists()
    assert (tmp_path / "systemctl").read_text() == "reboot\n"
    # Root's SSH key file (ARCHITECTURE #60) goes too; the rest of p1 stays. Without one it is no error.
    assert [p.name for p in autoboot.iterdir()] == ["autoboot.txt"]
    (storage / "x").write_text("x")
    subprocess.run(["bash", str(script), "--yes"], env=env, check=True, capture_output=True)
    assert "pi ALL=(ALL) NOPASSWD: /usr/local/bin/mirrordash-factory-reset --yes" in unit("/etc/sudoers.d/mirrordash")


def test_a_cable_takes_the_setup_hotspot_down(tmp_path):
    """Plugged in while the hotspot runs, a cable gives the mirror a network: the hotspot goes and the app
    hears of it. Wi-Fi coming up, or a cable with no hotspot running, changes nothing."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "log"
    fake = {
        "nmcli": f'echo "nmcli $*" >> {log}\ncase "$*" in\n  *"device show eth0") echo ethernet ;;\n'
                 f'  *"device show wlan0") echo wifi ;;\n  *"--active") cat {tmp_path}/active ;;\nesac',
        "curl": f'echo "curl $*" >> {log}',
        "logger": "true",
    }
    for name, body in fake.items():
        (bin_dir / name).write_text(f"#!/bin/sh\n{body}\n")
        (bin_dir / name).chmod(0o755)
    script = tmp_path / "cable"
    script.write_text(unit("/etc/NetworkManager/dispatcher.d/40-mirrordash-cable"))

    def run(iface, active):
        log.write_text("")
        (tmp_path / "active").write_text(active)
        subprocess.run(["sh", str(script), iface, "up"], env={"PATH": f"{bin_dir}:/usr/bin:/bin"}, check=True)
        return log.read_text()

    assert "connection down MirrorDash-Setup" in run("eth0", "MirrorDash-Setup\n")
    assert "/api/wifi/changed" in log.read_text() and "X-MirrorDash-Local: " in log.read_text()
    assert "down" not in run("eth0", "Wired connection 1\n")
    assert "down" not in run("wlan0", "MirrorDash-Setup\n")


def test_sudo_rules_give_no_way_to_root():
    """The app's sudo rules are fixed commands: a `*` mid-line matches spaces too, so
    `tee /sys/class/backlight/*/brightness` once let the app write any file as root, and a bare
    `chpasswd` let it set root's password. A `*` only ends a rule, and neither command is allowed."""
    for f in sorted((ROOTFS / "etc" / "sudoers.d").iterdir()):
        for line in f.read_text().splitlines():
            if "NOPASSWD:" not in line:
                continue
            command = line.split("NOPASSWD:", 1)[1].strip()
            assert "*" not in command[:-1], f"{f.name}: {line}"
            assert command.split()[0] not in ("/usr/sbin/chpasswd", "/usr/bin/tee"), f"{f.name}: {line}"
    assert 'NOPASSWD: /usr/local/bin/mirrordash-pi-password ""' in unit("/etc/sudoers.d/mirrordash")


def test_nmcli_runs_as_pi_through_polkit():
    """nmcli as root could read any file (an import, a certificate path); the app runs it as pi and
    NetworkManager lets pi through polkit, which the image must therefore have. Without sudo the
    Wi-Fi password (an nmcli argument) never reaches sudo's log either."""
    assert "nmcli" not in unit("/etc/sudoers.d/mirrordash")
    assert '"sudo", "-n", "nmcli"' not in (ROOT / "mirrordash_core/features/wifi/network.py").read_text()
    rule = unit("/etc/polkit-1/rules.d/50-mirrordash-networkmanager.rules")
    assert 'subject.user == "pi"' in rule and '"org.freedesktop.NetworkManager.network-control"' in rule
    assert re.search(r"^\s+polkitd \\$", SETUP, re.M)


def test_pi_password_helper_sets_only_pi(tmp_path):
    """mirrordash-pi-password takes one crypt hash on stdin and hands chpasswd `pi:<hash>` and nothing
    else: no plain password, no colon (another user), and only the first line."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "chpasswd").write_text(f'#!/bin/bash\nprintf "%s\\n" "$*" >> {tmp_path}/args\ncat >> {tmp_path}/input\n')
    (bin_dir / "chpasswd").chmod(0o755)
    script = tmp_path / "helper"
    script.write_text(unit("/usr/local/bin/mirrordash-pi-password"))
    run = lambda stdin: subprocess.run(["bash", str(script)], input=stdin, env={"PATH": f"{bin_dir}:/usr/bin:/bin"},
                                       capture_output=True, text=True).returncode
    for bad in ("", "plain password\n", "$6$salt$hash:root\n", "root:$6$x$y\n"):
        assert run(bad) == 2 and not (tmp_path / "input").exists(), repr(bad)
    assert run("$6$salt$hash\nroot:$6$x$y\n") == 0
    assert (tmp_path / "args").read_text() == "-e\n" and (tmp_path / "input").read_text() == "pi:$6$salt$hash\n"


def test_the_module_host_is_walled_off_and_its_network_helper_takes_only_home_addresses(tmp_path):
    """The module host's unit keeps the core's data, the home network and the mirror's own routes away
    (ARCHITECTURE #41) and may only make each module a user of its own; its helper, run as root by the core,
    lets through only home-network addresses, each to its own module's user."""
    host = unit("/etc/systemd/system/mirrordash-modules.service").splitlines()
    for line in ("User=mirrordash-mod", "ProtectSystem=strict", "ProtectHome=yes", "NoNewPrivileges=yes",
                 "CapabilityBoundingSet=CAP_SETUID CAP_SETGID CAP_CHOWN", "AmbientCapabilities=CAP_SETUID CAP_SETGID CAP_CHOWN",
                 "OOMPolicy=continue", "DevicePolicy=closed", "IPAddressAllow=127.0.0.53",
                 "TemporaryFileSystem=/tmp:mode=1777,size=16M /dev/shm:mode=1777,size=16M",
                 "ReadWritePaths=/storage/mirrordash/modules", "SystemCallFilter=@system-service",
                 'Environment="MIRRORDASH_SANDBOX=1"',
                 # forkserver, not host: an app from before it would run its modules with the capabilities
                 "ExecStart=/storage/mirrordash/venv/bin/python -I -X pycache_prefix=/storage/mirrordash/modules/.pycache"
                 " -m mirrordash_core.features.modules.forkserver /run/mirrordash-modules/host.sock"):  # the IP filters: test_audit_image
        assert line in host, line
    assert any(line.startswith("InaccessiblePaths=-/storage/mirrordash/data ") for line in host)
    # No GPIO chip nor gpiomem (every pin, the SD card's too): pins come from the core (features/hardware/gpio.py)
    assert not any("gpio" in line for line in host if line.startswith("DeviceAllow="))
    # Of the I2C buses only the header's: the screen's DDC/CI one would let a module turn it off
    assert 'SUBSYSTEM=="i2c-dev", KERNEL!="i2c-1", GROUP:="root", MODE:="0600"' in unit("/etc/udev/rules.d/90-mirrordash-i2c.rules")
    # Sound plays, but no module hears the room: a microphone's capture node is root's
    assert "DeviceAllow=char-alsa rw" in host and "for group in i2c spi audio; do" in SETUP
    assert 'SUBSYSTEM=="sound", KERNEL=="pcmC*D*c", GROUP:="root", MODE:="0600", TAG-="uaccess"' in unit("/etc/udev/rules.d/72-mirrordash-sound.rules")
    # A module can't fill /storage for the core: ext4's reserve is pi's too
    assert re.search(r"LABEL=mirrordash-data .*\bresgid=\$\(id -g pi\)", SETUP)
    # nor the card at all: their folder is a file system of its own, in a file (hydrate), mounted before both start
    hydrate = unit("/usr/local/bin/mirrordash-hydrate.sh")
    assert 'mount -o loop,discard,nosuid,nodev "$MODULES_IMG" "$MODULES"' in hydrate
    # mounted first, then passable (not listable) for the modules' users, who are in none of its groups
    assert hydrate.index("$MODULES_IMG\" \"$MODULES\"") < hydrate.index('owned_folder mirrordash-mod:mirrordash-mod 2771 "$MODULES/data"')
    # MemoryMax needs the memory controller, which the Pi's firmware turns off
    assert "MemoryMax=30%" in host and "ProcSubset=pid" in host and '"cgroup_enable=memory"' in SETUP
    assert 'Environment="MIRRORDASH_MODULE_SOCKET=/run/mirrordash-modules/host.sock"' in unit("/etc/systemd/system/mirrordash.service")
    assert "pi ALL=(ALL) NOPASSWD: /usr/local/bin/mirrordash-module-network" in unit("/etc/sudoers.d/mirrordash")
    assert "systemd-resolved nftables" in SETUP and "MulticastDNS=no" in unit("/etc/systemd/resolved.conf.d/mirrordash.conf")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "systemctl.log"
    (bin_dir / "systemctl").write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > {log}\n')
    (bin_dir / "systemctl").chmod(0o755)
    rules = tmp_path / "nft.rules"
    (bin_dir / "nft").write_text(f'#!/bin/sh\ncat > {rules}\n')
    (bin_dir / "nft").chmod(0o755)
    helper = ROOTFS / "usr" / "local" / "bin" / "mirrordash-module-network"

    def run(*args):
        return subprocess.run(["python3", str(helper), *args], capture_output=True, text=True,
                              env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}).returncode

    assert run("70100=192.168.1.20", "70101=fd00::5", "70102=192.168.1.20") == 0
    assert log.read_text().splitlines() == ["set-property", "--runtime", "mirrordash-modules.service",
                                            "IPAddressAllow=", "IPAddressAllow=127.0.0.53 192.168.1.20 fd00::5"]
    written = rules.read_text()
    for rule in ("meta skuid 70100 ip daddr 192.168.1.20 accept", "meta skuid 70101 ip6 daddr fd00::5 accept",
                 "meta skuid 70102 ip daddr 192.168.1.20 accept",
                 "meta skuid { 960, 70000-70999 } ip daddr { 192.168.1.20 } reject with icmpx admin-prohibited",
                 "meta skuid { 960, 70000-70999 } ip6 daddr { fd00::5 } reject with icmpx admin-prohibited"):
        assert rule in written, rule
    # the mirror's own addresses first, before any accept: a lan-url of the mirror itself opens nothing
    assert written.index("fib daddr type local ip daddr != 127.0.0.53 reject") < written.index(" accept\n")
    assert "meta nfproto ipv6 fib daddr type local reject" in written
    assert written.index("daddr fd00::5 accept") < written.index("daddr { 192.168.1.20 } reject") and written.startswith("table inet mirrordash_modules\ndelete table")
    assert run() == 0 and log.read_text().splitlines()[-1] == "IPAddressAllow=127.0.0.53" and " accept\n" not in rules.read_text()
    for bad in ("192.168.1.20", "70100=8.8.8.8", "70100=127.0.0.1", "70100=0.0.0.0", "70100=224.0.0.1",
                "70100=192.168.1.0/24", "1000=192.168.1.20", "960=192.168.1.20", "--now", "70100=::1",
                "70100=fe80::1%eth0", "70100=fe80::1%x\n}\n}\nflush ruleset\n#"):  # a scope is free text, into nft's rules
        log.unlink(missing_ok=True)
        rules.unlink(missing_ok=True)
        assert run(bad) != 0 and not log.exists() and not rules.exists(), bad


def test_hydrate_never_follows_a_link_pi_planted(tmp_path):
    """hydrate (root, every boot) gives folders in pi's own folder an owner and mode: one pi swapped for a
    symlink to /etc/sudoers.d must be replaced by a folder, not have the link's target made pi's."""
    import os
    import subprocess
    hydrate = unit("/usr/local/bin/mirrordash-hydrate.sh")
    start = hydrate.index("owned_folder() {")
    function = hydrate[start:hydrate.index("\n}\n", start) + 3]
    target, link = tmp_path / "sudoers.d", tmp_path / "logs"
    target.mkdir(mode=0o750)
    link.symlink_to(target)
    me = f"{os.getuid()}:{os.getgid()}"
    subprocess.run(["bash", "-c", f'{function}\nowned_folder {me} 700 "$1"', "_", str(link)], check=True)
    assert not link.is_symlink() and link.is_dir()
    assert oct(target.stat().st_mode & 0o777) == "0o750"


def test_root_logs_in_only_by_the_key_file_on_p1():
    """No file on p1, no root login (ARCHITECTURE #60). The login itself is only checkable on a mirror."""
    conf = unit("/etc/ssh/sshd_config.d/mirrordash-root.conf")
    assert conf.index("PermitRootLogin prohibit-password") < conf.index("Match User root")  # global before the Match
    match = conf[conf.index("Match User root"):]
    assert "AuthorizedKeysFile /boot/autoboot/mirrordash-root-key.pub" in match
    assert "PasswordAuthentication no" in match and "AuthenticationMethods publickey" in match


def test_the_pi_3b_keeps_the_wifi_firmware_that_joins():
    """firmware-brcm80211 +rpt3's 43436s firmware can't join a home Wi-Fi on a Pi 3B (RPi-Distro/firmware-nonfree#67).
    The link back to Cypress 7.45.98 comes after the full upgrade that brings the package, and the build stops
    if the file it points at is gone (a dangling link would leave the Pi 3B with no Wi-Fi at all)."""
    step = SETUP[SETUP.index("step_installing_packages() {"):SETUP.index("\n}\n", SETUP.index("step_installing_packages() {"))]
    board = "/usr/lib/firmware/brcm/brcmfmac43430-sdio.raspberrypi,3-model-b.bin"
    link = f'ln -sf ../cypress/cyfmac43430-sdio.bin "{board}"\n  [ -e "{board}" ]'
    assert step.index("apt-get full-upgrade -y") < step.index(link)
