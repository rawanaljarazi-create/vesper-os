# VesperOS 4.0 handoff

## 4.0.9 (6 Dec 2026, Asia/Amman)

Build `VESPER_BUILD=e520b924bd04`; beta and stable ISOs are the same build, both
version 4.0.9 (channel stamped differently). Fixes only: Waybar missing after
logging out and back in.

**Root cause (reproduced with a real logout/login through greetd in QEMU):**
`vesper-audio` starts PipeWire, WirePlumber and pipewire-pulse with `setsid`, so
they outlive the session. Their sockets live in `/run/user/$uid`, which is wiped at
logout. On the next login `vesper-audio` saw `pipewire` "running", started nothing,
and WirePlumber failed ("Failed to connect to PipeWire"), so the new session had no
Pulse server. Waybar's pulseaudio module then went into a fork/reconnect storm: each
try made libpulse **autospawn** (fork + `wait4`) a PulseAudio daemon and leaked a 64 MB
`memfd` ("pulseaudio") shared-memory pool (3,100+ fds after two minutes). Waybar's
main thread was stuck in that loop, so the bar never appeared and the log stopped at
the lines printed just before the module initialises ("Hyprland IPC starting",
"Loading persistent workspaces from Hyprland workspace rules"). A waybar with only a
plain custom module started fine; strace of the stuck waybar showed the fork/wait4
and `memfd_create("pulseaudio")` loop; the forked child is the `[waybar]` zombie.
The `hyprland/workspaces` module and `hyprctl workspacerules` ("unknown request" in
plain mode; `hyprctl -j workspacerules` returns `[]`) are NOT the cause, they are only
the last lines logged before the pulseaudio module. Waybar 0.15.0, Hyprland 0.54.3.
It can also happen on a first login if PipeWire is slow to come up.

Fix:
- `vesper-audio`: replaces PipeWire daemons left from a previous login (no
  `pipewire-0` socket after a 3 s grace period): kills them (then -9) and starts
  fresh.
- New `/etc/pulse/client.conf.d/50-vesper.conf` with `autospawn = no`: clients never
  fork a PulseAudio daemon; no more fork/fd storm if the server is missing.
- `vesper-waybar` rewritten as a session supervisor:
  - one loop per session: at start it stops older vesper-waybar loops and stray
    waybars of the user (so no duplicates);
  - exits when its Hyprland instance is gone (socket/pid/Wayland socket check each
    second), killing and reaping its waybar (no zombie);
  - watchdog: no `waybar` layer in `hyprctl layers` within 10 s (then 15, 20, ...) means
    kill and retry: full config, then the same config without the `pulseaudio`
    module, then `config-min.jsonc`; failed runs back off 1 to 8 s;
  - if Pulse is not up at start the bar starts without the volume module and is
    restarted with the full config as soon as the Pulse socket appears.
- Works for user `~/.config/waybar` configs too (the no-pulse variant is derived from
  whichever config is in use); no config rewrite or migration is needed, and
  `hyprland/workspaces` is unchanged.
- Existing installs get the fix with `vesper-update` (new files are in the overlay).
  Log out and in once afterwards.

Tests (QEMU/TCG, which is slow: waybar needs ~14 s to start there): on the 4.0.8
ISO a real logout/login reproduced the missing bar (stale PipeWire 2333/2368,
no `pulse/native`, waybar stuck, 3,100+ memfd fds). With the new scripts
copied in, the same stale state: PipeWire was replaced, the watchdog killed the first
waybar after 8 s (VM too slow) and the retry brought the bar up ("Bar configured",
waybar layer present, 37 fds); a second `vesper-waybar` replaced the first one
(one loop, one waybar); after logout no vesper-waybar/waybar/pipewire remained.
On the built 4.0.9 stable ISO: first login bar up in 2 s; logout/login with stale
PipeWire from the first session: replaced, bar up in 8 s on attempt 1, one loop,
37 fds. `sh -n` on both scripts; the no-pulse `sed` checked against the default config.

Not verified on hardware. The `hyprctl layers` watchdog assumes the layer namespace is
`waybar` (the default).

Beta ISO SHA256: `506024a92c46e14600cb9540ff7b574f3eac4d3718270b619d0d7e1a586d1d49`  `vesperos-4.0.9-x86_64.iso` (channel beta).
Stable ISO SHA256: `4514982f661a84c7fb11e98bd827a2898b1e72247b8bb11d4459af292e27df8a`  `vesperos-4.0.9-x86_64.iso` (channel stable).

## 4.0.8 (6 Dec 2026, Asia/Amman)

