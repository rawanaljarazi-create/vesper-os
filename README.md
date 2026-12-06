<p align="center">
  <img src="assets/vesperos-logo.jpg" alt="VesperOS logo" width="160" />
</p>

# VesperOS

A custom **Alpine Linux** live (and installable) system with a clean, minimal
**Hyprland** (Wayland) desktop. Built as a hybrid BIOS+UEFI x86_64 ISO.

- Base: Alpine Linux 3.24 (`linux-lts` 6.18)
- Desktop: Hyprland, Waybar, foot, fuzzel
- Apps: Firefox, PCManFM, PipeWire, NetworkManager (`nmtui` / `nmcli`), BlueZ,
  Settings, System Update, and an App Store (Alpine apk + Flatpak/Flathub)
- Look: dark slate / cool gray / ice blue (no anime wallpapers or Hyprland splash); evening GRUB boot screen and ASCII logo
- Default user: `vesper` / `vesper` (root is also `vesper`)
- Hostname: `vesper` — timezone defaults to **Asia/Amman** (configurable during install)
- Hardware support: `amdgpu` + Mesa, AMD microcode (`/boot/amd-ucode.img`), and Realtek Wi-Fi/BT firmware included out of the box
- Current release: **[VesperOS 4.0.9](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v4.0.9)** (hybrid BIOS+UEFI x86_64 ISO, ~680 MiB). The previous stable release, [3.0.6](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v3.0.6), remains available.

## System requirements

| | Minimum | Recommended |
|---|---|---|
| **CPU** | 64-bit x86_64 dual-core | 64-bit x86_64 quad-core |
| **RAM** | 2 GB (live ISO + basic desktop) | 4 GB+ (smooth browsing with Firefox) |
| **Storage** | 4 GB free (for disk install) | 8 GB+ SSD/NVMe |
| **Graphics** | Any UEFI/BIOS framebuffer (via GRUB safe graphics) | OpenGL ES 3.0+ / Vulkan GPU with Mesa DRM (AMD/Intel) |
| **Boot** | Legacy BIOS or UEFI (64-bit) | UEFI (64-bit) |

## Screenshots

### Desktop (Hyprland + Waybar)
![VesperOS Desktop](releases/screenshots/vesperos-1.0.1-desktop.png)

### App Launcher (fuzzel)
![VesperOS App Launcher](releases/screenshots/vesperos-1.0.1-fuzzel.png)

### Boot Menu (GRUB 2.12)
![VesperOS GRUB Boot Menu](releases/screenshots/vesperos-2.0.4-grub.png)

## Flash the ISO to a USB stick

Download **[VesperOS 4.0.9](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v4.0.9)**
(`vesperos-4.0.9-x86_64.iso`, ~680 MiB) and its SHA256 checksum. SHA256:

```
4514982f661a84c7fb11e98bd827a2898b1e72247b8bb11d4459af292e27df8a  vesperos-4.0.9-x86_64.iso
```

