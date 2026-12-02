# VesperOS 4.0 handoff

## 4.0.0-beta2 (2 Dec 2026, Asia/Amman)

Shipped only on vesper-os-beta as a normal (non-prerelease) release, tag
`v4.0.0-beta2`. Hashem hit `Error: no DISPLAY environment variable specified`
when launching Firefox from the Containers GUI (fedora was stopped). Cause:
the GUI wrapped `run` in `doas`, which cleared `WAYLAND_DISPLAY` /
`XDG_RUNTIME_DIR` / PipeWire / D-Bus, and `cmd_run` did not recover them.

Fix: `discover_gui_session` fills those from `/run/user/<uid>` (wayland-*
socket, X11 socket, hypr runtime dir). `run` always sets
`MOZ_ENABLE_WAYLAND=1` when a Wayland socket is present. The GUI no longer
pre-wraps `run` with doas, so a live session env is captured before
elevation. Shortcuts still call `vesper-ctl container run`, which now
discovers the session if the env is empty. A stopped machine is fine: `run`
is a one-off session and does not need `container start`. `ver_lt` treats
preview < beta < rc < final so 4.0.0-preview1 < 4.0.0-beta2 < 4.0.0.

Testers already on preview1: `doas vesper-update` (beta channel) then reboot.

ISO SHA256: `139ebf32ca52fca85fc6df6d4e633efd093ebfdfdadd83e09af47f80ad0fd8e3`  `vesperos-4.0.0-beta2-x86_64.iso`.

## Preview 1

Preview shipped today (2 Dec 2026, Asia/Amman) as **v4.0.0-preview1**, only on
the beta repo: https://github.com/rawanaljarazi-create/vesper-os-beta

Do not publish this tag or ISO to rawanaljarazi-create/vesper-os (stable).
Publish the Saturday 4.0.0 final as a normal (non-prerelease) GitHub release
on vesper-os-beta first; when it is ready for everyone, also publish it on
vesper-os. `/releases/latest` ignores GitHub prereleases, so keep 4.0 builds
on the beta repo as regular releases.

## Done in this preview

- Desktop shortcuts: `vesper-ctl container shortcut <name> <app> [title]`
  writes `~/.local/share/applications/vesper-<name>-<app>.desktop` that
  launches `vesper-ctl container run …`. `shortcuts <name>` scans guest
  `.desktop` files and wraps them. Fuzzel picks them up from the user
  applications dir.
- Snapshots and clones (machine must be stopped; rsync copy under
  `/var/lib/machines/.snapshots/<name>/<snap>`):
  `snapshot`, `snapshots`, `restore`, `clone`.
- Private network (opt-in): `create … --net private` and
  `start … --net private` pass nspawn `--private-network` (new netns,
  loopback only). Default remains shared host network. GUI `run` of
  Firefox is unchanged.
- More distros: `create <name> opensuse|void|nixos` (plus the existing
  alpine/debian/ubuntu/arch/fedora). openSUSE Tumbleweed LXC tarball,
  Void official ROOTFS, NixOS Hydra `containerTarball`.
- Container manager GUI: `vesper-gui containers` / `vesper-ctl containers`,
  evening palette, also a "Containers" desktop entry and a Settings button.

`container run` / Firefox / host-uid / userns / 3.0.4 isolation were not
intentionally changed. `migrate_to_current` and first-boot hooks are
unchanged. `/etc/vesper/update-channel` is still excluded from updater rsync.

## Left for Saturday 5 Dec 18:00

- Desktop environments *inside* a container (nested GNOME/KDE/Weston session).
  Today a guest app still runs on the host Hyprland desktop via `run`.
- Private-network NAT: veth + `vesper0` bridge + MASQUERADE so a private
  netns still has internet. The live ISO currently has `ip` but not
  iptables/nftables; add one of those, then finish host-side veth move
  (nspawn must not `exec unshare` when PRIVATE_NET=1 so the parent stays
  in the host netns). Until then, `--net private` is isolation only.
- Harden NixOS create if Hydra's latest-finished URL is flaky; consider a
  pinned successful build. Confirm `/sbin/init` and writable `/nix/store`.
- `ver_lt` now orders preview < beta < rc < final (done in beta2). Confirm
  the 4.0.0 final is seen as newer than 4.0.0-beta2 before publishing it.
- Optional: snapshots of a running machine (freeze or sync while booted),
  deleting a snapshot, GUI restore, private-net toggle in the GUI.
- When 4.0.0 is ready: changelog + official version strings, ISO, tag
  `v4.0.0`, release on vesper-os-beta, then on stable vesper-os. No
  force-push. Do not mention any laptop model or Linux Mint.

## Beta switch (for testers on 3.0.6)

```
doas vesper-update --channel beta
doas vesper-update
```

Then reboot. Switch back without downgrading:

```
doas vesper-update --channel stable
```

Preview ISO SHA256:

    3ccaee64aa7be7d2523eef2c69ea2c8540b6b7f086b19144fd3f7b279aeb1d09  vesperos-4.0.0-preview1-x86_64.iso