Build `VESPER_BUILD=f090a4efa50c`; beta and stable ISOs are the same build, both
version 4.0.8 (channel stamped differently). Fixes only the two brightness bugs.

**Root cause of brightness keys dying after a hotswap (reproduced in QEMU):**
`vesper-nspawn` mounted a fresh sysfs in the guest and ran
`mount -o remount,ro` on it. sysfs mounts in one network namespace share a
single superblock, and containers use the host network by default, so that
remount made the **host's** `/sys` read-only, and it stayed read-only after the
container exited. Every write to `/sys/class/backlight/*/brightness` then failed
with EROFS, even for root. Volume (PipeWire) and the wob OSD never touch sysfs,
so they kept working. Evidence: old `vesper-nspawn` with a minimal rootfs left
the VM's `/sys` as `sysfs /sys sysfs ro`; the new one leaves it `rw` while the
guest still sees it read-only. Any host-network container start did this, not
only hotswap. It was not udev/systemd group changes, video group loss, acpid or
brightnessctl: the container's udevd is masked and sysfs was read-only anyway.

Fix:
- `vesper-nspawn`: mount sysfs normally and make only that mount read-only
  (`mount -o remount,bind,ro`), never the shared superblock.
- New `/usr/local/sbin/vesper-backlight` (`fix|save|restore|step|status`): remounts
  `/sys` rw if a 4.0.7 container left it read-only, re-applies `video` g+w on
  the brightness files, saves/restores brightness in `/var/lib/vesper/backlight`
  (percent-based, never below 5% so the screen is not black).
- New OpenRC service `vesper-backlight` (boot runlevel): restore at boot, save at
  shutdown. `/etc/local.d/vesper-backlight.start` is a late-boot retry for panels
  that appear late.
- Hotswap: save brightness when the host session is stopped; on leave run
  `fix` then `restore` before greetd restarts.
- `vesper-osd` brightness keys fall back to `doas -n vesper-backlight step`
  (new `/etc/doas.d/vesper-backlight.conf`, group `video`, that one helper only).
- Existing installs: the first-boot hook `/etc/local.d/vesper-4.start` (runs even
  when the older updater did the update) enables and starts the service and heals
  `/sys`; `vesper-update` (4.0.8+) does the same during an update.

Tests (QEMU VM on the 4.0.7 ISO, plus unit tests): fake-sysfs unit test
`scripts/test-vesper-backlight.sh` (restore, percent kept when max changes,
5% clamp, black-screen raise, step up/down, state kept when device is gone);
in the VM, the first-boot hook added the service to the boot runlevel and started
it (idempotent on a second run), OpenRC stop/start (save/restore) ran, and
`vesper-backlight fix` healed a read-only `/sys`. The VM has no backlight device,
so real panel writes are untested on hardware.

Not saved on every key press (only at shutdown and hotswap enter): a hard power
loss loses the last change. The service never saves from a read-only state.

Beta ISO SHA256: `0ad791b5708da792eb349b325a956cb2033542544d17b74ecda17e4febf92bf8`  `vesperos-4.0.8-x86_64.iso` (channel beta).
Stable ISO SHA256: `27ec6517fe14700f030693bd7c766ff15cd2e36c0c007c258860311f448cd755`  `vesperos-4.0.8-x86_64.iso` (channel stable).

## 4.0.7 (5 Dec 2026, Asia/Amman)

Built from `VESPER_BUILD=d0660fbc68e7`. Beta ISO (channel beta) and stable ISO
(channel stable) are the same build; both are version 4.0.7. Stable is published
as `v4.0.7` on `rawanaljarazi-create/vesper-os`; the beta twin as `v4.0.7` on
the beta repo. The stable `v4.0.0` release/tag was deleted earlier and is not reused.

**True root cause of "nothing can be clicked" after the night button
(reproduced in QEMU with real pointer clicks, Hyprland 0.54.3, waybar from the image):**
`vesper-nightlight` ended every toggle with `pkill -43 -x waybar` (SIGRTMIN+8,
to refresh the bar module `"signal": 8`). Sending that signal to waybar
deadlocks its main thread (`wchan=futex_do_wait` for good) and leaves a worker
thread spinning at 100% CPU. A deadlocked waybar means every bar button is dead:
Settings, notifications, launcher, power, the night button itself. The same
signal was sent from the swaync quick-setting, so both click paths froze the bar.
Control: a fresh waybar answers clicks; after `pkill -43 -x waybar` alone it never
does. The signal line has been there since the first 4.0 night light, so the
4.0.6 shader removal could not fix it. The shader was never the cause.

