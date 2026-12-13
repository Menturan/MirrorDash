#!/bin/bash
# MirrorDash Automatic Resumable Appliance Setup Script
# Configure a fresh Debian Trixie (Raspberry Pi OS) installation into a production MirrorDash kiosk.
#
# This script is designed for production IoT appliances. It installs the application
# from PyPI: no source code is cloned onto the device.

set -e

# Prevent locale warnings from apt/dpkg during package installation
export LC_ALL=C.UTF-8
export LANG=C.UTF-8
export LANGUAGE=C.UTF-8
export DEBIAN_FRONTEND=noninteractive

# Ensure running as root
if [ "$EUID" -ne 0 ]; then
  echo "Please run as root (sudo bash configure_image.sh)"
  exit 1
fi

echo "=== Setting up Container Build Policy ==="
# Debian's own way to keep services (Plymouth, say) from starting while the image is built
cat << 'EOF' > /usr/sbin/policy-rc.d
#!/bin/sh
exit 101
EOF
chmod +x /usr/sbin/policy-rc.d

# Ensure target disk has enough space (at least 8GB to fit bootfs + rootfs + storage)
# Bypass the physical disk size check if we are building the image in the cloud
if [ -z "${BUILDING_IMAGE:-}" ]; then
  ROOT_DISK="/dev/$(lsblk -ndo PKNAME "$(findmnt -nvo SOURCE /)")"

  if [ -b "$ROOT_DISK" ]; then
    disk_size_bytes=$(blockdev --getsize64 "$ROOT_DISK")
    if [ "$disk_size_bytes" -lt $((7 * 1024 * 1024 * 1024 + 500 * 1024 * 1024)) ]; then
      echo "Error: MirrorDash requires a system drive of at least 8GB (detected $((disk_size_bytes / 1024 / 1024 / 1024))GB)." >&2
      exit 1
    fi
  fi
fi

PI_USER="pi"
PI_HOME="/home/$PI_USER"
GITHUB_RAW="https://raw.githubusercontent.com/Menturan/MirrorDash/master"

# Every file the setup installs as it is (scripts, systemd units, sudo rules) lives in the repo at
# the same path under scripts/image/rootfs/, where it can be read, linted and tested on its own.
# put MODE /path installs it: from the repo copy the image build puts in /opt/MirrorDash, or from
# GitHub when this runs on a Pi set up by hand. Files with build-time values stay below as heredocs.
put() {
  local mode="$1" target="$2" source="scripts/image/rootfs$2"
  mkdir -p "$(dirname "$target")"
  if [ -f "/opt/MirrorDash/$source" ]; then
    install -m "$mode" "/opt/MirrorDash/$source" "$target"
  else
    curl -sSLf "$GITHUB_RAW/$source" -o "$target"
    chmod "$mode" "$target"
  fi
}
# Purge what of these (names or dpkg globs) is installed. apt fails a whole purge when one name or glob
# matches nothing (Pi OS renames or drops a package), which `|| true` would hide, leaving all of it in.
purge_installed() {
  local present
  # dpkg-query exits 1 when one of them matches nothing: that's the point here, not a failure
  present=$({ dpkg-query -W -f='${db:Status-Abbrev} ${Package}\n' "$@" 2>/dev/null || true; } | awk '$1 == "ii" {print $2}')
  # shellcheck disable=SC2086 # one word per package
  [ -z "$present" ] || apt-get purge -y --auto-remove $present
}
STATE_FILE="/var/lib/mirrordash-setup-state"
# Bumped on purpose, after reading its changelog: uv is 0.x and a new minor can break (0.13 changed the
# default Python). Its patches (fixes) come by themselves.
UV_SERIES="0.13"

# Reset state if requested
if [ "$1" = "--fresh" ] || [ "$1" = "--reset" ]; then
  echo "Resetting installation state..."
  rm -f "$STATE_FILE"
  echo "Cleaning up existing virtual environments for fresh setup..."
  rm -rf /storage/mirrordash/venv_a /storage/mirrordash/venv_b /storage/mirrordash/venv_old /storage/mirrordash/venv_failed "$PI_HOME/mirrordash/base_venv"
fi

# Helper function to check if a step is already done
is_step_completed() {
  local step="$1"
  if [ -f "$STATE_FILE" ] && grep -Fxq "$step" "$STATE_FILE"; then
    return 0
  fi
  return 1
}

# Helper function to mark a step as done
mark_step_completed() {
  local step="$1"
  mkdir -p "$(dirname "$STATE_FILE")"
  echo "$step" >> "$STATE_FILE"
}

# Core runner function for steps
run_step() {
  local step_num="$1"
  local step_name="$2"
  local step_desc="$3"
  shift 3

  if is_step_completed "$step_name"; then
    echo "=== Skipping Step $step_num: $step_desc (Already Completed) ==="
    # Run critical side-effects for skipped steps
    if [ "$step_name" = "expanding_partition" ]; then
      if ! mountpoint -q /storage; then
        echo "Mounting /storage partition..."
        mount /storage
      fi
    fi
    return 0
  fi

  echo "=== $step_num. $step_desc ==="
  local start_time=$SECONDS
  "$@"
  local end_time=$SECONDS
  local duration=$((end_time - start_time))
  local minutes=$((duration / 60))
  local seconds=$((duration % 60))
  mark_step_completed "$step_name"
  echo ">>> Step $step_num completed in ${minutes}m ${seconds}s."
  echo ""
}

# --- Step Functions ---

step_expanding_partition() {
  echo "Configuring persistent storage mount in /etc/fstab..."
  mkdir -p /storage
  # resgid: ext4's reserve (5 %) is for pi (the core) too, not the modules' user, so a module filling
  # the card leaves the core room to save settings (ARCHITECTURE #41).
  # ponytail: 5 % of a 16 GB card is ~800 MB, less than an OS update's download; raise it with tune2fs -m.
  if ! grep -q "LABEL=mirrordash-data" /etc/fstab; then
    cat << EOF >> /etc/fstab

# --- MirrorDash Persistent Storage ---
LABEL=mirrordash-data  /storage  ext4  defaults,noatime,nofail,resgid=$(id -g pi),x-systemd.device-timeout=15s  0  2
EOF
  fi

  # (Network profiles survive OverlayFS because /storage is not locked)
  # NetworkManager refuses to follow symlinks for security reasons, so we bind-mount it in the hydrate script instead.
}

