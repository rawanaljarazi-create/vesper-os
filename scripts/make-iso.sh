#!/bin/sh
# make-iso.sh — build a bootable Alpine + Hyprland live ISO
#   VESPER_VERSION=4.0.8 VESPER_CHANNEL=beta   (default)
#   VESPER_CHANNEL=stable VESPER_BUILD=<same> for the stable ISO (same version, channel stamped)
# Usage:
#   ./scripts/make-iso.sh            # build + QEMU serial smoke test
#   ./scripts/make-iso.sh build      # build only
#   ./scripts/make-iso.sh test       # test an existing ISO
#   ./scripts/make-iso.sh pack       # re-apply overlay + squashfs + ISO (no apk)
#   SKIP_TEST=1 ./scripts/make-iso.sh
set -eu

REPO=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
STAGE="$REPO/stage"
ROOTFS="$STAGE/rootfs"
ISOTREE="$STAGE/iso-tree"
INITRAMFS_DIR="$STAGE/initramfs"
RELEASES="$REPO/releases"
OVERLAY="$REPO/overlay"
VESPER_VERSION="${VESPER_VERSION:-4.0.8}"
VESPER_CHANNEL="${VESPER_CHANNEL:-beta}"
# Same value is stamped into both the beta and stable 4.0.8 ISOs.
if [ -z "${VESPER_BUILD:-}" ]; then
	VESPER_BUILD=$(CDPATH= cd -- "$REPO" && git rev-parse --short=12 HEAD 2>/dev/null || true)
fi
ISO="$RELEASES/vesperos-${VESPER_VERSION}-x86_64.iso"
ALPINE_VERSION="${ALPINE_VERSION:-3.24.4}"
ALPINE_BRANCH="${ALPINE_BRANCH:-v3.24}"
MINIROOTFS="alpine-minirootfs-${ALPINE_VERSION}-x86_64.tar.gz"
MINIROOTFS_SHA256="${MINIROOTFS_SHA256:-cdaa38cb8de3537967ee5b6c9b6cd00cc962da2b018e6eea48696bb274923012}"
MIRROR="${ALPINE_MIRROR:-https://dl-cdn.alpinelinux.org/alpine}"
ACTION="${1:-all}"

SUDO=
if [ "$(id -u)" -ne 0 ]; then
	SUDO=sudo
fi