**Why 4.0.6 had no tint:** `wlsunset -t 4000 -T 4000` exits at once with
"high temp (4000) must be higher than low (4000) temp" (wlsunset 0.4.0). Even
with valid args, wlsunset's gamma control fails on drivers without a gamma LUT
("gamma control of output Virtual-1 failed" in QEMU), so it is not reliable.

Fix: (1) `vesper-nightlight` never signals waybar. (2) The waybar module polls
(`"interval": 2`, no `signal`) and also refreshes after its own click
(exec-on-event). (3) The tint is the compositor screen shader
(`/usr/share/vesper/hypr/nightlight.frag`) again, so it works on every GPU.
Everything else (notify-send) stays detached (`setsid`, no stdin). `wlsunset`
stays in the image, unused.

Verified in QEMU on the final stable ISO with real clicks: bar night button on
(shader set, label orange, waybar main thread idle, no busy thread), swaync
Night light toggle off and on, control center closes on outside click, Settings
button still opens the Settings window afterwards. `scripts/qemu-vm.py` and
`scripts/qemu-nightlight-check.sh` are the reusable harness.

Updater (simulated with a wget shim and fixtures): stable-channel 4.0.0
(`VESPER_BUILD=988e4d42d78c`) sees stable 4.0.7 as "update available"; with only
3.0.6 published it refuses without downgrading. A beta-channel 4.0.6 runs
`doas vesper-update --channel stable` (no downgrade message, channel file
becomes stable) and then sees 4.0.7 as "update available". `update-channel`
is excluded from the system overlay, so an update never changes the channel.

After updating, restart the bar once (log out and in, or `pkill waybar`; the
`vesper-waybar` supervisor restarts it). A user copy of
`~/.config/waybar/config.jsonc` overrides the system one; it is harmless now
(nothing sends the signal) but only refreshes the night label on click.

Beta ISO SHA256: `259935e55a1454e95afb84bc5166384a3fd6113ce338b7219e15d5b06a068353`  `vesperos-4.0.7-x86_64.iso` (channel beta).
Stable ISO SHA256: `dbd2c0e9740f45de1178a70b07727c84f9335c323dae5d4e6beed9393ddf9478`  `vesperos-4.0.7-x86_64.iso` (channel stable).

## 4.0.6 (5 Dec 2026, Asia/Amman)

Published on the beta repo as a normal (non-prerelease) release, `v4.0.6`.
The same build is the first stable 4.x, published as `v4.0.0`
(`VESPER_BUILD=988e4d42d78c`). The earlier stable 4.0.0 tag/release was
removed; 3.0.6 is Latest until this is published. `ver_lt` already orders
4.0.5 < 4.0.6.

Root cause: `vesper-nightlight` set `decoration:screen_shader` to
`/usr/share/vesper/hypr/nightlight.frag`. That Hyprland post-process can
leave the desktop unable to accept clicks after the Waybar or notification-
center toggle (or Super+Shift+N). The command itself returned, but the
compositor's shader pass broke input.

Fix: prefer `hyprsunset` if present, otherwise `wlsunset` (already in the
image) at a constant ~4000K via gamma-control. Start it with `setsid`, no
stdin, in the background so waybar/swaync are not blocked. Never create a
layer-shell surface. On apply/restore, clear any leftover screen shader
with `[[EMPTY]]`. The state file `~/.config/vesper/nightlight` is unchanged
and still restored at login.

ISO SHA256: `4962863fd86f3b2f0541cb37cbc6ba156fbe1aaa180c1acb57bc90b3c36603da`  `vesperos-4.0.6-x86_64.iso`.
Stable 4.0.0 ISO SHA256: `9908bb7e669559a79fd68d86845d81e016e8f84b1936ae798fa40f9bfb734072`  `vesperos-4.0.0-x86_64.iso`.



## 4.0.5 (5 Dec 2026, Asia/Amman)

Published on the beta repo as a normal (non-prerelease) release, `v4.0.5`.
The same build is published on stable as `v4.0.0` (`VESPER_BUILD=7dccdf3a1fb9`).
`ver_lt` already orders 4.0.4 < 4.0.5, and 4.0.0 < 4.0.5 as versions.

Root cause: `doas vesper-update` on a 4.0.x install said the installed
version was newer than the channel (Hashem: "downgrades are not supported")
because beta ISOs did not ship `/etc/vesper/update-channel`, so the updater
defaulted to stable and queried `rawanaljarazi-create/vesper-os` `/releases/latest`
(3.0.6). 4.0.x > 3.0.6, so it refused. The same thing would happen after
stable 4.0.0 exists if the updater only compared version numbers (4.0.4 > 4.0.0).

