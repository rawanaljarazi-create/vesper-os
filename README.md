# VesperOS 1.0.1

A custom **Alpine Linux** live (and installable) system with a clean, minimal
**Hyprland** (Wayland) desktop. Built as a hybrid BIOS+UEFI x86_64 ISO.

- Base: Alpine Linux 3.24 (`linux-lts` 6.18)
- Desktop: Hyprland, Waybar, foot, fuzzel
- Apps: Firefox, Thunar, PipeWire, NetworkManager (`nmtui` / `nmcli`), BlueZ
- Look: dark slate / cool gray / ice blue (no anime wallpapers or Hyprland splash)
- Default user: `vesper` / `vesper` (root is also `vesper`)
- Hostname: `vesper` — timezone defaults to **Asia/Amman**
- Hardware extras for the HP Notebook 15s (AMD Vega 3): `amdgpu` + Mesa, AMD
  microcode (`/boot/amd-ucode.img`), Realtek Wi-Fi/BT firmware

## Flash the ISO to a USB stick

The image is at `releases/vesperos-1.0.1-x86_64.iso`. Verify it first:

```bash
sha256sum -c releases/vesperos-1.0.1-x86_64.iso.sha256
```

**dd** (replace `sdX` with your USB device — this erases that disk):

```bash
sudo dd if=releases/vesperos-1.0.1-x86_64.iso of=/dev/sdX bs=4M status=progress conv=fsync
```

**Balena Etcher**, **Raspberry Pi Imager**, or **Mint’s USB Image Writer** also
work: pick the ISO and the USB stick, then flash.

**Ventoy:** copy `vesperos-1.0.1-x86_64.iso` onto a Ventoy USB and boot it from
the Ventoy menu. BIOS and UEFI are both supported.

## Try it in QEMU (Linux Mint / Ubuntu)

```bash
sudo apt install qemu-system-x86
qemu-system-x86_64 -m 2048 -smp 2 -cdrom releases/vesperos-1.0.1-x86_64.iso -boot d -vga virtio
```

Add `-enable-kvm` if `/dev/kvm` is available (much faster). For a serial-only
smoke test:

```bash
./scripts/make-iso.sh test
# or:
python3 scripts/qemu-boot-test.py releases/vesperos-1.0.1-x86_64.iso
```

Rebuild the ISO from this tree with `./scripts/make-iso.sh` (needs `xorriso`,
`squashfs-tools`, `grub-pc-bin`, `grub-efi-amd64-bin`, `mtools`, `cpio`, `zstd`).
`SKIP_TEST=1` skips the QEMU check. Work files live in `stage/` (safe to delete).

## Login and desktop

| Account | Password |
|---------|----------|
| `vesper` | `vesper` |
| `root`   | `vesper` |

Change both after you install to disk (`passwd` and `doas passwd`).

On a machine with a GPU, greetd autologins `vesper` into Hyprland. On a
headless/serial console (or QEMU without a DRM device), you get a text login
instead — start the desktop with `vesper-ctl desktop start` or
`vesper-ctl desktop safe` (software rendering). The GRUB entry **safe graphics**
forces that path (`vesper.safe=1`).

### Keybindings

| Key | Action |
|-----|--------|
| Super+Enter / Super+T | Terminal (foot) |
| Super+Space / Super+D | Launcher (fuzzel) |
| Super+E | Files (Thunar) |
| Super+W | Firefox |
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
- **Volume** — click to mute, scroll to change (pamixer)
- **Battery** — capacity / charging
- **power** — lock / logout / reboot / shutdown (fuzzel)

`vesper-ctl wifi` also opens `nmtui`. `vesper-ctl wifi list` uses `nmcli`.

## Install to disk

From the live session:

```bash
vesper-ctl install
# same as:
doas vesper-install
```

This is a **real VesperOS installer** (not `setup-alpine`). It:

1. Detects UEFI vs BIOS
2. Lets you pick a target disk, then asks you to type that device path to confirm
3. Partitions (UEFI: EFI + ext4 root; BIOS: bootable MBR ext4 root)
4. Copies this VesperOS system onto the disk (desktop, firmware, configs, accounts)
5. Writes `/etc/fstab`, hostname, timezone (default Asia/Amman)
6. Builds an initramfs and installs GRUB so the disk boots on its own

Preview without writing: `vesper-install --dry-run` or
`vesper-install --disk /dev/sda --dry-run`.

**The chosen disk is erased.** Use a spare drive, not the live USB.

## Layout

```
overlay/     files copied into the live rootfs (branding, configs, tools)
scripts/     make-iso.sh, wallpaper generator, live initramfs, QEMU test
releases/    finished ISO + SHA256
stage/       temporary rootfs / squashfs (safe to delete after a build)
```

## Screenshots

### Desktop (Hyprland + Waybar)
![VesperOS 1.0.1 Desktop](releases/screenshots/vesperos-1.0.1-desktop.png)

### App Launcher (fuzzel)
![VesperOS 1.0.1 Fuzzel](releases/screenshots/vesperos-1.0.1-fuzzel.png)

### Boot Menu (GRUB 2.12)
![VesperOS GRUB Boot Menu](releases/screenshots/vesperos-grub.png)