step_installing_packages() {
  echo "Diverting update-initramfs to prevent cloud-build kernel panics..."
  dpkg-divert --local --rename --add /usr/sbin/update-initramfs
  ln -sf /bin/true /usr/sbin/update-initramfs

  apt-get update
  # The base image is weeks old: bring every preinstalled package (ca-certificates, openssl, ...) up to date
  apt-get full-upgrade -y
  # Only the newest kernel of each kind starts (kernel8.img, kernel_2712.img) and nothing here builds
  # kernel modules: a kernel before it (apt keeps one as a fallback, APT::NeverAutoRemove, so it goes
  # by name) and the headers are dead weight in the image.
  newest=$(linux-version list | linux-version sort | tail -1)
  # shellcheck disable=SC2046 # one word per package
  apt-get purge -y 'linux-headers-*' 'linux-kbuild-*' $(dpkg-query -W -f='${Package}\n' 'linux-image-*' 'linux-base-*' \
      | grep -E -- '-[0-9.]+\+rpt-' | grep -v -- "-${newest%%-rpi-*}-")
  apt-get install -y --no-install-recommends \
      labwc \
      seatd \
      dbus-user-session \
      fonts-liberation \
      wlr-randr \
      avahi-daemon \
      plymouth \
      pix-plym-splash \
      systemd-timesyncd \
      initramfs-tools \
      network-manager \
      polkitd \
      dnsmasq-base \
      nginx \
      parted \
      zip \
      overlayroot \
      ddcutil \
      v4l-utils \
      git
  # v4l-utils: cec-ctl turns a TV off and on with the screen over HDMI-CEC (features/hardware/cec.py)

  # HDMI screens take brightness over DDC/CI (I2C on the HDMI cable); ddcutil needs /dev/i2c-*
  echo "i2c-dev" > /etc/modules-load.d/mirrordash-i2c.conf

  # firmware-brcm80211 +rpt3 gives the Pi 3B the 43436s firmware (7.45.96.s1, for WPA3), which can't join a home
  # Wi-Fi on kernel 6.18.65 (RPi-Distro/firmware-nonfree#67): v0.21.5-os1 rolled back three nights in a row. The
  # board goes back to the Cypress 7.45.98 it ran before; -e fails the build if a package update drops that file.
  # ponytail: no WPA3 on a Pi 3B until #67 is fixed. At every kernel or firmware-brcm80211 update, try the 43436s
  # firmware on a Pi 3B (link it back by hand on a test mirror) and delete these lines once it joins.
  echo "Pinning the Pi 3B's Wi-Fi firmware..."
  ln -sf ../cypress/cyfmac43430-sdio.bin "/usr/lib/firmware/brcm/brcmfmac43430-sdio.raspberrypi,3-model-b.bin"
  [ -e "/usr/lib/firmware/brcm/brcmfmac43430-sdio.raspberrypi,3-model-b.bin" ]
}

# Sound and hardware video for modules (ARCHITECTURE #32): GStreamer's base plugins, and only the
# plugins of good and bad that play radio, TV (HLS with fMP4 or MPEG-TS segments, the Pi's H.264 decoder) and camera streams. The
# whole of good and bad is about 270 MB (bad alone pulls in ONNX, oneDNN and GTK); this is about 12 MB.
# autodetect (autoaudiosink): without it WebKit's web process crashes on any <audio> or <video>.
# python3-gi and the two GStreamer typelibs (about 3 MB): a module's video player runs on the system's
# Python with them (ARCHITECTURE #34); the app's own Python has no GStreamer bindings.
MEDIA_PLUGINS_GOOD="video4linux2 adaptivedemux2 isomp4 audioparsers mpg123 soup icydemux id3demux autodetect"
MEDIA_PLUGINS_BAD="videoparsersbad waylandsink faad mpegtsdemux"

step_media() {
  # Every library the copied plugins need (objdump -p, NEEDED; checked on a Pi 3, 2026-11-06; mpegtsdemux and
  # id3demux added 2026-11-14 from the 1.26.2 .debs: their libraries are libgstmpegts/codecparsers, already here), apart from
  # the base system's (libc, glib, OpenSSL, zlib): nothing here counts on another step having brought it
  apt-get install -y --no-install-recommends \
      gstreamer1.0-plugins-base gstreamer1.0-alsa gstreamer1.0-gl gstreamer1.0-tools \
      libgstreamer-plugins-bad1.0-0 libgudev-1.0-0 libv4l-0t64 libxml2 libsoup-3.0-0 libmpg123-0t64 libfaad2 \
      python3-gi gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0

  # ponytail: copied out of the .debs, so dpkg doesn't know these files. A mirror never runs apt and
  # each image builds from Debian's current packages, so nothing is missed; a new plugin is a new name above.
  local tmp plugin_dir=/usr/lib/aarch64-linux-gnu/gstreamer-1.0 p
  tmp=$(mktemp -d)
  (cd "$tmp" && apt-get download gstreamer1.0-plugins-good gstreamer1.0-plugins-bad)
  for deb in "$tmp"/*.deb; do dpkg-deb -x "$deb" "$tmp/x"; done
  for p in $MEDIA_PLUGINS_GOOD $MEDIA_PLUGINS_BAD; do
    install -m 0644 "$tmp/x$plugin_dir/libgst$p.so" "$plugin_dir/"
  done
  rm -rf "$tmp"

  # GStreamer skips a plugin whose library is missing; stop the build here rather than on a mirror.
  # video4linux2 is checked as a plugin: its decoder element only exists where /dev/video10 does.
  for p in $MEDIA_PLUGINS_GOOD $MEDIA_PLUGINS_BAD alsa playback; do
    GST_REGISTRY=/tmp/gst-check.bin gst-inspect-1.0 "$p" > /dev/null || { echo "GStreamer plugin $p doesn't load"; exit 1; }
  done
  rm -f /tmp/gst-check.bin
  python3 -c 'import gi; gi.require_version("Gst", "1.0"); from gi.repository import Gst' \
      || { echo "GStreamer's Python bindings don't load"; exit 1; }
}

# The screen's engine and launcher. WPE WebKit comes from Menturan/mirrordash-wpe: Debian sid's,
# rebuilt for trixie, whose own (2.48) gets no security fixes; the newest release, whatever it is.
# The launcher (scripts/screen/mirrordash-screen.c) is compiled against it here, and the compiler goes.
step_screen() {
  local base="https://github.com/Menturan/mirrordash-wpe/releases/latest/download" dir=/tmp/wpe
  mkdir -p "$dir" && cd "$dir"
  curl -fsSL --retry 3 -o SHA256SUMS "$base/SHA256SUMS"
  for deb in $(awk '{print $2}' SHA256SUMS | grep -E '^libwpewebkit-2\.0-(1|dev)_[^/]+\.deb$'); do
    curl -fsSL --retry 3 -o "$deb" "$base/$deb"
  done
  sha256sum --check --ignore-missing --strict SHA256SUMS
  apt-get install -y --no-install-recommends ./libwpewebkit-2.0-1_*.deb ./libwpewebkit-2.0-dev_*.deb gcc libc6-dev pkg-config

  local source=/opt/MirrorDash/scripts/screen/mirrordash-screen.c
  [ -f "$source" ] || { source="$dir/mirrordash-screen.c"; curl -fsSL -o "$source" "$GITHUB_RAW/scripts/screen/mirrordash-screen.c"; }
  # Warnings stop the build, but a call a newer WPE marks deprecated only warns: the image keeps building
  # on the newest WPE, and the warning in the log says what to move to.
  # shellcheck disable=SC2046  # pkg-config's flags are separate words
  gcc -std=c11 -O2 -Wall -Wextra -Werror -Wno-error=deprecated-declarations -o /usr/local/bin/mirrordash-screen "$source" \
      $(pkg-config --cflags --libs wpe-webkit-2.0 wpe-platform-2.0)
  apt-get purge -y --auto-remove libwpewebkit-2.0-dev gcc libc6-dev pkg-config
  cd / && rm -rf "$dir"
}

# Matter (ARCHITECTURE #35): matter.js is the one library that can be a Matter device and pair over Wi-Fi.
# Pure JavaScript (no native code), from matter/package-lock.json; npm is only needed to install it.
step_matter() {
  apt-get install -y --no-install-recommends nodejs npm
  local dir=/opt/mirrordash-matter f
  mkdir -p "$dir"
  for f in index.mjs package.json package-lock.json; do
    if [ -f "/opt/MirrorDash/matter/$f" ]; then cp "/opt/MirrorDash/matter/$f" "$dir/"; else curl -sSLf "$GITHUB_RAW/matter/$f" -o "$dir/$f"; fi
  done
  (cd "$dir" && npm ci --omit=dev --no-audit --no-fund)
  # Only the ES modules run: source maps, types, sources and the CommonJS copy are 124 of its 144 MB
  find "$dir/node_modules" \( -name '*.map' -o -name '*.d.ts' -o -name '*.d.cts' -o -name '*.d.mts' \) -delete
  find "$dir/node_modules" -type d \( -path '*/@matter/*/src' -o -path '*/@matter/*/dist/cjs' -o -path '*/@noble/*/src' \) -prune -exec rm -rf {} +
  apt-get purge -y npm && apt-get autoremove -y --purge
  node -e 'import("/opt/mirrordash-matter/node_modules/@matter/main/dist/esm/index.js")'  # stop the build here, not on a mirror
  put 0644 /etc/systemd/system/mirrordash-matter.service
}

step_setting_hostname() {
  echo "mirrordash" > /etc/hostname
  sed -i 's/127\.0\.1\.1.*/127.0.1.1\tmirrordash/' /etc/hosts

  echo "Unblocking Wi-Fi radio permanently..."
  # US until the mirror knows where it is: the time zone from Wi-Fi setup sets the real country
  raspi-config nonint do_wifi_country US 2>/dev/null || true
  rfkill unblock wifi 2>/dev/null || true

  # brcmfmac power save on Pi 3/4 stalls traffic for tens of seconds while staying associated
  echo "Disabling Wi-Fi power save..."
  mkdir -p /etc/NetworkManager/conf.d
  put 0644 /etc/NetworkManager/conf.d/mirrordash-wifi-powersave.conf

  echo "Enabling avahi-daemon service..."
  systemctl --root=/ enable avahi-daemon.service
  # Going from the setup hotspot to home Wi-Fi, avahi sees its own probe as a name conflict and
  # stays mirrordash-2.local until restarted, so mirrordash.local/admin breaks right after setup.
  mkdir -p /etc/NetworkManager/dispatcher.d
  put 0755 /etc/NetworkManager/dispatcher.d/50-mirrordash-avahi
  # A cable plugged in while the setup hotspot runs takes the hotspot down
  put 0755 /etc/NetworkManager/dispatcher.d/40-mirrordash-cable
}