Fixes:
- Beta images write `beta` to `/etc/vesper/update-channel`. If that file is
  missing, 4.0.1–4.0.5 and pre-release installs are treated as beta.
- The updater lists releases and installs the highest version, with
  `/releases/latest` only as a fallback.
- `/etc/os-release` carries `VESPER_BUILD`. A matching build (stable 4.0.0
  and beta 4.0.5) is up to date, not an upgrade or a downgrade.
- Existing 4.0.2+ updaters can reach 4.0.5 on their own once the channel is
  beta (`doas vesper-update --channel beta`), because they already follow
  `/releases/latest` on the beta repo. They cannot get there while pointed
  at stable (even after 4.0.0 is published, 4.0.4 > 4.0.0). One-liner below.

ISO SHA256: `e4b6ab6a44e5c8d82a186c48db0aae63bb563b67dc50dbcfb1971f8ad0382c51`  `vesperos-4.0.5-x86_64.iso`.
Stable 4.0.0 ISO SHA256: `4735a13b7c9d15ea6ab661df6b01e6b544070e97773a31b0266680b4752464e4`  `vesperos-4.0.0-x86_64.iso`.

One-liner if the installed updater still queries stable:

```
doas vesper-update --channel beta && doas vesper-update
```



## 4.0.4 (5 Dec 2026, Asia/Amman)

Published on the beta repo as a normal (non-prerelease) release, `v4.0.4`.
Not on stable. `ver_lt` already orders 4.0.3 < 4.0.4.

Super+N did nothing on a 4.0.2/4.0.3 install whose `~/.config/hypr/hyprland.conf`
was still a pre-4.0 file: it lacked the 4.0 binds (including
`bind = $mainMod, N, exec, swaync-client -t -sw`) and started `mako`, so a
manual `swaync` failed with "Could not acquire notification name". The
hash-based look-migrate missed that file (it was not an unmodified known
default), and the look-4.0 mark then skipped later rewrites.

`vesper-look-migrate` now runs on every update and first boot for each user
home and `/etc/skel`. A hyprland.conf is treated as pre-4.0 if it has
`exec-once` mako/dunst/swaybg, or if it does not source
`/usr/share/vesper/hypr/hyprland.conf` and has no `swaync-client` bind.
It is moved to `hyprland.conf.pre-4.0.bak` (timestamped if that name
exists) and replaced with the thin 4.0 default; the update log prints the
backup path. Pre-4.0 Waybar, Fuzzel, Foot, wob, and Mako configs are
backed up the same way (user copies retired so `/etc/xdg` applies). Already-4.0
configs are never touched. `~/.config/vesper/wallpaper` is not written.

`vesper-desktop-start` runs `pkill -x mako` and `pkill -x dunst` for the
current user before starting swaync. The packaged Hyprland config does
not start mako.

ISO SHA256: `cddf98173387c3ed5b7c244ffe95eab11687b3b0d0680c6dffe0a594d7218b3b`  `vesperos-4.0.4-x86_64.iso`.



## 4.0.3 (5 Dec 2026, Asia/Amman)

Published on the beta repo as a normal (non-prerelease) release, `v4.0.3`.
Not on stable. `ver_lt` already orders 4.0.2 < 4.0.3.

On 4.0.2, a saved wallpaper in `~/.config/vesper/wallpaper` was applied, but
a leftover `exec-once = swaybg -i /usr/share/vesper/wallpaper.png -m fill`
in the user's `~/.config/hypr/*.conf` (from an older release) ran at login
and covered it. `vesper-wallpaper` by hand exited 0.

`vesper-look-migrate` now, on every update and first boot (even when the
look-4.0 mark already exists), walks each user home and `/etc/skel` and
replaces `^\s*exec-once\s*=\s*swaybg .*` with
`exec-once = /usr/local/bin/vesper-wallpaper`. If that exec-once is already
present, the swaybg line is deleted. Idempotent; other lines are untouched.
`vesper-desktop-start` re-applies the saved wallpaper after 2 seconds.

Manual one-liner (then log out/in, or run `vesper-wallpaper`):

```
sed -i 's|^[[:space:]]*exec-once[[:space:]]*=[[:space:]]*swaybg .*|exec-once = /usr/local/bin/vesper-wallpaper|' ~/.config/hypr/*.conf
```

ISO SHA256: `9ba281dabf894f2a974d4c052b881773e5759435e3445f6eff4d6f89a89c5823`  `vesperos-4.0.3-x86_64.iso`.