log() { printf '==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

need() {
	for c in "$@"; do
		command -v "$c" >/dev/null 2>&1 || die "missing command: $c"
	done
}

cleanup_mounts() {
	if [ ! -d "$ROOTFS" ]; then
		return 0
	fi
	for m in "$ROOTFS/dev/pts" "$ROOTFS/dev" "$ROOTFS/proc" "$ROOTFS/sys" "$ROOTFS/run"; do
		if mountpoint -q "$m" 2>/dev/null; then
			$SUDO umount -l "$m" 2>/dev/null || true
		fi
	done
}

trap cleanup_mounts EXIT INT TERM

check_tools() {
	need curl tar gzip cpio mksquashfs xorriso grub-mkrescue sha256sum python3
	command -v qemu-system-x86_64 >/dev/null 2>&1 || log "note: qemu-system-x86_64 not found (ISO can still be built)"
}

download_minirootfs() {
	mkdir -p "$STAGE/cache"
	if [ ! -f "$STAGE/cache/$MINIROOTFS" ]; then
		log "downloading Alpine $ALPINE_VERSION minirootfs"
		curl -fL --retry 3 -o "$STAGE/cache/$MINIROOTFS" \
			"$MIRROR/$ALPINE_BRANCH/releases/x86_64/$MINIROOTFS"
	fi
	echo "$MINIROOTFS_SHA256  $STAGE/cache/$MINIROOTFS" | sha256sum -c -
}

prepare_rootfs() {
	log "extracting minirootfs"
	cleanup_mounts
	$SUDO rm -rf "$ROOTFS"
	mkdir -p "$ROOTFS"
	$SUDO tar -C "$ROOTFS" -xzf "$STAGE/cache/$MINIROOTFS"

	# DNS + repos for chroot apk
	$SUDO cp /etc/resolv.conf "$ROOTFS/etc/resolv.conf"
	$SUDO cp "$OVERLAY/etc/apk/repositories" "$ROOTFS/etc/apk/repositories"

	$SUDO mkdir -p "$ROOTFS/proc" "$ROOTFS/sys" "$ROOTFS/dev" "$ROOTFS/dev/pts" "$ROOTFS/run"
	$SUDO mount -t proc proc "$ROOTFS/proc"
	$SUDO mount -t sysfs sysfs "$ROOTFS/sys"
	$SUDO mount --bind /dev "$ROOTFS/dev"
	if [ -d /dev/pts ]; then
		$SUDO mount --bind /dev/pts "$ROOTFS/dev/pts" 2>/dev/null || true
	fi
	$SUDO mount -t tmpfs tmpfs "$ROOTFS/run"
}

install_packages() {
	log "installing Alpine packages (this is the long step)"
	# shellcheck disable=SC2086
	$SUDO chroot "$ROOTFS" /bin/sh -c '
		set -e
		export PATH=/usr/sbin:/usr/bin:/sbin:/bin
		apk update
		apk upgrade --no-interactive --available || apk upgrade --available
		apk add --no-interactive \
			alpine-base openrc alpine-conf \
			doas sudo shadow util-linux util-linux-misc agetty kmod \
			eudev eudev-openrc \
			tzdata ca-certificates kbd musl-locales \
			nano less htop btop pciutils usbutils \
			e2fsprogs e2fsprogs-extra dosfstools sfdisk parted lsblk sgdisk blkid wipefs \
			chrony haveged \
			linux-lts mkinitfs rsync \
			linux-firmware-amdgpu amd-ucode \
			linux-firmware-rtw88 linux-firmware-rtw89 \
			linux-firmware-rtlwifi linux-firmware-rtl_bt linux-firmware-rtl_nic \
			linux-firmware-other \
			mesa-dri-gallium mesa-egl mesa-gbm mesa-gles mesa-gl \
			mesa-vulkan-ati mesa-vulkan-swrast \
			hyprland waybar foot fuzzel swaybg \
			firefox pcmanfm gvfs gvfs-fuse ntfs-3g udisks2 \
			mako swaylock pamixer \
			swaync wob swayidle wlsunset libnotify \
			power-profiles-daemon pipewire-spa-bluez nftables \
			dbus dbus-openrc dbus-x11 \
			elogind elogind-openrc \
			greetd greetd-agreety greetd-gtkgreet greetd-openrc \
			cage python3 py3-gobject3 flatpak \
			iwd iwd-openrc iproute2 iw \
			networkmanager networkmanager-cli networkmanager-tui \
			networkmanager-wifi networkmanager-bluetooth networkmanager-openrc \
			bluez bluez-openrc \
			grim slurp wl-clipboard brightnessctl \
			acpi acpid acpid-openrc upower upower-udev \
			pipewire pipewire-pulse pipewire-alsa wireplumber wireplumber-logind \
			alsa-utils alsa-ucm-conf pavucontrol linux-firmware-amd \
			font-dejavu font-jetbrains-mono font-nerd-fonts-symbols font-awesome-free \
			adwaita-icon-theme \
			xdg-user-dirs xdg-desktop-portal xdg-desktop-portal-wlr \
			fastfetch \
			polkit polkit-openrc polkit-elogind hyprpolkitagent \
			grub grub-efi grub-bios efibootmgr 			debootstrap debian-archive-keyring zstd curl wget
		# tidy apk cache to keep the squashfs small
		rm -rf /var/cache/apk/*
	'
}


restore_setuid_bits() {
	# Linux/BusyBox `chown` clears setuid/setgid bits. apply_overlay_and_config
	# runs `chown -R root:root` on /etc /usr /bin /sbin /opt /boot, which
	# dropped doas/sudo/passwd/pkexec/etc to 0755 and broke the power menu
	# ("doas: not installed setuid"). Re-apply the modes and original uid:gid
	# recorded in the Alpine apk database, plus a critical fallback list, so
	# the bits are present on the rootfs and stored in rootfs.squashfs.
	log "restoring setuid/setgid bits (chown -R strips them)"
	$SUDO python3 - "$ROOTFS" <<'ENDRESTORE'
import os
import sys

rootfs = sys.argv[1]
db = os.path.join(rootfs, "lib/apk/db/installed")
entries = []  # (path, uid, gid, mode), apk first

def group_id(name, default):
    grp = os.path.join(rootfs, "etc/group")
    try:
        with open(grp, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.split(":")
                if parts and parts[0] == name and len(parts) > 2:
                    return int(parts[2])
    except OSError:
        pass
    return default

if os.path.isfile(db):
    curdir = ""
    curfile = ""
    with open(db, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if line.startswith("F:"):
                curdir = line[2:]
            elif line.startswith("R:"):
                curfile = line[2:]
            elif line.startswith("a:"):
                parts = line[2:].split(":")
                if len(parts) < 3 or not curfile:
                    continue
                try:
                    uid = int(parts[0])
                    gid = int(parts[1])
                    mode = int(parts[2], 8)
                except ValueError:
                    continue
                if mode & 0o6000:
                    path = "/" + curdir.strip("/") + "/" + curfile
                    entries.append((path, uid, gid, mode))

have = {e[0] for e in entries}
fallbacks = [
    ("/usr/bin/doas", 0, 0, 0o4755),
    ("/usr/bin/sudo", 0, 0, 0o4755),
    ("/usr/bin/passwd", 0, 0, 0o4755),
    ("/usr/bin/chage", 0, 0, 0o4755),
    ("/usr/bin/chfn", 0, 0, 0o4755),
    ("/usr/bin/chsh", 0, 0, 0o4755),
    ("/usr/bin/gpasswd", 0, 0, 0o4755),
    ("/usr/bin/pkexec", 0, 0, 0o4755),
    ("/usr/lib/polkit-1/polkit-agent-helper-1", 0, 0, 0o4755),
    ("/usr/bin/fusermount3", 0, 0, 0o4755),
    ("/bin/mount", 0, 0, 0o4755),
    ("/bin/umount", 0, 0, 0o4755),
    ("/bin/bbsuid", 0, 0, 0o4111),
    ("/usr/libexec/dbus-daemon-launch-helper", 0, group_id("messagebus", 101), 0o4750),
    ("/usr/sbin/unix_chkpwd", 0, group_id("shadow", 42), 0o2755),
    ("/usr/bin/wall", 0, group_id("tty", 5), 0o2755),
]
for item in fallbacks:
    if item[0] not in have:
        entries.append(item)
        have.add(item[0])

restored = 0
for path, uid, gid, mode in entries:
    full = rootfs + path
    if os.path.islink(full):
        continue
    if not os.path.exists(full):
        print(f"  skip missing {path}", file=sys.stderr)
        continue
    os.chown(full, uid, gid)
    os.chmod(full, mode)
    st = os.stat(full)
    print(f"  restored {oct(mode)} {uid}:{gid} {path}  (now {oct(st.st_mode & 0o7777)})")
    restored += 1
print(f"restored {restored} setuid/setgid files")
if restored == 0:
    sys.exit("error: no setuid/setgid files were restored")
ENDRESTORE
	# doas refuses to run if doas.conf is not root-owned and only writable by root
	if [ -f "$ROOTFS/etc/doas.conf" ]; then
		$SUDO chown root:root "$ROOTFS/etc/doas.conf"
		$SUDO chmod 0600 "$ROOTFS/etc/doas.conf"
	fi
	if [ -d "$ROOTFS/etc/doas.d" ]; then
		$SUDO chown -R root:root "$ROOTFS/etc/doas.d"
		$SUDO chmod 0750 "$ROOTFS/etc/doas.d"
		$SUDO find "$ROOTFS/etc/doas.d" -type f -exec chmod 0640 {} +
	fi
	restore_shadow_perms
}

restore_shadow_perms() {
	# chown -R root:root leaves /etc/shadow as root:root. pam_unix's
	# unix_chkpwd is setgid shadow and must be able to read it, or
	# swaylock (and other PAM checks) reject every password.
	log "restoring /etc/shadow ownership (root:shadow 0640)"
	_gid=$($SUDO awk -F: '$1=="shadow"{ print $3; exit }' "$ROOTFS/etc/group")
	_gid=${_gid:-42}
	_fixed=0
	for _f in shadow shadow- gshadow gshadow-; do
		if [ -e "$ROOTFS/etc/$_f" ]; then
			$SUDO chown "root:$_gid" "$ROOTFS/etc/$_f"
			$SUDO chmod 0640 "$ROOTFS/etc/$_f"
			_fixed=$((_fixed + 1))
			log "  /etc/$_f -> root:$_gid 0640"
		fi
	done
	# Any other /etc files that still belong (or should belong) to shadow.
	# After chown -R they are root:root, so also catch leftover names.
	if [ "$_fixed" -eq 0 ]; then
		log "warning: no /etc/shadow (or gshadow) found to repair"
	fi
}


# Write VERSION, VESPER_BUILD and the update channel into the rootfs.
# Used so the beta and stable ISOs of one release can share one build id.
stamp_release() {
	_ver=$VESPER_VERSION
	_ch=$VESPER_CHANNEL
	_b=${VESPER_BUILD:-}
	log "stamping release $_ver (channel $_ch, build ${_b:-unset})"
	for _f in "$ROOTFS/etc/os-release" "$ROOTFS/usr/share/vesper/os-release" "$ROOTFS/usr/lib/os-release"; do
		[ -f "$_f" ] || continue
		# Work in /tmp then sudo-install: files may be root-owned.
		_tmp=$(mktemp)
		awk -v ver="$_ver" -v build="$_b" '
			BEGIN { have_b = 0 }
			$0 ~ /^VERSION=/ { print "VERSION=\"" ver "\""; next }
			$0 ~ /^VERSION_ID=/ { print "VERSION_ID=\"" ver "\""; next }
			$0 ~ /^PRETTY_NAME=/ { print "PRETTY_NAME=\"VesperOS " ver " (Alpine-based)\""; next }
			$0 ~ /^VESPER_BUILD=/ { print "VESPER_BUILD=\"" build "\""; have_b=1; next }
			{ print }
			END { if (!have_b && build != "") print "VESPER_BUILD=\"" build "\"" }
		' "$_f" > "$_tmp"
		$SUDO cp "$_tmp" "$_f"
		rm -f "$_tmp"
		$SUDO chmod 644 "$_f"
	done
	$SUDO mkdir -p "$ROOTFS/etc/vesper"
	printf '%s\n' "$_ch" | $SUDO tee "$ROOTFS/etc/vesper/update-channel" >/dev/null
	$SUDO chmod 644 "$ROOTFS/etc/vesper/update-channel"
	# Keep motd/issue in sync when packing the stable 4.0.0 twin.
	for _f in "$ROOTFS/etc/issue" "$ROOTFS/etc/motd" "$ROOTFS/usr/share/vesper/issue" "$ROOTFS/usr/share/vesper/motd"; do
		[ -f "$_f" ] || continue
		_tmp=$(mktemp)
		sed "s/4\.0\.[0-9][0-9]*/$_ver/g" "$_f" > "$_tmp"
		$SUDO cp "$_tmp" "$_f"
		rm -f "$_tmp"
	done
}

apply_overlay_and_config() {
	log "applying VesperOS overlay and live configuration"
	# Prefer rsync; fall back to tar
	if command -v rsync >/dev/null 2>&1; then
		$SUDO rsync -a --chown=root:root "$OVERLAY/" "$ROOTFS/"
	else
		$SUDO tar -C "$OVERLAY" -cf - . | $SUDO tar -C "$ROOTFS" -xf -
	fi

	$SUDO chroot "$ROOTFS" /bin/sh -c '
		set -e
		export PATH=/usr/sbin:/usr/bin:/sbin:/bin

		# Timezone: Hashem is in Asia/Amman
		if [ -f /usr/share/zoneinfo/Asia/Amman ]; then
			ln -sfn /usr/share/zoneinfo/Asia/Amman /etc/localtime
			echo Asia/Amman > /etc/timezone
		fi

		# Identity (re-apply after packages)
		cp -a /usr/share/vesper/os-release /etc/os-release
		cp -a /usr/share/vesper/os-release /usr/lib/os-release
		cp -a /usr/share/vesper/issue /etc/issue
		cp -a /usr/share/vesper/motd /etc/motd
		echo vesper > /etc/hostname


		# Live user
		if ! id vesper >/dev/null 2>&1; then
			adduser -D -s /bin/ash -g "Vesper user" vesper
		fi
		for g in wheel video audio input pipewire netdev plugdev floppy cdrom kvm users; do
			if getent group "$g" >/dev/null 2>&1; then
				adduser vesper "$g" 2>/dev/null || true
			fi
		done
		# greetd package user should exist; make sure
		if ! id greetd >/dev/null 2>&1; then
			adduser -S -D -H -s /sbin/nologin greetd 2>/dev/null || true
		fi
		echo "vesper:vesper" | chpasswd
		echo "root:vesper" | chpasswd

		# Home skeleton
		mkdir -p /home/vesper /var/lib/machines /var/log/vesper-nspawn
		chmod 0755 /var/lib/machines
		if [ -d /etc/skel ]; then
			cp -a /etc/skel/. /home/vesper/ 2>/dev/null || true
		fi
		# 4.0: Waybar defaults live in /etc/xdg (no per-user copy); the live
		# home must not keep a pre-4.0 copy from an older stage rootfs.
		rm -f /home/vesper/.config/waybar/config.jsonc /home/vesper/.config/waybar/style.css /home/vesper/.config/fuzzel/fuzzel.ini
		mkdir -p /var/lib/vesper && date > /var/lib/vesper/look-4.0.done
		chown -R vesper:vesper /home/vesper
		chmod 0711 /home/vesper

		# Overlay was copied as the build user; system paths must be root-owned
		chown -R root:root /etc /usr /bin /sbin /opt /boot 2>/dev/null || true
		chown -R vesper:vesper /home/vesper
		chmod 755 /usr/local/libexec/vesper-enter /usr/local/bin/vesper-ctl /usr/local/bin/vesper-session /usr/local/bin/vesper-update /usr/local/bin/vesper-gui /usr/local/bin/vesper-greeter /usr/local/bin/vesper-audio /usr/local/bin/vesper-nspawn /usr/local/bin/vesper-container /usr/local/sbin/vesper-flatpak-fix /usr/local/sbin/vesper-grub-theme /usr/local/sbin/vesper-waybar-clock-hold /usr/local/sbin/vesper-fm-migrate /usr/local/sbin/vesper-sound-migrate /usr/local/sbin/vesper-nspawn-migrate
		chmod 440 /etc/sudoers.d/vesper 2>/dev/null || true

		# OpenRC: udev + desktop + network
		for svc in udev udev-trigger udev-settle cgroups devfs sysfs dmesg; do
			[ -x /etc/init.d/$svc ] && rc-update add $svc sysinit 2>/dev/null || true
		done
		for svc in hwclock modules sysctl hostname bootmisc syslog networking localmount swap loopback vesper-live-setup vesper-backlight; do
			[ -x /etc/init.d/$svc ] && rc-update add $svc boot 2>/dev/null || true
		done
		rc-update del dhcpcd default 2>/dev/null || true
		for svc in dbus elogind acpid greetd iwd networkmanager bluetooth chronyd haveged local alsa vesper-power-profiles; do
			[ -x /etc/init.d/$svc ] && rc-update add $svc default 2>/dev/null || true
		done

		chmod +x /usr/local/libexec/vesper-enter /usr/local/bin/vesper-autostart /usr/local/bin/vesper-install /usr/local/bin/vesper-power /usr/local/bin/vesper-ctl /usr/local/bin/vesper-session /usr/local/bin/vesper-audio /usr/local/bin/vesper-waybar /usr/local/bin/vesper-update /usr/local/bin/vesper-gui /usr/local/bin/vesper-greeter /usr/local/bin/vesper-nspawn /usr/local/bin/vesper-container /usr/local/sbin/vesper-flatpak-fix /usr/local/sbin/vesper-grub-theme /usr/local/sbin/vesper-waybar-clock-hold /usr/local/sbin/vesper-fm-migrate /usr/local/sbin/vesper-sound-migrate /usr/local/sbin/vesper-nspawn-migrate /etc/init.d/vesper-live-setup /etc/local.d/vesper-ready.start /etc/local.d/vesper-flatpak.start /etc/local.d/vesper-grub-theme.start /etc/local.d/vesper-waybar-clock.start /etc/local.d/vesper-fm-migrate.start /etc/local.d/vesper-sound.start /etc/local.d/vesper-nspawn.start /etc/acpi/PWRF/00000080 /etc/acpi/handler.sh /usr/local/bin/vesper-osd /usr/local/bin/vesper-nightlight /usr/local/bin/vesper-wallpaper /usr/local/bin/vesper-lock /usr/local/bin/vesper-idle /usr/local/bin/vesper-desktop-start /usr/local/bin/vesper-update-notify /usr/local/bin/vesper-bluetooth /usr/local/bin/vesper-powerprofile /usr/local/sbin/vesper-look-migrate /usr/local/sbin/vesper-nat /etc/init.d/vesper-power-profiles /etc/init.d/vesper-backlight /usr/local/sbin/vesper-backlight /etc/local.d/vesper-backlight.start /etc/local.d/vesper-4.start 2>/dev/null || true

		# inittab is provided by the overlay (BusyBox init starts OpenRC).
		# Safety: greetd owns tty1; autologin vesper on serial for QEMU.
		if [ -f /etc/inittab ]; then
			sed -i -E "s/^(tty1::)/#\1/" /etc/inittab
			if grep -qE "^#?ttyS0::" /etc/inittab; then
				sed -i -E "s|^#?ttyS0::.*|ttyS0::respawn:/sbin/agetty -a vesper -L 115200 ttyS0 vt100|" /etc/inittab
			else
				printf "\nttyS0::respawn:/sbin/agetty -a vesper -L 115200 ttyS0 vt100\n" >> /etc/inittab
			fi
		fi

		# BusyBox init as PID 1; OpenRC is launched from /etc/inittab
		if [ -x /bin/busybox ]; then
			ln -sfn /bin/busybox /sbin/init
		fi

		# Make sure /etc/init.d/local is enabled for branding restore
		mkdir -p /etc/local.d
		chmod +x /etc/local.d/vesper-branding.start 2>/dev/null || true

		# doas.conf: root-owned, mode 0600 (doas is picky about this)
		if [ -f /etc/doas.conf ]; then
			chown root:root /etc/doas.conf
			chmod 0600 /etc/doas.conf
		fi
		if [ -d /etc/doas.d ]; then
			chown -R root:root /etc/doas.d
			chmod 0750 /etc/doas.d
			find /etc/doas.d -type f -exec chmod 0640 {} +
		fi

		# Greeter compositor log (writable by user greetd)
		mkdir -p /var/log
		touch /var/log/greetd-greeter.log
		if id greetd >/dev/null 2>&1; then
			chown greetd:greetd /var/log/greetd-greeter.log
		fi
		chmod 0640 /var/log/greetd-greeter.log

		# flatpak system user home is /var/lib/flatpak — never leave skel there.
		# Register Flathub in the image (skip appstream during ISO builds).
		rm -rf /var/lib/flatpak/.config /var/lib/flatpak/.local /var/lib/flatpak/.cache \
			/var/lib/flatpak/.profile /var/lib/flatpak/.bashrc /var/lib/flatpak/.ashrc
		if [ -x /usr/local/sbin/vesper-flatpak-fix ]; then
			VESPER_FLATPAK_NO_APPSTREAM=1 /usr/local/sbin/vesper-flatpak-fix || true
		fi
	'
	restore_setuid_bits

	stamp_release
}

build_initramfs() {
	log "building initramfs"
	$SUDO rm -rf "$INITRAMFS_DIR"
	mkdir -p "$INITRAMFS_DIR"
	KVER=$($SUDO sh -c "ls -1 '$ROOTFS/lib/modules' | head -n1")
	[ -n "$KVER" ] || die "no kernel modules found in rootfs"
	log "kernel modules: $KVER"

	# Minimal userspace (Alpine musl only — never copy host glibc via ldd)
	mkdir -p "$INITRAMFS_DIR/bin" "$INITRAMFS_DIR/sbin" \
		"$INITRAMFS_DIR/lib" "$INITRAMFS_DIR/usr/lib" \
		"$INITRAMFS_DIR/proc" "$INITRAMFS_DIR/sys" \
		"$INITRAMFS_DIR/dev" "$INITRAMFS_DIR/iso" "$INITRAMFS_DIR/newroot" \
		"$INITRAMFS_DIR/lib/modules/$KVER"

	$SUDO cp -a "$ROOTFS/bin/busybox" "$INITRAMFS_DIR/bin/busybox"
	$SUDO cp -a "$ROOTFS/bin/kmod" "$INITRAMFS_DIR/bin/kmod"
	$SUDO ln -sf busybox "$INITRAMFS_DIR/bin/sh"
	$SUDO ln -sf kmod "$INITRAMFS_DIR/bin/modprobe"
	$SUDO ln -sf kmod "$INITRAMFS_DIR/bin/depmod"
	$SUDO ln -sf kmod "$INITRAMFS_DIR/bin/insmod"
	$SUDO ln -sf kmod "$INITRAMFS_DIR/bin/lsmod"
	$SUDO ln -sf ../bin/kmod "$INITRAMFS_DIR/sbin/modprobe"
	$SUDO ln -sf ../bin/kmod "$INITRAMFS_DIR/sbin/depmod"
	$SUDO ln -sf ../bin/kmod "$INITRAMFS_DIR/sbin/insmod"
	$SUDO ln -sf ../bin/kmod "$INITRAMFS_DIR/sbin/lsmod"

	$SUDO cp -a "$ROOTFS/lib/ld-musl-x86_64.so.1" "$INITRAMFS_DIR/lib/"
	$SUDO ln -sfn ld-musl-x86_64.so.1 "$INITRAMFS_DIR/lib/libc.musl-x86_64.so.1" 2>/dev/null || true
	# kmod's shared libs live in Alpine /usr/lib
	for lib in libkmod.so.2 libzstd.so.1 liblzma.so.5 libz.so.1 libcrypto.so.3; do
		for d in /usr/lib /lib; do
			if [ -e "$ROOTFS$d/$lib" ]; then
				$SUDO cp -a "$ROOTFS$d/$lib"* "$INITRAMFS_DIR/usr/lib/"
				$SUDO cp -a "$ROOTFS$d/$lib"* "$INITRAMFS_DIR/lib/"
				break
			fi
		done
	done

	# Targeted kernel modules (storage + USB + virtio + filesystems)
	MODSRC="$ROOTFS/lib/modules/$KVER/kernel"
	MODDST="$INITRAMFS_DIR/lib/modules/$KVER/kernel"
	$SUDO mkdir -p "$MODDST"
	if [ -d "$MODSRC" ]; then
		for sub in \
			fs/squashfs fs/overlayfs fs/isofs fs/nls \
			drivers/block drivers/ata drivers/nvme drivers/scsi \
			drivers/cdrom drivers/virtio drivers/hid drivers/mmc \
			drivers/usb/host drivers/usb/storage drivers/usb/core drivers/usb/common \
			lib/crc32 lib/crc16 lib/crypto \
			; do
			if [ -d "$MODSRC/$sub" ]; then
				$SUDO mkdir -p "$MODDST/$sub"
				$SUDO cp -a "$MODSRC/$sub/." "$MODDST/$sub/"
			fi
		done
		$SUDO cp -a "$ROOTFS/lib/modules/$KVER"/modules.builtin* "$INITRAMFS_DIR/lib/modules/$KVER/" 2>/dev/null || true
		$SUDO cp -a "$ROOTFS/lib/modules/$KVER"/modules.order "$INITRAMFS_DIR/lib/modules/$KVER/" 2>/dev/null || true
	fi

	$SUDO cp "$REPO/scripts/live-init.sh" "$INITRAMFS_DIR/init"
	$SUDO chmod 755 "$INITRAMFS_DIR/init"

	# Use Alpine's own depmod (host depmod writes an empty modules.dep for this tree)
	$SUDO mkdir -p "$ROOTFS/tmp/vesper-initramfs"
	$SUDO mount --bind "$INITRAMFS_DIR" "$ROOTFS/tmp/vesper-initramfs"
	if $SUDO chroot "$ROOTFS" /sbin/depmod -b /tmp/vesper-initramfs "$KVER"; then
		:
	else
		$SUDO umount "$ROOTFS/tmp/vesper-initramfs" || true
		die "alpine depmod failed"
	fi
	$SUDO umount "$ROOTFS/tmp/vesper-initramfs"
	DEP="$INITRAMFS_DIR/lib/modules/$KVER/modules.dep"
	if [ ! -s "$DEP" ]; then
		die "modules.dep is missing or empty — initramfs cannot load drivers"
	fi
	log "modules.dep: $(wc -l < "$DEP") entries"

	# Pack
	rm -f "$STAGE/initramfs-vesper.img"
	(
		cd "$INITRAMFS_DIR" || exit 1
		$SUDO find . | $SUDO cpio -o -H newc --quiet
	) | gzip -9 > "$STAGE/initramfs-vesper.img"
	log "initramfs size: $(wc -c < "$STAGE/initramfs-vesper.img") bytes"
}

pack_iso() {
	log "packing squashfs + hybrid BIOS/UEFI ISO"
	cleanup_mounts

	$SUDO rm -rf "$ISOTREE"
	mkdir -p "$ISOTREE/boot/grub/themes/vesper" "$ISOTREE/live"
	cp "$OVERLAY/usr/share/grub/grub.cfg" "$ISOTREE/boot/grub/grub.cfg"
	if [ -d "$OVERLAY/usr/share/grub/themes/vesper" ]; then
		cp -a "$OVERLAY/usr/share/grub/themes/vesper/." "$ISOTREE/boot/grub/themes/vesper/"
	fi
	# kernel
	if [ -e "$ROOTFS/boot/vmlinuz-lts" ]; then
		$SUDO cp -L "$ROOTFS/boot/vmlinuz-lts" "$ISOTREE/boot/vmlinuz-lts"
	else
		KIMG=$($SUDO sh -c "ls -1 '$ROOTFS/boot'/vmlinuz-* 2>/dev/null | head -n1")
		[ -n "$KIMG" ] || die "no vmlinuz found in rootfs /boot"
		$SUDO cp -L "$KIMG" "$ISOTREE/boot/vmlinuz-lts"
	fi
	$SUDO cp "$STAGE/initramfs-vesper.img" "$ISOTREE/boot/initramfs-vesper"
	if [ -f "$ROOTFS/boot/amd-ucode.img" ]; then
		$SUDO cp -L "$ROOTFS/boot/amd-ucode.img" "$ISOTREE/boot/amd-ucode.img"
		$SUDO chmod 644 "$ISOTREE/boot/amd-ucode.img"
		$SUDO chown "$USER:$USER" "$ISOTREE/boot/amd-ucode.img" 2>/dev/null || true
		log "included /boot/amd-ucode.img"
	else
		log "note: amd-ucode.img not found in rootfs (live ISO will boot without early microcode)"
	fi
	$SUDO chmod 644 "$ISOTREE/boot/vmlinuz-lts" "$ISOTREE/boot/initramfs-vesper"
	$SUDO chown "$USER:$USER" "$ISOTREE/boot/vmlinuz-lts" "$ISOTREE/boot/initramfs-vesper" 2>/dev/null || true

	echo "VesperOS $VESPER_VERSION (Alpine $ALPINE_VERSION)" > "$ISOTREE/vesperos.version"
	cp "$ROOTFS/etc/os-release" "$ISOTREE/vesperos-release" 2>/dev/null || cp "$OVERLAY/etc/os-release" "$ISOTREE/vesperos-release"

	# Exclude runtime mountpoints and junk from the squashfs
	# Also drop the kernel image from the squashfs? keep it; doesn't hurt.
	# Guarantee setuid bits are on the rootfs right before squashfs packing
	restore_setuid_bits

	log "mksquashfs (zstd)..."
	$SUDO mksquashfs "$ROOTFS" "$ISOTREE/live/rootfs.squashfs" \
		-comp zstd -Xcompression-level 15 \
		-e proc -e sys -e dev -e run -e tmp -e var/tmp \
		-e var/cache/apk -e media -e mnt \
		-noappend -no-xattrs -processors "$(nproc)"
	$SUDO chown "$USER:$USER" "$ISOTREE/live/rootfs.squashfs" 2>/dev/null || true

	mkdir -p "$RELEASES"
	rm -f "$ISO"
	log "grub-mkrescue -> $ISO"
	grub-mkrescue -o "$ISO" "$ISOTREE" -- -volid VESPEROS

	# Make sure the ISO is world-readable
	chmod 644 "$ISO"
	log "ISO written"
	ls -lh "$ISO"
	iso_base=$(basename "$ISO")
	(cd "$(dirname "$ISO")" && sha256sum "$iso_base" | tee "$iso_base.sha256")
}

run_test() {
	[ -f "$ISO" ] || die "ISO not found: $ISO"
	need qemu-system-x86_64 python3
	log "QEMU serial boot test (may take 1–3 minutes without KVM)"
	python3 "$REPO/scripts/qemu-boot-test.py" "$ISO" "$STAGE/qemu-boot.log"
}

# ---- main ----
check_tools
mkdir -p "$STAGE" "$RELEASES"
# grub-mkrescue needs a writable temp dir
if [ -z "${TMPDIR:-}" ] || [ ! -w "${TMPDIR:-/tmp}" ]; then export TMPDIR="$STAGE/tmp"; mkdir -p "$TMPDIR"; fi

case "$ACTION" in
	build)
		download_minirootfs
		prepare_rootfs
		install_packages
		apply_overlay_and_config
		build_initramfs
		pack_iso
		;;
	test)
		run_test
		;;
	pack|repack|--repack)
		# Re-pack ISO from an already-configured rootfs (skips apk)
		[ -d "$ROOTFS" ] || die "rootfs not found; run build first"
		apply_overlay_and_config
		build_initramfs
		pack_iso
		;;
	all|"")
		download_minirootfs
		prepare_rootfs
		install_packages
		apply_overlay_and_config
		build_initramfs
		pack_iso
		if [ "${SKIP_TEST:-0}" != "1" ] && command -v qemu-system-x86_64 >/dev/null 2>&1; then
			run_test
		else
			log "skipping QEMU test"
		fi
		;;
	*)
		die "unknown action: $ACTION (use build, test, or all)"
		;;
esac

log "done."