step_configuring_nginx() {
  rm -f /etc/nginx/sites-enabled/default
  put 0644 /etc/nginx/sites-available/mirrordash
  ln -sf /etc/nginx/sites-available/mirrordash /etc/nginx/sites-enabled/mirrordash
  nginx -t

  echo "Enabling nginx service..."
  systemctl --root=/ enable nginx.service
}

step_configuring_console_login() {
  echo "Setting system to graphical target..."
  ln -fs /lib/systemd/system/graphical.target /etc/systemd/system/default.target

  echo "Setting up user 'pi' (password locked until the owner sets one)..."
  # Done here, not by Pi OS's userconf.txt on the first boot: the image's root is read-only from that
  # boot on (squashfs), so a user set up then would be gone at the next one.
  # No password everyone knows: pi logs in by itself (the kiosk), and turning SSH on in the admin page
  # sets the owner's own (features/settings/ssh.py).
  usermod -s /bin/bash -p '!' pi
  systemctl --root=/ disable userconfig.service
  # The rest of what Pi OS does once the user is set up (cancel-rename): its "SSH may not work" banner
  rm -f /etc/ssh/sshd_config.d/rename_user.conf
}

step_setting_up_wayland() {
  echo "Configuring labwc kiosk systemd service..."
  put 0644 /etc/systemd/system/labwc-kiosk.service
  systemctl --root=/ enable labwc-kiosk.service

  echo "Configuring seatd permissions for unprivileged Wayland access..."
  # Ensure seatd.service is explicitly enabled using offline mode to avoid container build D-Bus/PID 1 errors.
  systemctl --root=/ enable seatd.service

  # Configure seatd to use the 'video' group instead of 'seat' because the 'pi' user is
  # created on first boot and is not added to the 'seat' group by default, but is always in 'video'.
  mkdir -p /etc/systemd/system/seatd.service.d
  put 0644 /etc/systemd/system/seatd.service.d/group.conf

  # No right-click menu on the screen (it would open a terminal)
  mkdir -p "$PI_HOME/.config/labwc"
  cat << 'EOF' > "$PI_HOME/.config/labwc/rc.xml"
<?xml version="1.0"?><labwc_config><mouse><context name="Root"><mousebind button="Right" action="Press"><action name="None" /></mousebind></context></mouse></labwc_config>
EOF

  # Generate a 1-pixel transparent X11 cursor theme to permanently hide the mouse pointer in Wayland
  # The XCURSOR_THEME environment variable (set in labwc/environment below) tells the compositor
  # to use this theme instead of any system default, hiding the cursor at the compositor level.
  mkdir -p "$PI_HOME/.icons/empty/cursors"
  echo "WGN1chAAAAAAAAEAAQAAAAIA/f8gAAAAHAAAACQAAAACAP3/IAAAAAEAAAABAAAAAQAAAAAAAAAAAAAAMgAAAAAAAAA=" | base64 -d > "$PI_HOME/.icons/empty/cursors/left_ptr"
  # Symlink all other common cursor names to left_ptr to prevent fallbacks to default system cursor icons
  for c in default pointer hand hand1 hand2 wait watch text xterm cross crosshair help question_arrow; do
    ln -sf left_ptr "$PI_HOME/.icons/empty/cursors/$c"
  done
  cat << 'EOF' > "$PI_HOME/.icons/empty/index.theme"
[Icon Theme]
Name=empty
EOF
  echo "XCURSOR_THEME=empty" > "$PI_HOME/.config/labwc/environment"
  chown -R "$PI_USER:$PI_USER" "$PI_HOME/.config" "$PI_HOME/.icons"
  # Also the system's default theme, so anything that falls back to "default" gets no pointer either
  cp -r "$PI_HOME/.icons/empty" /usr/share/icons/empty
  mkdir -p /usr/share/icons/default
  printf '[Icon Theme]\nInherits=empty\n' > /usr/share/icons/default/index.theme

  echo "Configuring the screen's systemd service..."
  put 0644 /etc/systemd/system/screen-kiosk.service

  # labwc has no readiness notification, so start the screen when its Wayland socket appears
  # (otherwise it races labwc and finds no display).
  # PathExists re-triggers after labwc restarts, since BindsTo stops the screen with it.
  put 0644 /etc/systemd/system/screen-kiosk.path
  systemctl --root=/ disable screen-kiosk.service 2>/dev/null || true
  systemctl --root=/ enable screen-kiosk.path

  echo "Masking default getty and autologin on tty1 to prevent terminal login preemption..."
  systemctl --root=/ mask getty@tty1.service autologin@tty1.service
}