## 4.0.2 (5 Dec 2026, Asia/Amman)

Published on the beta repo as a normal (non-prerelease) release, `v4.0.2`.
Not on stable. `ver_lt` already orders 4.0.1 < 4.0.2.

The wallpaper chosen in Settings → Appearance (Dusk / Aurora / Contours /
Glass) did not survive a reboot; the desktop went back to the default.

Root cause: `vesper-wallpaper FILE` already writes `~/.config/vesper/wallpaper`
and the Hyprland session already calls `vesper-wallpaper` with no argument
at login. Settings, though, only launched `vesper-wallpaper` when it was
found on PATH, otherwise it started `swaybg` directly — the image changed
on the current session and was never saved. After reboot, `vesper-wallpaper`
found no saved path and applied `/usr/share/vesper/wallpaper.png`. The
Appearance combo also always opened on "Default (Dusk)", so the UI did not
show the saved pick.

Fixes:
- Settings always writes `~/.config/vesper/wallpaper` itself, then calls
  `/usr/local/bin/vesper-wallpaper` by absolute path.
- The combo is restored from the saved path.
- `vesper-wallpaper` writes the path atomically without depending on
  `readlink -f`. If the saved file is temporarily missing, it tries the
  same basename under `/usr/share/vesper/wallpapers/` and never deletes or
  overwrites the saved line unless a new FILE is given.
- `vesper-desktop-start` also applies the saved wallpaper so it comes back
  after login and after a hotswap restore even if a user hyprland.conf
  dropped the exec-once line.
- `vesper-look-migrate` and `vesper-update` do not write or reset
  `~/.config/vesper/wallpaper`.

ISO SHA256: `d2862ed364224f6dcaf5e9934f52c976bebd56ff8194a525b696467852b523cf`  `vesperos-4.0.2-x86_64.iso`.



## 4.0.1 (5 Dec 2026, Asia/Amman)

Published on the beta repo as a normal (non-prerelease) release, `v4.0.1`.
Not on stable. `ver_lt` already orders 4.0.0 < 4.0.1.

The full 4.0 waybar (and Pulse) was fine on a normal boot. It only crashed
into `config-min.jsonc` after *leaving* a hotswap container, with
`shared memfd open() failed: No file descriptors available`, Pulse socket
errors, `fork(): Out of memory`, and a segfault.

Root cause: `hotswap_restore` only ran `rc-service greetd start`. Stopping
greetd does not reap session processes started with `setsid` (`pipewire`,
`pipewire-pulse`, `wireplumber`) or the `vesper-waybar` restart loop and
the OSD (`wob`). Those kept running against a dead compositor, left stale
sockets in `/run/user/<uid>` (pulse, pipewire-0, wayland, hypr), and the
new session then started a second bar/audio stack on top — an fd storm.

Fixes:
- On hotswap start, stop greetd, then kill the user's leftover session
  processes (compositor, waybar, PipeWire stack, wob, portals) and remove
  stale runtime sockets.
- On restore, do that cleanup again, close the supervisor's extra fds so
  they are not inherited, then start greetd and switch back to the host VT.
- `vesper-waybar` raises the soft nofile limit, waits for the Pulse socket,
  and retries the full config a few times with backoff before `config-min`.

Volume and brightness *levels* already changed; the on-screen wob bar did
not appear. `vesper-osd` started wob in the background of a short-lived
key-bind script, so wob was SIGHUP'd when the script exited. After hotswap,
a leftover wob (or pid file) could also stay bound to the old Wayland
display. `vesper-osd` now starts wob with `setsid`/`nohup`, relaunches it
if it is not on the current `WAYLAND_DISPLAY`, and is started with the
session from `vesper-desktop-start`. Hyprland layer rules keep the `wob`
namespace above windows. OSD writes to the fifo are non-blocking.

ISO SHA256: `98e0a6b7e107e8bc9affd90f58481346aa7b05fbe08c59807318a86a0a4be521`  `vesperos-4.0.1-x86_64.iso`.


## 4.0.0-beta8 (3 Dec 2026, Asia/Amman)

TTY hotswap login for Fedora and Debian, published on the beta repo as a
normal (non-prerelease) release, `v4.0.0-beta8`. Ubuntu already worked on
hardware. Applied to new images at create and to existing machines on
hotswap start (idempotent).