Verify with `sha256sum -c vesperos-4.0.9-x86_64.iso.sha256`. It is the same build as beta 4.0.9 (`VESPER_BUILD=e520b924bd04`).
Newer builds appear under
[Releases](https://github.com/rawanaljarazi-create/vesper-os/releases).
The previous stable ISO, [3.0.6](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v3.0.6), remains available.

Night light (Super+Shift+N, the Waybar button, or the notification center)
warms the screen with a compositor shader and no longer freezes the bar.
After updating from an earlier 4.0 build, log out and in once.

A beta channel with more frequent builds is published at
[rawanaljarazi-create/vesper-os-beta](https://github.com/rawanaljarazi-create/vesper-os-beta).
Switch with `doas vesper-update --channel beta` (this does not downgrade).
The ISO boots on firmware with Secure Boot disabled; it does not ship a
signed shim, so firmware Secure Boot must be turned off (or use legacy BIOS).

**Supported USB flashers (Windows, macOS, Linux):**
- **Rufus** (Windows — choose **DD Image mode** if prompted)
- **Balena Etcher**
- **Raspberry Pi Imager**
- **Ventoy** (copy the ISO onto a Ventoy USB and boot from its menu; BIOS and UEFI are both supported)
- **dd** (Linux/macOS — replace `sdX` with your USB device; this erases that disk):

```bash
sudo dd if=vesperos-x86_64.iso of=/dev/sdX bs=4M status=progress conv=fsync
```

## Try it in a VM (VirtualBox, VMware, QEMU)

- **VirtualBox / VMware:** Create a 64-bit Linux VM (2+ GB RAM, 2+ vCPUs), attach
  `vesperos-x86_64.iso` as the optical drive, and boot. Enable 3D acceleration
  if available, or choose **safe graphics** in the GRUB menu.
- **QEMU:**

```bash
qemu-system-x86_64 -m 2048 -smp 2 -cdrom vesperos-x86_64.iso -boot d -vga virtio
```

Add `-enable-kvm` on Linux hosts with `/dev/kvm` for near-native speed. For a
serial-only smoke test:

```bash
./scripts/make-iso.sh test
# or:
python3 scripts/qemu-boot-test.py releases/vesperos-x86_64.iso
```

## Build from source

Rebuild the ISO from this tree with `./scripts/make-iso.sh` (requires `xorriso`,
`squashfs-tools`, `grub-pc-bin`, `grub-efi-amd64-bin`, `mtools`, `cpio`, `zstd`).
`SKIP_TEST=1` skips the QEMU check. Work files live in `stage/` (safe to delete).

## Login and desktop

| Account | Password |
|---------|----------|
| `vesper` | `vesper` |
| `root`   | `vesper` |

Change both after you install to disk (`passwd` and `doas passwd`).

On the live ISO, greetd autologins `vesper` into Hyprland when a GPU is
present. On an installed system you get a graphical login screen (same
evening theme). On a headless/serial console (or a VM without a DRM device),
you get a text login instead — start the desktop with
`vesper-ctl desktop start` or `vesper-ctl desktop safe` (software rendering).
The GRUB entry **safe graphics** forces that path (`vesper.safe=1`).

Settings, System Update, and App Store are in the app launcher. New installs
also get a **settings** button on the waybar. Super+comma opens Settings.

### Keybindings

| Key | Action |
|-----|--------|
| Super+Enter / Super+T | Terminal (foot) |
| Super+Space / Super+D | Launcher (fuzzel) |
| Super+E | Files (PCManFM) |
| Super+W | Firefox |
| Super+comma | Settings |
| Super+L | Lock (swaylock) |
| Super+Escape | Power menu |
| Super+Q | Close window |
| Super+F | Fullscreen |
| Super+1–9 | Workspaces |

### Clickable Waybar

- **Vesper** — opens the fuzzel launcher
- **Workspaces / window title** — click to switch
- **Clock** — `vesper-ctl info`
- **Wi-Fi** — opens `nmtui` in a terminal
- **Volume** — click opens pavucontrol; right-click mutes; scroll changes volume (wpctl)
- **Battery** — capacity / charging
- **settings** — VesperOS settings (new installs; existing user configs are left alone)
- **power** — lock / logout / reboot / shutdown (fuzzel)

`vesper-ctl wifi` also opens `nmtui`. `vesper-ctl wifi list` uses `nmcli`.

## Containers

VesperOS can run other systems in containers (systemd-nspawn style) without
switching the host to systemd. The host stays on BusyBox init and OpenRC.
Machines are stored in `/var/lib/machines`. The host network is shared, and
guests follow the host DNS and timezone (`resolv.conf` and `localtime`).

```bash
vesper-ctl container create mybox alpine    # also: debian, ubuntu, arch, fedora
vesper-ctl container list
vesper-ctl container start mybox            # boot the guest's own init
vesper-ctl container shell mybox            # root; add --user to match the host uid
vesper-ctl container run mybox firefox      # GUI app as the host user, on Hyprland
vesper-ctl container stop mybox
vesper-ctl container remove mybox           # asks for confirmation
```

`create` bootstraps Alpine with `apk --root`, Debian/Ubuntu with `debootstrap`,
and Arch/Fedora from official rootfs / container images. `start` runs the
guest init (`/sbin/init` or systemd inside the machine). Guest console output
is logged to `/var/log/vesper/containers/<name>.log`. `list` is readable
without a password and shows `running`, `in use` (a one-off shell on a stopped
machine), or `stopped`. `run` starts the app as a non-root guest user whose
uid matches the host user (created on first run if needed, and added to
`video`/`audio`/`render` when those groups exist). It bind-mounts the
Wayland socket, `XDG_RUNTIME_DIR`, PipeWire/Pulse sockets, `/dev/dri`, and
`/tmp/.X11-unix` so apps appear on the desktop with sound. `shell` is root
by default; pass `--user` to enter as that guest user. Container commands
are passwordless for `wheel` (`permit nopass` on `vesper-container` and
`vesper-nspawn`); other `doas` commands cache the password for a few minutes
(`persist`).

Some official images (notably Fedora Container-Base) ship without systemd or
`/sbin/init`. In that case `start` keeps the machine up in **minimal mode**
(a small keep-alive as PID 1) and prints `no init in image; running in
minimal mode`. `list` still shows `running`, and `shell`, `run`, and `stop`
work. To enable a full guest boot on Fedora, install systemd from inside the
machine (`dnf install systemd`) and `start` again. A systemd guest gets a
private `/dev`, a read-only `/sys` and `/proc/sys`, and its own cgroup
namespace so it cannot take over host ttys, DRM, or OpenRC.

**Limits:** systemd can run *inside* a guest (cgroup2 is mounted and
`container=vesper-nspawn` is set) even though the host does not use systemd.
Some guest units that expect host udev, logind, or a full systemd machine
manager may still fail. There is no host `machinectl` integration. Graphical
apps need a logged-in Hyprland session, and the compositor may only accept
connections from the same user id (a `vesper` user is created in new machines).

The low-level runtime is `vesper-nspawn` (common flags: `-D`, `-b`/`--boot`,
`--bind`, `--bind-ro`, `-M`, `-u`, `-E`, `--private-network`).

## Install to disk

From the live session:

```bash
vesper-ctl install
```

`vesper-ctl install` asks for your password through `doas` automatically.
You can also run the installer directly with `doas vesper-install`.

This is a **real VesperOS installer** (not `setup-alpine`). It:

1. Detects UEFI vs BIOS
2. Lets you pick a target disk, then asks you to type that device path to confirm
3. Partitions (UEFI: EFI + ext4 root; BIOS: bootable MBR ext4 root)
4. Copies this VesperOS system onto the disk (desktop, firmware, configs, accounts)
5. Writes `/etc/fstab`, hostname, and timezone
6. Builds an initramfs and installs GRUB so the disk boots on its own

Preview without writing: `vesper-ctl install --dry-run` or
`doas vesper-install --disk /dev/sda --dry-run`.

**The chosen disk is erased.** Use a spare drive or virtual disk, not the live USB.

## Updating

On an installed VesperOS system, update in place to 3.0.6 (or later) without
erasing the disk. User files, accounts, network settings, and the disk layout
are preserved (including BIOS installs — an update does not convert to UEFI).

```bash
vesper-update --check
doas vesper-update
```

Then reboot. Or open **System Update** from the launcher (`vesper-gui update`).
To fix lock-screen password checks and a broken Flatpak/Flathub repo without a
full update: `doas vesper-update --repair` (or `doas vesper-flatpak-fix`).

The updater has a **stable** and a **beta** channel (default: stable), stored in
`/etc/vesper/update-channel`. Stable tracks the latest release of
[rawanaljarazi-create/vesper-os](https://github.com/rawanaljarazi-create/vesper-os).
Beta tracks the latest release of the dedicated repo
[rawanaljarazi-create/vesper-os-beta](https://github.com/rawanaljarazi-create/vesper-os-beta).
Newer preview and beta builds are published only to the beta repo so
stable users stay on the latest stable release until the next one.

```bash
vesper-update --channel            # show current channel
vesper-ctl channel                 # same
doas vesper-update --channel beta  # or: vesper-ctl channel beta
doas vesper-update --channel stable
```

Switching from beta back to stable does not downgrade. The installed version
stays until a stable release catches up, unless you pass `--force`.

## Layout

```
overlay/     files copied into the live rootfs (branding, configs, tools)
scripts/     make-iso.sh, wallpaper generator, live initramfs, QEMU test
releases/    finished ISO + SHA256
stage/       temporary rootfs / squashfs (safe to delete after a build)
```

## Changelog

**[4.0.9](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v4.0.9)** — Waybar no longer goes missing after logging out and back in. PipeWire daemons from the previous login survived but their sockets were gone, so the new session had no sound server and Waybar's volume module looped forever (forking and leaking file descriptors), freezing the bar. `vesper-audio` now replaces such stale daemons, clients can no longer autospawn PulseAudio, and `vesper-waybar` is a per-session supervisor: one instance, stops when the session ends, restarts a bar that has not appeared within about 10 seconds (falling back to a bar without the volume module, then a minimal bar). After updating, log out and in once.

**[4.0.8](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v4.0.8)** — Brightness keys keep working after a container hotswap, and brightness is remembered across reboots. Starting a container on the host network used to make the host's `/sys` read-only until reboot, so brightness writes failed (volume still worked). A new `vesper-backlight` service restores the saved brightness at boot (never below 5%), saves it at shutdown and on hotswap, and re-enables a read-only `/sys`. The update turns it on automatically.

**[4.0.7](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v4.0.7)** — First stable 4.x (same build as beta 4.0.7, `VESPER_BUILD=d0660fbc68e7`). New look, notification center, OSD, night light, Bluetooth audio, suspend/hibernate, power profiles, update notifications, GUI/dual-boot installer, containers (TTY hotswap), and rollback. Includes the night light fix: the button used to deadlock Waybar (a refresh signal hung its main thread), so nothing in the bar could be clicked afterwards. Waybar is no longer signalled, and the tint is a compositor shader that works on every GPU.

**[3.0.6](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v3.0.6)** — `vesper-update` gains a stable/beta channel (`/etc/vesper/update-channel`, default stable). Beta follows [vesper-os-beta](https://github.com/rawanaljarazi-create/vesper-os-beta); switching back to stable does not downgrade. `vesper-ctl channel` and the update GUI can switch channels.

**[3.0.5](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v3.0.5)** — `container run` starts GUI apps as a non-root guest user matching the host uid, and allows nested user namespaces so Firefox/Chromium sandboxes work. `shell` stays root; pass `--user` to enter as that account. The 3.0.4 host-isolation guarantees are unchanged.

**[3.0.4](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v3.0.4)** — Isolate systemd guests from the host: private `/dev` (console is a pty, not the host console), read-only `/sys` and `/proc/sys`, a delegated cgroup namespace, `container=vesper-nspawn` on PID 1, and runtime masks for udev, logind, getty, and networkd. Guest reboot/poweroff cannot take down the host.

**[3.0.3](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v3.0.3)** — When a container image has no init (Fedora Container-Base, and similar Debian/Ubuntu/Arch images), `start` uses a minimal keep-alive as PID 1 so the machine stays `running` and `shell` / `run` / `stop` work.

**[3.0.2](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v3.0.2)** — `container create … fedora` unpacks official Fedora OCI images (`index.json` and layer blobs). A failed create removes the partial machine dir.

**[3.0.1](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v3.0.1)** — `container list` reports the correct state without a password prompt. Container commands are passwordless for `wheel`; other `doas` commands use `persist`. A one-off shell on a stopped machine shows `in use`.

**[3.0.0](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v3.0.0)** — systemd-nspawn-style containers via `vesper-ctl container`, without switching the host to systemd. Shared host network, DNS, and timezone; GUI apps on the Hyprland desktop with `run`.