step_installing_app() {
  # Install uv globally (standalone binary) securely via release artifact
  echo "Downloading uv binary securely to /usr/local/bin..."
  # The newest $UV_SERIES.x release, from PyPI (uv's versions there are its GitHub tags; no API rate limit)
  local uv_version uv_tar=uv-aarch64-unknown-linux-gnu.tar.gz uv_dl
  uv_version=$(curl -sSLf --retry 3 https://pypi.org/pypi/uv/json | python3 -c 'import json, sys
s = sys.argv[1] + "."
v = [k for k, files in json.load(sys.stdin)["releases"].items() if k.startswith(s) and k[len(s):].isdigit() and files]
print(max(v, key=lambda k: int(k[len(s):])))' "$UV_SERIES")
  echo "uv $uv_version"
  # Checked against the checksum uv publishes with it: a broken or swapped download stops the build
  uv_dl=$(mktemp -d)
  curl -sSLf --retry 3 -o "$uv_dl/$uv_tar" "https://github.com/astral-sh/uv/releases/download/${uv_version}/${uv_tar}"
  curl -sSLf --retry 3 -o "$uv_dl/$uv_tar.sha256" "https://github.com/astral-sh/uv/releases/download/${uv_version}/${uv_tar}.sha256"
  (cd "$uv_dl" && sha256sum --check --strict "$uv_tar.sha256")
  tar -xzf "$uv_dl/$uv_tar" -C /usr/local/bin --strip-components=1 uv-aarch64-unknown-linux-gnu/uv
  rm -rf "$uv_dl"
  chmod +x /usr/local/bin/uv

  # Create app directory
  sudo -u "$PI_USER" HOME="$PI_HOME" mkdir -p "$PI_HOME/mirrordash"

  # Setup symlink structures (A/B venv layout & persistent data)
  sudo -u "$PI_USER" HOME="$PI_HOME" ln -sfT /storage/mirrordash/venv "$PI_HOME/mirrordash/.venv"
  sudo -u "$PI_USER" HOME="$PI_HOME" ln -sfT /storage/mirrordash/data "$PI_HOME/.mirrordash"

  # The clock module's newest release (it must be: a mirror offers the newest as an update): GitHub sends
  # /releases/latest on to its tag, so no API and no rate limit
  local CLOCK_REF
  CLOCK_REF=$(curl -fsSI --retry 3 https://github.com/Menturan/mirrordash-clock/releases/latest \
    | awk -F/ 'tolower($1) ~ /^location:/ {print $NF}' | tr -d '\r')
  [[ "$CLOCK_REF" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "No release of mirrordash-clock found: '$CLOCK_REF'"; exit 1; }

  # Create base_venv (Golden Copy), then install the app into it
  sudo -u "$PI_USER" HOME="$PI_HOME" CLOCK_REF="$CLOCK_REF" PATH="$PI_HOME/.local/bin:/usr/local/bin:/usr/bin:/bin" bash -e << 'EOF'
  cd "$HOME/mirrordash"

  echo 'Creating golden backup virtual environment base_venv...'
  rm -rf "$HOME/mirrordash/base_venv"
  uv venv --allow-existing --python 3.14 "$HOME/mirrordash/base_venv"

  # Image builds install the checked-out source so the image matches its tag;
  # a standalone run (no repo copy) falls back to the latest PyPI release.
  CORE_PKG=mirrordash
  CONSTRAINTS=()
  if [ -f /opt/MirrorDash/pyproject.toml ]; then
    echo 'Building MirrorDash wheel from the repository...'
    rm -rf "$HOME/mirrordash-dist"
    uv build --wheel --out-dir "$HOME/mirrordash-dist" /opt/MirrorDash
    CORE_PKG=$(ls "$HOME"/mirrordash-dist/mirrordash-*.whl)
    # The exact dependency versions from uv.lock (the ones CI tested), not whatever is newest today
    uv export --project /opt/MirrorDash --frozen --no-dev --no-emit-project --no-hashes \
      -o "$HOME/mirrordash-dist/constraints.txt"
    CONSTRAINTS=(-c "$HOME/mirrordash-dist/constraints.txt")
  fi

  echo "Installing $CORE_PKG and clock module ($CLOCK_REF) into golden venv..."
  uv pip install --python "$HOME/mirrordash/base_venv" "${CONSTRAINTS[@]}" "$CORE_PKG" "git+https://github.com/Menturan/mirrordash-clock.git@${CLOCK_REF}"
  rm -rf "$HOME/mirrordash-dist"
EOF

  # Download or copy launch.sh and loading.html
  if [ -f "/opt/MirrorDash/scripts/launch.sh" ]; then
    echo "Copying launch.sh and loading.html from local repository..."
    cp "/opt/MirrorDash/scripts/launch.sh" "$PI_HOME/mirrordash/launch.sh"
    cp "/opt/MirrorDash/mirrordash_core/static/loading.html" "$PI_HOME/mirrordash/loading.html"
  else
    echo "Downloading launch.sh and loading.html from GitHub..."
    curl -sSLf "$GITHUB_RAW/scripts/launch.sh" -o "$PI_HOME/mirrordash/launch.sh"
    curl -sSLf "$GITHUB_RAW/mirrordash_core/static/loading.html" -o "$PI_HOME/mirrordash/loading.html"
  fi
  chmod +x "$PI_HOME/mirrordash/launch.sh"
  chown -R "$PI_USER:$PI_USER" "$PI_HOME/mirrordash"
}

step_passwordless_sudo() {
  # The stock Pi OS image gives pi unrestricted sudo; every module runs as pi, so only the scoped rules below may stay
  rm -f /etc/sudoers.d/010_pi-nopasswd
  gpasswd -d pi sudo || true
  put 0440 /etc/sudoers.d/mirrordash
  # Settings → Reset mirror (the sudo rule above allows exactly this, with --yes)
  put 0755 /usr/local/bin/mirrordash-factory-reset
  # Settings → SSH sets pi's password through this, never through chpasswd itself
  put 0755 /usr/local/bin/mirrordash-pi-password
  # Time zone → Wi-Fi country: sudo allows this wrapper (which checks the code), never raspi-config itself
  put 0755 /usr/local/bin/mirrordash-wifi-country
  # The screen brightness is a file the video group may write, not a sudo rule
  put 0644 /etc/udev/rules.d/90-mirrordash-backlight.rules
  # Wi-Fi and the setup hotspot: NetworkManager lets pi through polkit, not a sudo rule
  put 0644 /etc/polkit-1/rules.d/50-mirrordash-networkmanager.rules
  visudo -cf /etc/sudoers.d/mirrordash
}

step_gpio_helper() {
  # Root-owned helper the admin page calls (via sudo) to set which sensors/inputs use which pins.
  # It only writes a managed block of device-tree overlays to config.txt; the firmware applies
  # them at the next boot (overlays applied at boot can't be swapped safely at runtime).
  put 0755 /usr/local/bin/mirrordash-gpio-overlays
}

step_usb() {
  # Power → USB: on a Pi 1, 2, 3 and Zero the admin page can turn the USB ports off (and a Pi 3's
  # Ethernet with them), which stops ~8000 interrupts a second and the hub's power draw. The setting
  # is a file on /storage; this service applies it at every boot (the sudo rule allows on and off).
  put 0755 /usr/local/bin/mirrordash-usb
  put 0644 /etc/systemd/system/mirrordash-usb.service
  systemctl --root=/ enable mirrordash-usb.service
}

step_watchdog_boot_optimization() {
  # The hardware watchdog is already on: Raspberry Pi OS ships RuntimeWatchdogSec=1m as a drop-in
  # (/usr/lib/systemd/system.conf.d/40-rpi-enable-watchdog.conf).

  # No apt in the background: the app updates itself, and a new OS comes as a RAUC bundle (step_ab_updates).
  # These timers only downloaded package lists, writing to the system disk for nothing.
  systemctl --root=/ mask apt-daily.timer apt-daily-upgrade.timer

  # Suppress splash, boot delay, Bluetooth, allocate gpu memory in config.txt
  if ! grep -q "disable_splash=1" /boot/firmware/config.txt; then
    cat << 'EOF' >> /boot/firmware/config.txt

# --- MirrorDash Hardware Hardening ---
[all]
disable_splash=1
boot_delay=0
dtoverlay=disable-bt
EOF
  fi
  # An empty GPIO block, last in the file and always the same size, so the admin page's devices are written
  # over in place from the first save on: no new file on the boot partition (mirrordash-gpio-overlays, #58)
  /usr/local/bin/mirrordash-gpio-overlays

  # Silence kernel logs in cmdline.txt: replace console=tty1 with console=tty3, remove auto-resize parameters, and append quiet/splash options
  if [ -f /boot/firmware/cmdline.txt ]; then
    echo "Parsing and optimizing /boot/firmware/cmdline.txt..."
    read -r -a current_opts < /boot/firmware/cmdline.txt

    declare -a new_opts
    for opt in "${current_opts[@]}"; do
      # "resize" makes the initramfs (resize_early) grow the root over the whole card, leaving no
      # room for the data partition. Also drop legacy console settings.
      if [[ "$opt" == "resize" || "$opt" == init=*init_resize.sh || "$opt" == console=* ]]; then
        continue
      fi
      new_opts+=("$opt")
    done

    declare -a target_opts=(
      "console=tty3"
      "loglevel=0"
      "quiet"
      "splash"
      "systemd.show_status=false"
      "vt.global_cursor_default=0"
      "plymouth.ignore-serial-consoles"
      "logo.nologo"
      # A kernel panic, or a root the initramfs can't find, restarts the mirror instead of halting it
      "panic=10"
      # The Pi's firmware adds cgroup_disable=memory: without the memory controller the module host's
      # MemoryMax does nothing (seen on the Pi 3B test mirror, ARCHITECTURE #41)
      "cgroup_enable=memory"
    )
    # Image builds: the root is a squashfs (build_image.sh) under a RAM overlay, from the first boot on.
    # recurse=0 overlays only /: by default overlayroot also puts every fstab mount (/storage!) on the
    # RAM overlay, losing settings and Wi-Fi at reboot. The image's machine-id is "uninitialized", so
    # systemd would treat every boot as the first: enable every unit Debian's presets name (SSH,
    # systemd-networkd, Cog without its path unit...) and rerun the first-boot units (new SSH keys).
    # Nothing in the image needs a first boot, so there is none.
    # rootdelay=20: how long the initramfs waits for the root partition (initramfs-tools' default is
    # 180 s). The SD card shows up within a couple of seconds; if the root still isn't there, a new OS
    # version is broken, and panic=10 then restarts the mirror into the previous one (A/B, tryboot)
    # after about half a minute instead of more than three.
    if [ -n "${BUILDING_IMAGE:-}" ]; then
      target_opts+=("rootfstype=squashfs" "overlayroot=tmpfs:recurse=0" "systemd.condition_first_boot=false" "rootdelay=20")
    fi

    # Each wanted option replaces the one of the same name (the part before =), or is added
    for target in "${target_opts[@]}"; do
      key="${target%%=*}"
      found=0
      for i in "${!new_opts[@]}"; do
        if [[ "${new_opts[i]%%=*}" == "$key" ]]; then
          new_opts[i]="$target"
          found=1
          break
        fi
      done
      if [ "$found" -eq 0 ]; then
        new_opts+=("$target")
      fi
    done

    # A Wi-Fi country from the start (00: the world's rules, as with none), so setting the real one keeps
    # the line's length and mirrordash-wifi-country writes it over in place (#58); one already set stays
    if [[ " ${new_opts[*]} " != *" cfg80211.ieee80211_regdom="* ]]; then
      new_opts+=("cfg80211.ieee80211_regdom=00")
    fi

    echo "${new_opts[*]}" > /boot/firmware/cmdline.txt
  fi
}

step_plymouth_splash() {
  # Our own small theme instead of a patched copy of Raspberry Pi's "pix" theme: pix never draws
  # its image in shutdown mode, and it scales a large splash down (blurry) on smaller screens.
  # The script is pix.script with as few changes as possible (same calls Raspberry Pi ships).
  # Plymouth is never required for booting: a broken theme only means a black screen meanwhile.
  local THEME=/usr/share/plymouth/themes/mirrordash
  mkdir -p "$THEME"

  cat << 'EOF' > "$THEME/mirrordash.plymouth"
[Plymouth Theme]
Name=MirrorDash
Description=MirrorDash boot splash
ModuleName=script

[script]
ImageDir=/usr/share/plymouth/themes/mirrordash
ScriptFile=/usr/share/plymouth/themes/mirrordash/mirrordash.script
EOF

  # mirrordash.script = pix.script with: black background, one image per mode (boot, reboot,
  # shutdown) drawn in every mode, no status text, and the image slowly breathing (opacity only)
  # so a long boot never looks frozen. No comments inside, like pix.script.
  cat << 'EOF' > "$THEME/mirrordash.script"
Window.SetBackgroundTopColor(0, 0, 0);
Window.SetBackgroundBottomColor(0, 0, 0);

screen_width = Window.GetWidth();
screen_height = Window.GetHeight();

image_file = "splash.png";
if (Plymouth.GetMode() == "shutdown")
{
	image_file = "shutdown.png";
}
if (Plymouth.GetMode() == "reboot")
{
	image_file = "restart.png";
}
theme_image = Image(image_file);
image_width = theme_image.GetWidth();
image_height = theme_image.GetHeight();

scale_x = image_width / screen_width;
scale_y = image_height / screen_height;

if (scale_x > 1 || scale_y > 1)
{
	if (scale_x > scale_y)
	{
		resized_image = theme_image.Scale (screen_width, image_height / scale_x);
		image_x = 0;
		image_y = (screen_height - ((image_height  * screen_width) / image_width)) / 2;
	}
	else
	{
		resized_image = theme_image.Scale (image_width / scale_y, screen_height);
		image_x = (screen_width - ((image_width  * screen_height) / image_height)) / 2;
		image_y = 0;
	}
}
else
{
	resized_image = theme_image.Scale (image_width, image_height);
	image_x = (screen_width - image_width) / 2;
	image_y = (screen_height - image_height) / 2;
}

sprite = Sprite (resized_image);
sprite.SetPosition (image_x, image_y, -100);

breath.angle = 0;
fun refresh_callback ()
{
	breath.angle += ((2 * 3.14) / 50) * 0.4;
	opacity = (Math.Cos(breath.angle) + 1) / 2;
	opacity *= 1 - 0.5;
	opacity += 0.5;
	sprite.SetOpacity (opacity);
}
Plymouth.SetRefreshFunction (refresh_callback);
EOF

  # Boot images (rendered by scripts/render_boot_images.py)
  local img
  for img in splash.png restart.png shutdown.png; do
    if [ -f "/opt/MirrorDash/mirrordash_core/static/$img" ]; then
      cp "/opt/MirrorDash/mirrordash_core/static/$img" "$THEME/$img"
    else
      curl -sSLf "$GITHUB_RAW/mirrordash_core/static/$img" -o "/tmp/$img"
      mv "/tmp/$img" "$THEME/$img"
    fi
  done

  # Register our theme (initrd will be fully rebuilt later in step_system_cleanup)
  plymouth-set-default-theme mirrordash
}

step_time_wait_sync() {
  systemctl --root=/ enable systemd-time-wait-sync.service
}

step_wifi_captive_portal() {
  put 0755 /usr/local/bin/mirrordash-wifi-check.sh

  # Captive portal DNS: NetworkManager's dnsmasq reads this directory only for shared (hotspot)
  # connections, never on the home network. Every name answers with the mirror, so the phone's
  # connectivity check (captive.apple.com, connectivitycheck.gstatic.com, ...) reaches the app,
  # gets redirected, and the phone shows "Sign in to network" by itself.
  mkdir -p /etc/NetworkManager/dnsmasq-shared.d
  echo 'address=/#/10.42.0.1' > /etc/NetworkManager/dnsmasq-shared.d/mirrordash-captive.conf

  put 0644 /etc/systemd/system/mirrordash-wifi-fallback.service
  systemctl --root=/ enable mirrordash-wifi-fallback.service

  # Every 3 minutes: the hotspot tries the saved Wi-Fi again, and a Wi-Fi gone for good starts it
  put 0644 /etc/systemd/system/mirrordash-wifi-watch.service
  put 0644 /etc/systemd/system/mirrordash-wifi-watch.timer
  systemctl --root=/ enable mirrordash-wifi-watch.timer
}

step_systemd_service() {
  put 0644 /etc/systemd/system/mirrordash.service
  systemctl --root=/ enable mirrordash.service

  # Restart=always only helps when a process dies. This catches the two that hang alive: an app that
  # no longer answers, and a kiosk whose page stopped (a crashed or frozen WebKit keeps its window).
  # ponytail: found after ~6 minutes, not seconds; the upgrade is WatchdogSec= + sd_notify from the app.
  mkdir -p /usr/local/lib/mirrordash
  put 0755 /usr/local/lib/mirrordash/app-watch
  put 0644 /etc/systemd/system/mirrordash-app-watch.service
  put 0644 /etc/systemd/system/mirrordash-app-watch.timer
  systemctl --root=/ enable mirrordash-app-watch.timer

  # The last good time, kept on /storage: no clock battery, and the root forgets (clock script)
  put 0755 /usr/local/lib/mirrordash/clock
  put 0644 /etc/systemd/system/mirrordash-clock.service
  put 0644 /etc/systemd/system/mirrordash-clock-save.service
  put 0644 /etc/systemd/system/mirrordash-clock-save.timer
  systemctl --root=/ enable mirrordash-clock.service mirrordash-clock-save.timer

  # A power cut (the mirror went off without shutting down) as a saved log, for the admin page's bell
  put 0755 /usr/local/lib/mirrordash/power-watch
  put 0644 /etc/systemd/system/mirrordash-power-watch.service
  systemctl --root=/ enable mirrordash-power-watch.service

  # Nightly updates, when Settings → Updates has them on (the app decides what to install)
  put 0644 /etc/systemd/system/mirrordash-auto-update.service
  put 0644 /etc/systemd/system/mirrordash-auto-update.timer
  systemctl --root=/ enable mirrordash-auto-update.timer
}

step_repart_service() {
  echo "Creating MBR partition expander script..."
  put 0755 /usr/local/bin/mirrordash-repart.sh

  echo "Configuring mirrordash-repart.service..."
  put 0644 /etc/systemd/system/mirrordash-repart.service

  systemctl --root=/ enable mirrordash-repart.service
}

step_storage_hydration() {
  put 0755 /usr/local/bin/mirrordash-hydrate.sh

  # The system log (journal) lives in RAM only, so nothing is written to the SD card all day and it
  # doesn't wear out. The price: after a restart the log is gone. So when an update fails, this saves
  # a copy of the relevant part to /storage/mirrordash/logs/ right then (admin page → Logs). Called by
  # mirrordash-save-trial-log.service (a failed OS trial boot), the app (a failed OS install) and
  # launch.sh (an app update that was rolled back).
  mkdir -p /usr/local/lib/mirrordash
  put 0755 /usr/local/lib/mirrordash/save-log
  # A storage partition that can't be mounted even after e2fsck -y: hydrate copies the newest backups off it
  # with this before it rebuilds the partition (ARCHITECTURE #58)
  put 0755 /usr/local/lib/mirrordash/storage-rescue

  put 0644 /etc/ssh/sshd_config.d/mirrordash-hostkeys.conf
  # root only by a key file on p1 (ARCHITECTURE #60)
  put 0644 /etc/ssh/sshd_config.d/mirrordash-root.conf
  mkdir -p /etc/systemd/system/ssh.service.d
  put 0644 /etc/systemd/system/ssh.service.d/mirrordash.conf

  put 0644 /etc/systemd/system/mirrordash-storage-init.service
  systemctl --root=/ enable mirrordash-storage-init.service
}

step_dev_logging() {
  # Developer logging: while it is on, the whole system log is kept on /storage across restarts, to
  # find out why something went wrong (a Wi-Fi that drops, an update that fails). It's off by default:
  # Pi OS keeps the log in RAM only (Storage=volatile), so nothing is written to the SD card all day.
  # Turned on from the admin page (Settings → Developer), it switches itself off after 7 days, since a
  # forgotten switch would keep writing to the card for years. The mechanism is journald's own:
  #   * a drop-in in /run (gone at every restart, so this script puts it back while it's on) sets
  #     Storage=persistent; its name sorts after Pi OS's own 40-... file, so it wins;
  #   * /var/log/journal, where a persistent journal lives, is bind-mounted from /storage.
  # Each start has its own machine-id here (the image's is "uninitialized"), and journald keeps one
  # folder per machine-id and only trims its own, so this script keeps the total under its cap by
  # deleting the oldest starts' folders. Reading them all back needs `journalctl -m` (merge).
  put 0755 /usr/local/bin/mirrordash-dev-logging

  # At every boot once /storage is there, and every hour (that's when the 7 days run out)
  put 0644 /etc/systemd/system/mirrordash-dev-logging.service
  put 0644 /etc/systemd/system/mirrordash-dev-logging.timer
  systemctl --root=/ enable mirrordash-dev-logging.timer

  # The admin page turns it on and off (features/settings/dev_logging.py): these exact commands only
  put 0440 /etc/sudoers.d/mirrordash-dev-logging
  visudo -cf /etc/sudoers.d/mirrordash-dev-logging
}

step_ab_updates() {
  # A/B OS updates: a new OS version (kernel, Pi OS, this setup) is installed while the mirror runs,
  # into the half of the card that isn't in use, and kept only if the mirror works with it.
  #
  # The card (made by build_image.sh; the first boot adds p6 and p7, see mirrordash-repart.sh):
  #   p1  autoboot  bootcode.bin, start.elf, fixup.dat + autoboot.txt: which boot partition to use
  #   p2  boot A    kernel, initramfs, config.txt, cmdline.txt (root=...-05)    } slot A
  #   p5  root A    the squashfs root                                           }
  #   p3  boot B    the same for slot B (root=...-06)                           } slot B
  #   p6  root B                                                                }
  #   p7  /storage  settings, Wi-Fi, the app: shared by both slots
  #
  # How an update goes (the parts are below):
  #   1. RAUC (the update tool, rauc.io) checks the bundle's signature against /etc/rauc/ca.cert.pem and
  #      writes its boot and root images into the slot that isn't running.
  #   2. RAUC then asks rauc-bootloader to make that slot boot ("set-primary"). rauc-bootloader points
  #      the new boot partition at its own root, copies the Wi-Fi country and the GPIO settings over
  #      from the running one, and sets the firmware's one-time "tryboot" flag. If any of that fails,
  #      RAUC reports the install as failed and the mirror keeps booting the old slot.
  #   3. At the next restart the firmware boots the [tryboot] partition in autoboot.txt (the new slot)
  #      once; any restart after that boots the old slot again, unless step 4 made the new one permanent.
  #   4. On that trial boot, mirrordash-mark-good waits for the network and the app. When both are
  #      fine it makes the new slot permanent (swaps the partitions in autoboot.txt). If not, it
  #      restarts the mirror, which then comes back on the old slot. A kernel that doesn't start or a
  #      missing root restart it too (panic=10, rootdelay=20, the hardware watchdog).
  #
  # ponytail: only image builds; a Pi set up by hand has one root and keeps updating through new images.
  if [ -z "${BUILDING_IMAGE:-}" ]; then
    echo "Not an image build — no A/B OS updates."
    return 0
  fi

  # rauc is the command; rauc-service the background service it talks to (over D-Bus) to install and
  # to mark a slot good. Neither marks a slot good by itself: only mirrordash-mark-good does that.
  apt-get install -y --no-install-recommends rauc rauc-service

  # Bundles are signed by the build (build_image.sh, key in the RAUC_KEY secret); RAUC installs only
  # what this certificate's key signed. The certificate is public; the key is not in the repository.
  mkdir -p /etc/rauc
  cp /opt/MirrorDash/scripts/rauc/cert.pem /etc/rauc/ca.cert.pem

  # Which partitions make up each slot. RAUC installs both images of a slot together: a boot slot
  # names its root slot as "parent". bootname is the name the bootloader backend uses (A or B).
  # The devices are fixed: MirrorDash boots from the SD card, which is always mmcblk0.
  put 0644 /etc/rauc/system.conf

  mkdir -p /usr/local/lib/mirrordash
  put 0755 /usr/local/lib/mirrordash/rauc-bootloader
  put 0755 /usr/local/lib/mirrordash/rauc-pre-install

  # p1 holds the Pi 3's firmware (bootcode.bin, start.elf, fixup.dat) and autoboot.txt. On a Pi 3 it
  # is p1's start.elf that boots the chosen slot, so the firmware files in the slots are never used
  # there: without this, a Pi 3 would keep the firmware it was flashed with while every system update
  # brings a newer kernel (Pi OS ships the two as a pair). update-p1 renews p1 from the slot that is
  # running, once a trial boot has proven it (mirrordash-mark-good, below), and only when the files
  # differ. It never overwrites the p1 in use: the image left 32 MiB empty after p1 (build_image.sh),
  # so the new p1 is built there and then the MBR's p1 entry is moved over in one 512-byte write.
  # Not RAUC's "boot-mbr-switch" slot type: it writes p1 from the bundle, autoboot.txt included, and
  # so forgets which slot is the good one.
  put 0755 /usr/local/lib/mirrordash/update-p1

  # Step 4 above: keep a new OS version only if the mirror works with it. On a normal boot, and on a
  # trial boot started by hand, the ExecCondition is false and nothing runs. On the trial boot of the
  # slot RAUC activated last (after installing it), each ExecStart must succeed in turn:
  #   curl:      github.com answers within 5 minutes: the internet, not just a connection. nm-online
  #              counts the setup hotspot as online, so an OS whose Wi-Fi can't join the home network
  #              (the hotspot comes up instead) was kept, and the mirror could never fetch the update
  #              that fixes it. github.com is where the next update comes from (no API rate limit).
  #   curl:      the app answers /health?trial=1 with 200: as itself, not in Safe mode (whose answer would
  #              get a system kept that the app's own environment doesn't start on), and with the screen's
  #              page loaded unless the screen is off: a system with a black screen is no mirror. curl
  #              retries itself every 5 s, up to 5 minutes.
  #   rauc:     mark this slot good, which makes it the one that boots (rauc-bootloader set-state)
  #   update-p1: renew p1's firmware if it changed (never undoes the update when it fails)
  # If one fails, OnFailure starts mirrordash-save-trial-log: it saves this boot's log (the RAM log
  # is gone after a restart) and restarts the mirror. The tryboot flag is gone by then, so it boots
  # the old slot. The app's own admin page then says the update didn't start (features/updates).
  put 0644 /etc/systemd/system/mirrordash-mark-good.service
  systemctl --root=/ enable mirrordash-mark-good.service

  # The leading "-" lets the restart happen even if saving the log fails, and FailureAction restarts
  # the mirror if this unit itself fails some other way. Either way it ends up on the old slot.
  put 0644 /etc/systemd/system/mirrordash-save-trial-log.service

  # /boot/firmware is the boot partition the firmware started from: p2 (slot A) or p3 (slot B).
  # fstab can't say which, since both slots share this root image, so a systemd generator (a script
  # systemd runs very early at every boot) writes the mount from what the firmware reports.
  # The app writes the Wi-Fi country and the GPIO settings there, for the slot that is running.
  mkdir -p /etc/systemd/system-generators
  put 0755 /etc/systemd/system-generators/mirrordash-bootslot

  # fstab: p1 (autoboot.txt) goes to /boot/autoboot instead of /boot/firmware, which the generator
  # above mounts. The root line goes: the root is whichever of p5/p6 the kernel got in root=, and
  # overlayroot mounts it (an fstab line for p2 would name the boot partition of slot A).
  mkdir -p /boot/autoboot
  sed -i -e 's|\s/boot/firmware\s| /boot/autoboot |' -e '/\s\/\s/d' /etc/fstab
  # /storage is always the SD card's p7 here, named so rather than by its label: an old mirror's card in a
  # USB reader carries the same label, and its partition must never be mounted, repaired or formatted as
  # this mirror's (mirrordash-hydrate.sh does the same)
  sed -i 's|^LABEL=mirrordash-data\s|/dev/mmcblk0p7  |' /etc/fstab

  # The admin page installs OS updates (features/updates/service.py: update_os): it downloads the
  # bundle to this one file and has RAUC install it. RAUC installs only bundles signed with our key.
  put 0440 /etc/sudoers.d/mirrordash-rauc
  visudo -cf /etc/sudoers.d/mirrordash-rauc
}

# The modules run apart from the core, each as a user of its own, in their own sandbox (ARCHITECTURE #41)
step_module_host() {
  echo "Creating the modules' user..."
  # A fixed id: /storage keeps the modules' folder across OS updates, and the next image's user must own it
  getent group mirrordash-mod >/dev/null || groupadd --system --gid 960 mirrordash-mod
  id mirrordash-mod >/dev/null 2>&1 || useradd --system --uid 960 --gid mirrordash-mod \
    --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin mirrordash-mod
  # Modules may use I2C, SPI and sound playback (the unit allows only those devices); GPIO pins they get
  # from the core, never the gpio group (a whole chip). pi (the core) reaches the host's socket and the
  # modules' folder (backups) through the modules' group
  for group in i2c spi audio; do
    if getent group "$group" >/dev/null; then usermod -aG "$group" mirrordash-mod; fi
  done
  usermod -aG mirrordash-mod pi
  put 0644 /etc/udev/rules.d/90-mirrordash-i2c.rules
  put 0644 /etc/udev/rules.d/72-mirrordash-sound.rules
  put 0644 /etc/systemd/system/mirrordash-modules.service
  systemctl --root=/ enable mirrordash-modules.service
  put 0755 /usr/local/bin/mirrordash-module-network

  # The host may not reach the home network, the router (usually the DNS server) included: names go
  # through systemd-resolved's stub on 127.0.0.53, which it may reach. The last apt package with a
  # download: installing it points /etc/resolv.conf at that stub, which doesn't answer in this build.
  # nftables: mirrordash-module-network keeps each module's home-network address to its own user.
  echo "Installing systemd-resolved and nftables..."
  apt-get install -y --no-install-recommends systemd-resolved nftables
  put 0644 /etc/systemd/resolved.conf.d/mirrordash.conf
  systemctl --root=/ enable systemd-resolved.service
}

step_first_boot_lock() {
  # On the locked root, / is an overlay that can't be remounted: systemd-remount-fs fails, and is
  # retried (and fails) every time a unit starts. Nothing to remount there, so skip it.
  mkdir -p /etc/systemd/system/systemd-remount-fs.service.d
  put 0644 /etc/systemd/system/systemd-remount-fs.service.d/mirrordash.conf
  # Swap in compressed RAM only: the default zram+file puts a swap file on the root partition,
  # which is a RAM overlay once locked (and needs systemd-remount-fs).
  # This setting is read by Pi OS's rpi-swap. If a new Pi OS drops it, the setting would silently do
  # nothing (and a swap file would land on the RAM overlay), so stop the build instead.
  if [ ! -e /usr/lib/systemd/system-generators/rpi-swap-generator ]; then
    echo "Error: Pi OS's rpi-swap is gone; swap needs setting up another way (step_first_boot_lock)." >&2
    exit 1
  fi
  mkdir -p /etc/rpi/swap.conf.d
  put 0644 /etc/rpi/swap.conf.d/mirrordash.conf

  # ponytail: a run straight on a Pi (no BUILDING_IMAGE) stays unlocked; real images come from build_image.sh.
  if [ -z "${BUILDING_IMAGE:-}" ]; then
    echo "Not an image build — skipping the lock."
    return 0
  fi

  # Image builds are locked from the first boot: the root is a squashfs and cmdline.txt has overlayroot
  # (step_watchdog_boot_optimization). cloud-init would see a new machine every boot (its state is on
  # the RAM overlay) and set it up again; Pi OS's seed files on the boot partition are empty anyway.
  touch /etc/cloud/cloud-init.disabled
  # Pi OS grows the root over the card on its first boot (rpi-resize.service). The service itself is
  # skipped here (no first boot), but it still pulls in systemd-growfs-root, which fails on the
  # overlay root at every boot. The card is laid out by mirrordash-repart.sh instead.
  # Masking a unit that doesn't exist succeeds silently, so a renamed one is caught here.
  if [ ! -e /usr/lib/systemd/system/rpi-resize.service ]; then
    echo "Error: Pi OS's rpi-resize.service is gone or renamed; find what grows the root now and turn it off." >&2
    exit 1
  fi
  systemctl --root=/ mask rpi-resize.service
}

step_system_cleanup() {
  echo "Restoring update-initramfs diversion..."
  rm -f /usr/sbin/update-initramfs || true
  dpkg-divert --local --rename --remove /usr/sbin/update-initramfs || true

  echo "Rebuilding initramfs to embed plymouth and kernel updates..."
  sed -i 's/^MODULES=.*/MODULES=most/' /etc/initramfs-tools/initramfs.conf
  # The root is a squashfs in image builds, and it's a module in Pi OS's kernels
  grep -qx squashfs /etc/initramfs-tools/modules || echo squashfs >> /etc/initramfs-tools/modules
  
  # Temporarily mask the root filesystem in fstab so mkinitramfs doesn't crash trying to probe it
  cp /etc/fstab /etc/fstab.bak
  trap 'mv -f /etc/fstab.bak /etc/fstab 2>/dev/null || true' EXIT ERR INT TERM
  sed -i '/ \/ /s/^/#/' /etc/fstab
  # ponytail: a non-zero exit is tolerated (it crashed under nspawn before); build_image.sh instead
  # checks the result: overlayroot, squashfs and the boot theme must be inside the initramfs.
  # -c -k all: every installed kernel gets its own. -u only rebuilds the ones that exist already, and
  # a kernel installed above (update-initramfs was switched off then) has none yet.
  update-initramfs -c -k all || echo "Warning: update-initramfs exited with a non-zero status"
  mv /etc/fstab.bak /etc/fstab
  trap - EXIT ERR INT TERM

  echo "Cleaning up build policies and caches..."
  rm -f /usr/sbin/policy-rc.d
  apt-get clean
  rm -rf /var/lib/apt/lists/*

  echo "Pruning package manager caches..."
  purge_installed man-db vim-tiny nano wireless-tools
  apt-get clean
  apt-get autoremove -y
  # Pi OS Lite's remote access and camera apps: the mirror has neither a use for them nor a camera
  purge_installed rpi-connect-lite 'rpicam-apps*' 'librpicam-app*' 'libcamera*'
  # Pi OS Lite's compiler (kept by dpkg-dev's recommends after step_screen's purge), whatever its version
  # (gcc-14 in trixie; not gcc-14-base, which libgcc-s1 needs), its bleeding-edge firmware tool and a
  # Matroska editor with Qt: ~200 MB nothing on a mirror uses. binutils stays: rpi-eeprom (a Pi 4/5's
  # bootloader updates) depends on it.
  purge_installed dpkg-dev 'gcc-[0-9][0-9]' 'cpp-[0-9][0-9]' 'libgcc-[0-9][0-9]-dev' rpi-update mkvtoolnix

  echo "Removing heavy UI assets..."
  rm -rf /usr/share/icons/Adwaita
  rm -rf /usr/share/icons/hicolor
  rm -rf /usr/share/backgrounds/*
  rm -rf /usr/share/doc/*
  rm -rf /usr/share/man/*

  echo "Pruning temporary directories and system caches..."
  rm -rf /tmp/* /var/tmp/*
  rm -rf /root/.cache /home/pi/.cache
  rm -rf /var/lib/apt/lists/*
  rm -rf /home/pi/.local/share/uv/cache
  rm -rf /root/.local/share/uv/cache

  echo "Purging unnecessary firmware..."
  rm -rf /lib/firmware/amdgpu
  rm -rf /lib/firmware/radeon
  rm -rf /lib/firmware/nvidia
  rm -rf /lib/firmware/intel
  rm -rf /lib/firmware/mellanox
  rm -rf /lib/firmware/iwlwifi*

  echo "Truncating system logs and journals..."
  find /var/log -type f -exec truncate -s 0 {} \; 2>/dev/null || true
  journalctl --vacuum-time=1s 2>/dev/null || true

  # What the image has, to look at when something breaks and diff against an older build;
  # build_image.sh ships it next to the image (mirrordash-os-*.packages.txt).
  echo "Writing the package list..."
  mkdir -p /usr/share/mirrordash
  { echo "# apt"; dpkg-query -W -f='${Package} ${Version}\n'
    echo "# uv"; uv --version
    echo "# python"; uv pip freeze --python "$PI_HOME/mirrordash/base_venv"
  } > /usr/share/mirrordash/packages.txt

  echo "Clearing bash and execution histories..."
  rm -f /root/.bash_history /home/pi/.bash_history
  history -c 2>/dev/null || true
}
# --- Execution ---

START_TIME_TOTAL=$SECONDS

run_step "1" "expanding_partition" "Expanding Partition & Setting up Persistent Storage" step_expanding_partition
run_step "2" "installing_packages" "Updating and Installing APT Packages" step_installing_packages
run_step "2b" "media" "Installing the Media Stack (GStreamer)" step_media
run_step "2c" "matter" "Installing the Matter Node" step_matter
run_step "2d" "screen" "Installing the Screen (WPE WebKit and Its Launcher)" step_screen
run_step "3" "setting_hostname" "Setting Hostname & Enabling mDNS" step_setting_hostname
run_step "4" "configuring_nginx" "Configuring nginx Reverse Proxy" step_configuring_nginx
run_step "5" "configuring_console_login" "Configuring Console Auto-Login" step_configuring_console_login
run_step "6" "setting_up_wayland" "Setting up Wayland Auto-launch & Kiosk Config" step_setting_up_wayland
run_step "7" "installing_app" "Installing uv & MirrorDash App" step_installing_app
run_step "8" "passwordless_sudo" "Setting up Passwordless Sudo" step_passwordless_sudo
run_step "8b" "gpio_helper" "Installing GPIO Overlay Helper" step_gpio_helper
run_step "8c" "usb" "Installing the USB Switch" step_usb
run_step "9" "watchdog_boot_optimization" "Enabling Watchdog & Optimizing Boot" step_watchdog_boot_optimization
run_step "10" "plymouth_splash" "Configuring Plymouth Splash Screen" step_plymouth_splash
run_step "11" "time_wait_sync" "Enabling systemd-time-wait-sync" step_time_wait_sync
run_step "12" "wifi_captive_portal" "Creating WiFi Fallback Captive Portal Script & Service" step_wifi_captive_portal
run_step "13" "systemd_service" "Creating MirrorDash Background Service" step_systemd_service
run_step "15" "repart_service" "Creating MBR Repart Service" step_repart_service
run_step "16" "storage_hydration" "Creating First-Boot Storage Hydration Service" step_storage_hydration
run_step "16a" "dev_logging" "Setting up Developer Logging" step_dev_logging
run_step "16b" "ab_updates" "Setting up A/B OS Updates (RAUC)" step_ab_updates
run_step "16c" "module_host" "Setting up the Module Host and Its Sandbox" step_module_host
run_step "17" "first_boot_lock" "Locking the Root (OverlayFS)" step_first_boot_lock
run_step "18" "system_cleanup" "Performing System Cleanup" step_system_cleanup

END_TIME_TOTAL=$SECONDS
DURATION_TOTAL=$((END_TIME_TOTAL - START_TIME_TOTAL))
minutes=$((DURATION_TOTAL / 60))
seconds=$((DURATION_TOTAL % 60))

echo "=========================================================="
echo " MirrorDash setup successfully completed in ${minutes}m ${seconds}s!"
echo " Recommended: Reboot the Raspberry Pi to test components."
echo " Run: sudo reboot"
echo "=========================================================="