Root causes:
- Fedora official container images ship `agetty` (`util-linux-core`) but not
  `/bin/login`. After the username, getty execs login and appears to hang
  (never reaches `Password:`). On Fedora 43 the file is in `util-linux`;
  some releases split it as `util-linux-login`. Also `/etc/securetty` listed
  only `console` (root would be refused on tty1), and `pam_loginuid` is
  required (EPERM in a container can fail the session). There was no
  `/etc/pam.d/login` until the package was installed. nss-systemd was not
  the hang (files nss succeeds for local users).
- Debian minbase already includes `systemd-sysv`, `login`, and `util-linux`,
  but `getty@tty1.service` has `ConditionPathExists=/dev/tty0` and we only
  bound `/dev/console` and `/dev/tty1`, so the enabled getty never started.
  `console-getty` was not enabled. `dbus` and `libpam-systemd` were missing.
  Default target was `graphical.target`.

Fixes:
- `ensure_hotswap_getty` installs `util-linux-login` or `util-linux` on
  Fedora when `/bin/login` is missing, and `systemd-sysv`, `login`,
  `util-linux`, `dbus`, `libpam-systemd` on Debian/Ubuntu when missing.
- Relaxes `pam_loginuid` from required to optional, extends `/etc/securetty`
  with tty0/tty1/console/pts, enables `console-getty` and `getty@tty1`,
  sets default target to `multi-user`.
- `vesper-nspawn --console` also binds the host tty as `/dev/tty0`, and
  accepts a pty (`/dev/pts/N`) for tests.
- Ships the earlier local change: nspawn stdin is `</dev/null` instead of
  `<>/dev/tty$_vt` (the VT is already bound as the guest console). Ubuntu
  continued to work with this.

Verified on the box by booting the existing Fedora and Debian rootfs with
`--boot --console` on a pty: after `root`, both reached `Password:`.
Hardware GPU/VT hotswap itself was not re-tested here.

ISO SHA256: `f6b9b6c49d4b6ed2b3687b7cb865113347d9ca54d6e5c171e1ab839633e2debe`  `vesperos-4.0.0-beta8-x86_64.iso`.


## 4.0.0-beta7 (2 Dec 2026, Asia/Amman)

Only this fix, published on the beta repo as a normal (non-prerelease) release,
`v4.0.0-beta7`. The Containers GUI confirmed hotswap, then called
`start <name> --yes`, but `start` only parsed flags before the name, so it
still demanded a TTY confirmation and failed.

- `start` now accepts `--yes` before or after the name.
- After the GUI dialog, start is run with `--yes` in a new session (`setsid`)
  so the hotswap supervisor survives greetd stopping.

ISO SHA256: `6ef29bebee878576a9a23ecfbcbc03cd6e0fb35659dea264fbd0ccf470bcf506`  `vesperos-4.0.0-beta7-x86_64.iso`.

## 4.0.0-beta6 (2 Dec 2026, Asia/Amman)

TTY-only hotswap, published on the beta repo as a normal (non-prerelease)
release, `v4.0.0-beta6`. Desktop-mode hotswap is deferred to Saturday / 4.0
final (see below).

- `vesper-ctl container create <name> <distro> --hotswap` stores `hotswap=1`
  in `.vesper-machine`. `hotswap <name> [on|off]` changes it later. Existing
  machines without the flag stay off.
- `start` on a hotswap machine warns and confirms (y/N; `--yes` skips),
  cleanly stops greetd (the Hyprland session) via OpenRC, switches to a free
  VT (tty8 preferred; tty2 reserved for escape), and boots the guest's own
  init with `vesper-nspawn --boot --console /dev/ttyN` as a TTY login. The
  host remains BusyBox init + OpenRC (no systemd on the host).
- When the container powers off or fails to boot, the host VT and greetd
  session are restored.
- Escape: Ctrl+Alt+F2 (a host getty is started on tty2 if needed), then
  `doas vesper-ctl container stop <name>`.
- Containers GUI: a Hotswap toggle (create and existing machines) and an
  Enter (hotswap) action with a confirm dialog, evening palette.

`ver_lt` already orders beta5 < beta6. Testers on beta5: `doas vesper-update`
then reboot.

ISO SHA256: `5a3334ec2c4833f90a50953e0bc26d9573711c89d0e0cc4c742ba8c7bc346a7c`  `vesperos-4.0.0-beta6-x86_64.iso`.

## 4.0.0-beta5 (2 Dec 2026, Asia/Amman)

Only this feature, published on the beta repo as a normal (non-prerelease)
release, `v4.0.0-beta5`. Rollback is done here so Saturday should not redo it.

- `vesper-update --list-versions` lists published releases from both
  vesper-os (stable) and vesper-os-beta.
- `doas vesper-update --rollback [version]` rolls back to that version
  (with or without a leading `v`). With no argument it picks the previous
  published release. It is explicit, so older versions do not need `--force`.
