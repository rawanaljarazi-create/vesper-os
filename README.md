# VesperOS beta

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

## Current beta

**[VesperOS 4.0.0-beta8](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta8)**
(`vesperos-4.0.0-beta8-x86_64.iso`, ~672 MiB)

```
f6b9b6c49d4b6ed2b3687b7cb865113347d9ca54d6e5c171e1ab839633e2debe  vesperos-4.0.0-beta8-x86_64.iso
```

## Changelog

> **Hotswap status (TTY):** Ubuntu works on hardware. Fedora and Debian TTY login are fixed in 4.0.0-beta8 (Fedora images were missing `/bin/login`; Debian `getty@tty1` needs `/dev/tty0`, plus `dbus`/`libpam-systemd`). Desktop-mode hotswap is still deferred. If you get stuck, press Ctrl+Alt+F2 and run `doas vesper-ctl container stop <name>`.

**[4.0.0-beta8](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta8)** — TTY hotswap login for Fedora and Debian: existing machines are repaired on hotswap start (idempotent). Fedora container images only ship `util-linux-core`/`agetty`, so getty hung after the username; beta8 installs `util-linux` (or `util-linux-login` when that package exists), relaxes `pam_loginuid`, and allows root on `tty1` in `/etc/securetty`. Debian minbase already has `systemd-sysv`/`login`, but `getty@tty1` is conditioned on `/dev/tty0` (now bound with the console) and often lacks `dbus` and `libpam-systemd` (installed on create and on hotswap start). `console-getty` is enabled and the default target is set to `multi-user`. Host nspawn stdin is `/dev/null` (the VT is bound as the guest console).

**[4.0.0-beta7](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta7)** — After the Containers GUI confirm dialog, hotswap start now honors `--yes` (`start <name> --yes` was previously ignored) and is launched in a new session so stopping greetd cannot kill it.

**[4.0.0-beta6](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta6)** — TTY hotswap: `create --hotswap` or `hotswap on` makes `start` stop the host Hyprland session, switch to a free VT, and boot the container's own init as a TTY login (vesper-nspawn, OpenRC on the host unchanged). When the container exits or fails to boot, the host session is restored. Escape: Ctrl+Alt+F2, then `doas vesper-ctl container stop <name>`. Existing machines default to off. The Containers GUI has a Hotswap toggle and an Enter (hotswap) action with a confirm dialog. Desktop-mode hotswap is deferred to 4.0 final.

**[4.0.0-beta5](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta5)** — Rollback: `vesper-update --list-versions` lists releases on stable and beta; `doas vesper-update --rollback [version]` reapplies that release (previous release if omitted), verifies SHA256, does not touch `/home`, user configs, containers, or the update channel, and deletes the download afterward. Settings has a Roll back button with a version text box. Rolling back below 3.0.0 warns that 2.x has no rollback or beta channel and that container tools will not work there, then asks for confirmation.

**[4.0.0-beta4](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta4)** — Removing a container (`vesper-ctl container remove` / delete, and the Containers GUI) also deletes that machine's fuzzel/desktop shortcuts (`vesper-<name>-*.desktop`). Orphan shortcuts for machines no longer in `/var/lib/machines` are pruned on `container list`, when the GUI manager opens, and on first-boot / `vesper-update` migrate.

**[4.0.0-beta3](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta3)** — `container start`/`shell`/`run` copy the host `resolv.conf` into the machine as a regular file instead of bind-mounting it, so apt/dpkg can replace `/etc/resolv.conf`. Debian and Ubuntu machines get an apt pin that blocks `systemd-resolved` (`/etc/apt/preferences.d/vesper`) and a `policy-rc.d` that skips service starts. Existing machines with a half-configured dpkg are repaired on start (`dpkg --configure -a`).

**[4.0.0-beta2](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-beta2)** — `container run` recovers the Hyprland session (`WAYLAND_DISPLAY`, `XDG_RUNTIME_DIR`, PipeWire, D-Bus) when doas or a desktop launcher strips the environment, and sets `MOZ_ENABLE_WAYLAND=1` for Firefox. Works from a terminal, the Containers GUI, and fuzzel shortcuts, including while the machine is stopped. `vesper-update` now orders preview < beta < final.

**[4.0.0-preview1](https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0-preview1)** — Container shortcuts (`.desktop` entries via `vesper-ctl container shortcut` / `shortcuts`), snapshots and clones (`snapshot` / `snapshots` / `restore` / `clone`), opt-in private network namespace (`--net private`, loopback only in this preview), more distros (`opensuse`, `void`, `nixos`), and a Containers window in `vesper-gui` (`vesper-ctl containers`). Desktop environments inside a container, and private-net NAT, are deferred. Firefox/`container run` on the host Hyprland desktop is unchanged.

**3.0.6** (also seeded here) — `vesper-update` stable/beta channels. Stable tracks [vesper-os](https://github.com/rawanaljarazi-create/vesper-os).
