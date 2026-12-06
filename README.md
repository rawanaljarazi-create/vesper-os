# VesperOS beta

WARNING: If you have made a hotswap container, make sure to always hit the hotswap checkbox THEN start, OR click Enter (Hotswap).

This repository is the **beta channel** for VesperOS.

On an installed VesperOS system, `vesper-update` follows this repo when the
update channel is set to `beta`:

```bash
vesper-update --channel            # show the current channel
doas vesper-update --channel beta  # or: vesper-ctl channel beta
doas vesper-update                 # install the latest beta release
```

**Stable** releases are published only at
[rawanaljarazi-create/vesper-os](https://github.com/rawanaljarazi-create/vesper-os).
Builds here may be unfinished or buggy. Switching back to stable does not
downgrade; the installed version stays until a stable release catches up:

```bash
doas vesper-update --channel stable
```

Beta ISOs are GitHub releases on this repository (regular releases, not
GitHub prereleases, so `vesper-update` can see them at `/releases/latest`).
See [Releases](https://github.com/rawanaljarazi-create/vesper-os-beta/releases).

## Current release

**[VesperOS 4.0.9](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.9)**
(`vesperos-4.0.9-x86_64.iso`, ~680 MiB). Published on this beta channel first.
The same build is published as stable **[4.0.9](https://github.com/rawanaljarazi-create/vesper-os/releases/tag/v4.0.9)** (`VESPER_BUILD=e520b924bd04`).

```
506024a92c46e14600cb9540ff7b574f3eac4d3718270b619d0d7e1a586d1d49  vesperos-4.0.9-x86_64.iso
```

Beta testers on any 4.0 preview/beta (or on 3.0.6 with the beta channel):

```bash
doas vesper-update --channel beta
doas vesper-update
# reboot; switch back later with: doas vesper-update --channel stable
```

## Changelog

**[4.0.9](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.9)** — Waybar no longer goes missing after logging out and back in. PipeWire daemons from the previous login survived but their sockets were gone, so the new session had no sound server and Waybar's volume module looped forever (forking and leaking file descriptors), freezing the bar. `vesper-audio` now replaces such stale daemons, clients can no longer autospawn PulseAudio, and `vesper-waybar` is a per-session supervisor: one instance, stops when the session ends, restarts a bar that has not appeared within about 10 seconds (falling back to a bar without the volume module, then a minimal bar). After updating, log out and in once.

**[4.0.8](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.8)** — Brightness keys keep working after a container hotswap, and brightness is remembered. Starting a container on the host network made the host's `/sys` read-only until reboot, so brightness writes failed (volume still worked). Container sysfs is now read-only only inside the container. A new `vesper-backlight` service restores the saved brightness at boot (never below 5%) and saves it at shutdown and on hotswap; it also re-enables a read-only `/sys` and the video-group write permission. The update enables it automatically on existing installs.

**[4.0.7](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.7)** — Fixes the night light button freezing the bar. Every toggle sent a real-time signal to Waybar to refresh its module; that signal deadlocks Waybar (its main thread hangs and a thread spins at 100% CPU), so no bar button worked afterwards. Nothing signals Waybar any more: the module polls every 2 seconds and refreshes on click. The night light tint is back (the screen shader again, which works on every GPU; the 4.0.6 `wlsunset` call was invalid and gamma control is not available on all drivers). After updating, log out and in once (or run `pkill waybar`).

**[4.0.6](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.6)** — The night light toggle (Waybar, notification-center quick setting, and Super+Shift+N) no longer freezes the desktop. The old Hyprland screen shader could leave the session unable to accept clicks; night light now uses detached `wlsunset` (gamma only, no surface, no input grab) and clears any leftover shader. The 4.0.5 updater/channel logic is unchanged.

**[4.0.5](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.5)** — `vesper-update` no longer treats a 4.0.x install as a downgrade of stable 3.0.6 (or of stable 4.0.0 when it is the same build). Beta ISOs now ship with the beta channel set; installs without a channel file that are on 4.0.1–4.0.5 or a pre-release follow beta. The updater picks the highest version on the channel, not only GitHub's "latest" flag. `VESPER_BUILD` in `/etc/os-release` marks the stable 4.0.0 and beta 4.0.5 images as the same build, so that is not an upgrade or a downgrade.

**[4.0.4](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.4)** — Pre-4.0 user configs are now migrated automatically on `vesper-update` and first boot (not just when a file still matches an old default hash). A leftover Hyprland config that started `mako` or `swaybg`, or that lacked the 4.0 binds such as Super+N for the notification center, is backed up as `*.pre-4.0.bak` and replaced with the 4.0 default. The same backup-and-replace applies to pre-4.0 Waybar, Fuzzel, Foot, wob, and Mako configs. Configs already on 4.0 are left alone. `vesper-desktop-start` also stops `mako`/`dunst` before starting swaync so Super+N works after the first login.

**[4.0.3](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.3)** — A leftover `exec-once = swaybg ...` line in a user's Hyprland config (from an older release) could start after login and cover the wallpaper saved in Settings. On update and first boot, that line is replaced with `exec-once = /usr/local/bin/vesper-wallpaper` (or dropped if that command is already present). The saved wallpaper is also re-applied a couple of seconds into the session.

**[4.0.2](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.2)** — The wallpaper picked in Settings → Appearance is saved to `~/.config/vesper/wallpaper` and applied by `vesper-wallpaper` at every login (including after a hotswap restore). Previously, Settings could apply the image live via swaybg without writing that file (for example when `/usr/local/bin` was not on PATH), so a reboot fell back to the default Dusk wallpaper. Updates and look-migrate do not overwrite a saved choice.

**[4.0.1](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.1)** — After leaving a hotswap container, the host session is fully torn down and started fresh (leftover PipeWire/waybar/OSD processes and stale `/run/user` sockets were surviving `greetd` stop/start and exhausting fds, so the full Waybar crashed into the backup bar). `vesper-waybar` also raises its nofile limit and retries the full config a few times before `config-min`. The volume/brightness OSD now stays visible: wob is started with the session (`setsid`, so it is not killed when the key-bind script exits), restarted if it is bound to a stale Wayland display, and given Hyprland layer rules so it sits above windows.


> **Hotswap status (TTY):** Ubuntu works on hardware. Fedora and Debian TTY login are fixed since 4.0.0-beta8. Desktop-mode hotswap is still deferred. If you get stuck, press Ctrl+Alt+F2 and run `doas vesper-ctl container stop <name>`.

**[4.0.0](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0)** — VesperOS 4.0 final. Everything from the 4.0 previews and betas (container shortcuts, snapshots and clones, more distros, the Containers window, rollback, TTY hotswap), plus:
- **New look.** A floating, frosted Waybar; softer, quicker Hyprland animations (ease-out, no bounce); rounded corners and soft shadows; a refreshed launcher; four new abstract wallpapers (Dusk, Aurora, Contours, Glass; pick one in Settings → Appearance); a new lock screen (blurred wallpaper, clean ring).
- **Notification center** (SwayNotificationCenter): Super+N or the dot on the bar. Do not disturb, clear all, and quick toggles (night light, Bluetooth, power mode, lock).
- **On-screen volume and brightness bar** for the media and brightness keys.
- **Night light**: Super+Shift+N, the "night" button on the bar, or the notification center. Remembered across logins.
- **Bluetooth audio**: PipeWire Bluetooth support is installed and the bluetooth service is on. Super+B (or the "bt" item on the bar) scans, pairs, connects, and disconnects. Headphones switch over automatically.
- **Suspend and hibernate**: Suspend in the power menu (Super+Escape). The lid and sleep key are handled by elogind, and the screen locks before sleeping. Idle: lock after 10 minutes, screen off after 11. Hibernate appears only when a swap partition is active and the system boots with `resume=` (the installer's new `--swap` option sets this up; see below).
- **Battery**: power-profiles-daemon under OpenRC (power saver / balanced / performance from the bar, the power menu, or the notification center), plus gentler disk writeback.
- **Update notifications**: shortly after login, then every 6 hours, VesperOS checks the current channel (stable or beta) and shows a notification once per new version. Nothing is installed automatically. Turn it off with `touch ~/.config/vesper/no-update-notify`.
- **Installer**: a graphical front end (`vesper-install --gui`, "Install VesperOS" on the live desktop) plus dual boot on UEFI: `--alongside` adds a partition in the free space next to Windows, `--root-part` installs into a partition you pick, and the existing EFI partition and Windows Boot Manager are kept (Windows shows up in the boot menu). `--swap 8G` adds a swap partition on whole-disk installs. The terminal still shows the full plan and asks you to type the target before anything is written.
- **Containers**: `--net private` machines now get outbound internet through NAT (vesper0 bridge, nftables) when started, and still cannot reach host services. `vesper-ctl container net <name> shared|private` changes it later; `snapshot-delete <name> <snap>` removes a snapshot. The Containers window has a Private net toggle, Snapshots, and Delete snapshot. NixOS machines use a pinned, checksummed NixOS 26.05 image (with fallback).
- Existing users: configs you never edited (Hyprland, Waybar, launcher) switch to the 4.0 look on the first boot after updating; anything you changed is left alone. To adopt the new look anyway: `vesper-look-migrate --reset` (your old files are kept as `*.pre-4.0`).

Not in 4.0.0 (deferred): disk encryption in the installer, desktop environments inside containers, and desktop-mode hotswap (GPU/seat passthrough).

**[4.0.0-beta8](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta8)** — TTY hotswap login for Fedora and Debian: existing machines are repaired on hotswap start (idempotent). Fedora container images only ship `util-linux-core`/`agetty`, so getty hung after the username; beta8 installs `util-linux` (or `util-linux-login` when that package exists), relaxes `pam_loginuid`, and allows root on `tty1` in `/etc/securetty`. Debian minbase already has `systemd-sysv`/`login`, but `getty@tty1` is conditioned on `/dev/tty0` (now bound with the console) and often lacks `dbus` and `libpam-systemd` (installed on create and on hotswap start). `console-getty` is enabled and the default target is set to `multi-user`. Host nspawn stdin is `/dev/null` (the VT is bound as the guest console).

**[4.0.0-beta7](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta7)** — After the Containers GUI confirm dialog, hotswap start now honors `--yes` (`start <name> --yes` was previously ignored) and is launched in a new session so stopping greetd cannot kill it.

**[4.0.0-beta6](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta6)** — TTY hotswap: `create --hotswap` or `hotswap on` makes `start` stop the host Hyprland session, switch to a free VT, and boot the container's own init as a TTY login (vesper-nspawn, OpenRC on the host unchanged). When the container exits or fails to boot, the host session is restored. Escape: Ctrl+Alt+F2, then `doas vesper-ctl container stop <name>`. Existing machines default to off. The Containers GUI has a Hotswap toggle and an Enter (hotswap) action with a confirm dialog. Desktop-mode hotswap is deferred to 4.0 final.

**[4.0.0-beta5](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta5)** — Rollback: `vesper-update --list-versions` lists releases on stable and beta; `doas vesper-update --rollback [version]` reapplies that release (previous release if omitted), verifies SHA256, does not touch `/home`, user configs, containers, or the update channel, and deletes the download afterward. Settings has a Roll back button with a version text box. Rolling back below 3.0.0 warns that 2.x has no rollback or beta channel and that container tools will not work there, then asks for confirmation.

**[4.0.0-beta4](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta4)** — Removing a container (`vesper-ctl container remove` / delete, and the Containers GUI) also deletes that machine's fuzzel/desktop shortcuts (`vesper-<name>-*.desktop`). Orphan shortcuts for machines no longer in `/var/lib/machines` are pruned on `container list`, when the GUI manager opens, and on first-boot / `vesper-update` migrate.

**[4.0.0-beta3](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta3)** — `container start`/`shell`/`run` copy the host `resolv.conf` into the machine as a regular file instead of bind-mounting it, so apt/dpkg can replace `/etc/resolv.conf`. Debian and Ubuntu machines get an apt pin that blocks `systemd-resolved` (`/etc/apt/preferences.d/vesper`) and a `policy-rc.d` that skips service starts. Existing machines with a half-configured dpkg are repaired on start (`dpkg --configure -a`).

**[4.0.0-beta2](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta2)** — `container run` recovers the Hyprland session (`WAYLAND_DISPLAY`, `XDG_RUNTIME_DIR`, PipeWire, D-Bus) when doas or a desktop launcher strips the environment, and sets `MOZ_ENABLE_WAYLAND=1` for Firefox. Works from a terminal, the Containers GUI, and fuzzel shortcuts, including while the machine is stopped. `vesper-update` now orders preview < beta < final.

**[4.0.0-preview1](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-preview1)** — Container shortcuts (`.desktop` entries via `vesper-ctl container shortcut` / `shortcuts`), snapshots and clones (`snapshot` / `snapshots` / `restore` / `clone`), opt-in private network namespace (`--net private`, loopback only in this preview), more distros (`opensuse`, `void`, `nixos`), and a Containers window in `vesper-gui` (`vesper-ctl containers`). Desktop environments inside a container, and private-net NAT, are deferred. Firefox/`container run` on the host Hyprland desktop is unchanged.

**3.0.6** (also seeded here) — `vesper-update` stable/beta channels. Stable tracks [vesper-os](https://github.com/rawanaljarazi-create/vesper-os).