- Downloads the release ISO to a temp dir, verifies SHA256 against the
  published value, applies the system overlay the same way as a normal
  update, then deletes the download on success and on failure (`cleanup`
  always removes the work dir). Works from a text console.
- Never touches `/home`, user configs, or `/var/lib/machines`. The current
  update channel (`/etc/vesper/update-channel`) is kept (already excluded
  from updater rsync).
- Settings → System: a Roll back button, with a text box under it for the
  exact version (e.g. `3.0.6` or `4.0.0-beta2`). Runs
  `vesper-update --rollback <version> --yes` with elevation and shows
  output. An unknown version prints a clear error.

- If the target is older than 3.0.0, warn that 2.x has no rollback or beta
  channel and that container tools will not work there, then require
  confirmation (CLI y/N or `--yes`; Settings uses a confirm dialog).

`ver_lt` already orders beta4 < beta5. Testers on beta4: `doas vesper-update`
then reboot.

ISO SHA256: `06f60ea063667b23ebe24811465f579e680937a63d3e50d7371429909645c326`  `vesperos-4.0.0-beta5-x86_64.iso`.

## 4.0.0-beta4 (2 Dec 2026, Asia/Amman)

Only this fix, published on the beta repo as a normal (non-prerelease) release,
`v4.0.0-beta4`. After deleting the fedora container, the "Firefox (fedora)"
fuzzel entry was left behind.

- `container remove` / `delete` (and the GUI manager, which calls it) also
  deletes `vesper-<name>-*.desktop` under the invoking user's
  `~/.local/share/applications` (real user via DOAS_USER/SUDO_USER) and, simply,
  every home under `/home` plus `/root`.
- `update-desktop-database` is run on a touched directory when that tool exists.
- Orphan `vesper-*.desktop` files whose machine is gone from `/var/lib/machines`
  are pruned on `container list` (also when the Containers GUI opens), in
  `vesper-ready.start`, and in `migrate_to_current`.

`ver_lt` already orders beta3 < beta4. Testers on beta3: `doas vesper-update`
then reboot. Leftover launchers are removed on list/GUI open, first boot, or
the next `container remove`.

ISO SHA256: `e4d9bee655eeeac38dfd39e1ae5a6cd0dd8a2901253f39e339f8dfd5c7eccd0c`  `vesperos-4.0.0-beta4-x86_64.iso`.

## 4.0.0-beta3 (2 Dec 2026, Asia/Amman)

Only this fix, published on the beta repo as a normal (non-prerelease) release,
`v4.0.0-beta3`. Hashem hit apt/dpkg failures inside an Ubuntu 24.04 container:
systemd-resolved's postinst could not replace the bind-mounted `/etc/resolv.conf`
("device busy" / cannot install the stub symlink), units were masked, and the
transaction left tzdata, python3, and networkd-dispatcher half-configured.

- `vesper-nspawn` and `vesper-container` now copy the host `resolv.conf` into
  the rootfs as a regular file at each start/shell/run (and at create). A guest
  symlink is replaced. The host file is never bind-mounted.
- Debian/Ubuntu machines get `/etc/apt/preferences.d/vesper` pinning
  `systemd-resolved` at `Pin-Priority: -1`, plus a `policy-rc.d` that exits 101
  so dpkg does not try to start services without a systemd bus.
- If `/var/lib/dpkg/updates` is non-empty or packages are in a half-configured
  / unpacked / reinstreq state, and the machine is not booted, start/shell/run
  run `dpkg --configure -a` once. A stuck `systemd-resolved` is purged (it is
  pinned and masked here). If the machine is already running, a hint is printed
  instead.

`ver_lt` already orders beta2 < beta3. Testers on beta2: `doas vesper-update`
(beta channel) then reboot. For an existing Ubuntu machine that already failed
apt: stop it if it is running, then `vesper-ctl container shell <name>` (repair
runs automatically). If anything is still broken: `dpkg --configure -a` and
`apt-get -f install`.

ISO SHA256: `0a5764e0c1919b80885bda82878c6bfb7f988369fd2dd022b274737ce9c9b6c3`  `vesperos-4.0.0-beta3-x86_64.iso`.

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

- Hotswap desktop mode: a container DE/display manager on real hardware
  (GPU/input/seat passthrough: `/dev/dri`, `/dev/input`, `/dev/tty*`,
  `/run/udev`), with a TTY/Desktop mode selector. beta6 is TTY-only.
  TTY login for Ubuntu/Fedora/Debian shipped in 4.0.0-beta8; do not redo it.

Rollback / downgrade (`--rollback`, `--list-versions`, Settings Roll back)
shipped in 4.0.0-beta5. Do not redo it Saturday.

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
  force-push. Keep laptop model names and the previous host distro out of public text.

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

The OpenRouter key was deleted, so do not use FREE_LLM_API_KEY.

## 4.0.0 final (shipped 2026-12-05, beta repo only)

Release: https://github.com/rawanaljarazi-create/vesper-os-beta/releases/tag/v4.0.0
(normal release, not a prerelease; assets: ISO + .sha256). NOT published to the
stable vesper-os repo (per the run's instructions); do that separately when
Hashem says so.

    12d6603b94e1d39e23d4cdfe589180bdab2cfe661b1c369b5b3732e9ab01fef8  vesperos-4.0.0-x86_64.iso

ver_lt checked: 4.0.0 > 4.0.0-beta8..beta2 > 4.0.0-preview1 > 3.0.6.

Shipped (see the README changelog for the user-facing text):
- Look: /usr/share/vesper/hypr/hyprland.conf is the full system config; the skel
  ~/.config/hypr/hyprland.conf is a thin `source =` wrapper. The skel waybar/fuzzel
  copies are gone (the /etc/xdg ones apply). vesper-look-migrate (called from
  /etc/local.d/vesper-4.start AND the new migrate_to_current) replaces only configs
  whose normalized hash matches an old default; marker /var/lib/vesper/look-4.0.done,
  `--reset` forces it. Wallpapers: scripts/gen-wallpapers-4.py.
- Lock screen = swaylock (/etc/swaylock/config, lock.png), idle = swayidle
  (vesper-idle). hyprlock/hypridle/hyprsunset/hyprpaper are NOT packaged in
  Alpine 3.24, so they were not used. Night light = Hyprland screen_shader
  (nightlight.frag), off = `[[EMPTY]]`.
- swaync (mako stays as fallback), wob OSD (vesper-osd), vesper-bluetooth,
  power-profiles-daemon (OpenRC service vesper-power-profiles), elogind lid/suspend,
  hibernate only with active swap + resume= (vesper-grub-theme adds resume=UUID from
  fstab swap). musl SIGRTMIN=35, so waybar signals are `pkill -43/-44` (busybox pkill
  rejects RTMIN+N).
- swaync crashed intermittently in QEMU when the control center opened (D-Bus
  NoReply); vesper-desktop-start sets GSK_RENDERER=cairo without hardware GL and runs
  swaync in a restart loop (log: $XDG_RUNTIME_DIR/swaync.log). Cause unknown; watch
  it on hardware.
- Update notifications: vesper-update-notify (180 s after login, then every 6 h,
  once per version; opt-out ~/.config/vesper/no-update-notify; not on live).
- Installer: vesper-gui install (front end; confirmation still typed in foot),
  vesper-install --alongside / --root-part / --efi-part / --swap. Dual boot is UEFI
  only and never formats the ESP. GRUB gets a Windows Boot Manager entry.
- Containers: vesper-nat (nftables table inet vesper_nat, bridge vesper0
  10.77.0.1/24, veth moved by pid) on start for --net private; `net` and
  `snapshot-delete` subcommands; GUI Private net / Snapshots / Delete snapshot.
  NixOS pinned to a checksummed hydra build with fallbacks.
- Trailer: trailer/index.html (self-contained, Web Audio score) and
  trailer/vesperos-4.0-trailer.mp4 (52 s, chrome CDP frames + OfflineAudioContext
  WAV). Real Hyprland shots: trailer/shots/*.png from scripts/qemu-shots-4.py
  (QEMU+KVM, virtio-vga). 10-lock.png is unusable (swaylock paints slowly in the VM),
  so it is not in the trailer.

Deferred, and why:
- Disk encryption in the installer: not lean or safe to add and test in one run
  (LUKS + initramfs + GRUB cryptodisk). Next candidate.
- Desktop environments inside containers and desktop-mode hotswap (GPU/seat
  passthrough): too risky without hardware testing.
- hyprlock/hypridle/hyprsunset: not in Alpine 3.24 (swaylock/swayidle/shader instead).
- Stable 3.x patch: skipped (nothing trivially needed).
- Stable repo publish of 4.0.0: not done per instructions.

Not verified on real hardware: Bluetooth pairing/audio, suspend/hibernate/lid,
brightness keys, PPD effect, dual-boot install, NAT on a real host (tested in nested
netns), lock screen on a GPU, swaync stability, the pinned NixOS download.
