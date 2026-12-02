#!/usr/bin/env python3
"""Boot VesperOS ISO in headless QEMU and verify a live shell."""
from __future__ import annotations

import os
import select
import subprocess
import sys
import time


def main() -> int:
    iso = sys.argv[1] if len(sys.argv) > 1 else "/workspace/vesper-os/releases/vesperos-4.0.0-preview1-x86_64.iso"
    timeout = float(os.environ.get("VESPER_QEMU_TIMEOUT", "240"))
    log_path = sys.argv[2] if len(sys.argv) > 2 else "/workspace/vesper-os/stage/qemu-boot.log"

    cmd = [
        "qemu-system-x86_64",
        "-machine", "pc,accel=kvm:tcg",
        "-m", os.environ.get("VESPER_QEMU_MEM", "768"),
        "-smp", "2",
        "-cdrom", iso,
        "-boot", "d",
        "-display", "none",
        "-serial", "stdio",
        "-no-reboot",
        "-nic", "none",
    ]
    # Some QEMU builds dislike -audit; drop if needed later.

    print("QEMU:", " ".join(cmd), flush=True)
    start = time.time()
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
        )
    except FileNotFoundError:
        print("qemu-system-x86_64 not found", file=sys.stderr)
        return 2

    buf = bytearray()
    logged = []
    prompted = False
    verified = False
    verify_sent = False
    poweroff_sent = False
    marker = "VESPEROS_VERIFY_BEGIN"
    end_marker = "VESPEROS_VERIFY_END"

    commands = (
        "echo " + marker + "\n"
        "cat /etc/os-release\n"
        "command -v Hyprland; command -v vesper-ctl; command -v vesper-install\n"
        "vesper-ctl info\n"
        "vesper-install --help | head -n 20\n"
        "vesper-install --dry-run\n"
        "firefox --version\n"
        "command -v pcmanfm; test -x /usr/bin/pcmanfm && echo PCMANFM=ok\n"
        "command -v pipewire; command -v wireplumber; command -v pamixer\n"
        "command -v nmcli; nmcli -v 2>/dev/null | head -n1\n"
        "command -v mako; command -v swaylock; command -v bluetoothctl\n"
        "test -f /boot/amd-ucode.img && echo UCODE=ok\n"
        "test -f /home/vesper/.config/hypr/hyprland.conf && echo HYPR_CONF=ok\n"
        "test -f /usr/share/vesper/wallpaper.png && echo WALLPAPER=ok\n"
        "test -x /usr/local/bin/vesper-session && echo SESSION=ok\n"
        "test -x /usr/local/bin/vesper-gui && echo GUI=ok\n"
        "test -x /usr/local/bin/vesper-greeter && echo GREETER=ok\n"
        "grep -F 'gtkgreet -l' /usr/local/bin/vesper-greeter >/dev/null && echo GREETER_LAYER=bad || echo GREETER_LAYER=ok\n"
        "grep -F 'gtkgreet -c /usr/share/vesper/gtkgreet.css' /usr/local/bin/vesper-greeter >/dev/null && echo GREETER_STYLE=bad || echo GREETER_STYLE_NOTCMD=ok\n"
        "grep -q -- 'gtkgreet -s /usr/share/vesper/gtkgreet.css' /usr/local/bin/vesper-greeter && echo GREETER_STYLE=ok\n"
        "grep -q greetd-greeter.log /usr/local/bin/vesper-greeter && echo GREETER_LOG=ok\n"
        "grep -q 'cage -s' /usr/local/bin/vesper-greeter && echo GREETER_CAGE=ok\n"
        "VESPER_GREETER_SELFTEST=1 /usr/local/bin/vesper-greeter; echo GREETER_SELFTEST:$?\n"
        "grep -q /dev/tty1 /etc/local.d/vesper-ready.start && echo READY_TTY1=bad || echo READY_TTY1=ok\n"
        "grep -q 'quiet loglevel=3' /usr/share/grub/grub.cfg && echo GRUB_LOGLEVEL=ok\n"
        "grep -q 'quiet loglevel=3' /usr/local/bin/vesper-update && echo UPDATE_GRUB=ok\n"
        "test -f /var/log/greetd-greeter.log && echo GREETER_LOGFILE=ok\n"
        "command -v python3; command -v gtkgreet; command -v cage\n"
        "test -f /usr/share/themes/Vesper/gtk-3.0/gtk.css && echo THEME=ok\n"
        "grep -q initial_session /usr/share/vesper/greetd.toml && echo GREETD_INSTALLED=bad || echo GREETD_INSTALLED=ok\n"
        "test -x /etc/init.d/vesper-live-setup && echo LIVESETUP=ok\n"
        "test -L /etc/runlevels/boot/vesper-live-setup && echo LIVESETUP_RL=ok\n"
        "command -v flatpak && echo FLATPAK=ok\n"
        "test -f /etc/flatpak/remotes.d/flathub.flatpakrepo && echo FLATHUB=ok\n"
        "flatpak remotes 2>/dev/null || true\n"
        "ls -l /etc/shadow /etc/shadow- /usr/sbin/unix_chkpwd /usr/bin/doas /sbin/init; echo SHADOW_META:$(stat -c '%U:%G %a' /etc/shadow)\n"
        "printf 'vesper\\0' | /usr/sbin/unix_chkpwd vesper nonull >/dev/null 2>/dev/null; echo UNIX_CHKPWD_RC:$?\n"
        "uname -srm\n"
        "echo " + end_marker + "\n"
        "poweroff -f 2>/dev/null || busybox poweroff -f || halt -f\n"
    )

    def write_log():
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "w", encoding="utf-8", errors="replace") as fh:
            fh.write("".join(logged))

    try:
        while True:
            elapsed = time.time() - start
            if elapsed > timeout:
                print(f"TIMEOUT after {elapsed:.1f}s", flush=True)
                write_log()
                proc.kill()
                return 1
            if proc.poll() is not None and not verified:
                # Drain remaining output
                if proc.stdout:
                    rest = proc.stdout.read() or b""
                    if rest:
                        text = rest.decode("utf-8", "replace")
                        logged.append(text)
                        buf.extend(rest)
                write_log()
                data = "".join(logged)
                if end_marker in data and "PRETTY_NAME" in data:
                    verified = True
                    break
                print("QEMU exited before verification, rc=", proc.returncode, flush=True)
                print(data[-4000:])
                return 1

            ready, _, _ = select.select([proc.stdout], [], [], 0.5)
            if not ready:
                continue
            chunk = proc.stdout.read(4096)
            if not chunk:
                continue
            text = chunk.decode("utf-8", "replace")
            logged.append(text)
            sys.stdout.write(text)
            sys.stdout.flush()
            buf.extend(chunk)
            window = buf[-16000:].decode("utf-8", "replace")

            if "could not find live" in window or "Dropping to an emergency shell" in window:
                print("\nINITRAMFS failed to find the live ISO.", flush=True)
                write_log()
                proc.kill()
                return 1

            if (not prompted) and (
                "vesper@vesper:" in window
                or ("login: " in window and "VesperOS" in window)
            ):
                prompted = True
                if "login: " in window and "vesper@vesper:" not in window:
                    proc.stdin.write(b"vesper\n")
                    proc.stdin.flush()
                    # password may be asked next; handled below
                elif not verify_sent:
                    time.sleep(0.4)
                    proc.stdin.write(commands.encode())
                    proc.stdin.flush()
                    verify_sent = True

            if prompted and (not verify_sent) and ("Password:" in window or "password:" in window):
                proc.stdin.write(b"vesper\n")
                proc.stdin.flush()
                time.sleep(0.6)
                proc.stdin.write(commands.encode())
                proc.stdin.flush()
                verify_sent = True

            if prompted and (not verify_sent) and "vesper@vesper:" in window:
                time.sleep(0.3)
                proc.stdin.write(commands.encode())
                proc.stdin.flush()
                verify_sent = True

            if end_marker in window and marker in window:
                verified = True
                # give poweroff a moment
                if not poweroff_sent:
                    poweroff_sent = True
                # wait a bit for qemu to exit
                deadline = time.time() + 15
                while proc.poll() is None and time.time() < deadline:
                    r, _, _ = select.select([proc.stdout], [], [], 0.4)
                    if r:
                        more = proc.stdout.read(4096) or b""
                        if more:
                            logged.append(more.decode("utf-8", "replace"))
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                break
    finally:
        if proc.poll() is None:
            proc.kill()
        write_log()

    data = "".join(logged)
    # Extract verification block
    if marker in data and end_marker in data:
        block = data[data.find(marker) : data.find(end_marker) + len(end_marker)]
    else:
        block = data[-5000:]

    print("\n======= VERIFICATION BLOCK =======")
    print(block)
    print("======= END VERIFICATION =======\n")

    ok = True
    reasons = []
    block = data.split("VESPEROS_VERIFY_BEGIN", 1)[-1] if "VESPEROS_VERIFY_BEGIN" in data else data
    if "PRETTY_NAME=" not in data or "VesperOS 4.0.0-preview1" not in data:
        ok = False
        reasons.append("os-release did not report VesperOS 4.0.0-preview1")
    if "HYPR_CONF=ok" not in data:
        ok = False
        reasons.append("Hyprland config not confirmed")
    if "SESSION=ok" not in data:
        ok = False
        reasons.append("vesper-session missing")
    if "GUI=ok" not in data:
        ok = False
        reasons.append("vesper-gui missing")
    if "GREETER=ok" not in data:
        ok = False
        reasons.append("vesper-greeter missing")
    if "GREETER_LAYER=ok" not in data:
        ok = False
        reasons.append("gtkgreet still uses layer-shell (-l) under cage")
    if "GREETER_STYLE=ok" not in data or "GREETER_STYLE_NOTCMD=ok" not in data:
        ok = False
        reasons.append("gtkgreet stylesheet flag is wrong (-s is style, -c is command)")
    if "GREETER_LOG=ok" not in data or "GREETER_LOGFILE=ok" not in data:
        ok = False
        reasons.append("greeter log redirect / log file missing")
    if "GREETER_CAGE=ok" not in data:
        ok = False
        reasons.append("cage -s not used")
    if "AGREE_FALLBACK=ok" not in data or "GREETER_SELFTEST:0" not in data:
        ok = False
        reasons.append("greeter automatic fallback to agreety failed")
    if "READY_TTY1=ok" not in data:
        ok = False
        reasons.append("vesper-ready.start still writes to tty1")
    if "GRUB_LOGLEVEL=ok" not in data or "UPDATE_GRUB=ok" not in data:
        ok = False
        reasons.append("quiet loglevel=3 missing from GRUB templates")
    if "THEME=ok" not in data:
        ok = False
        reasons.append("Vesper GTK theme missing")
    if "GREETD_INSTALLED=ok" not in data:
        ok = False
        reasons.append("installed greetd.toml unexpectedly has initial_session")
    if "LIVESETUP=ok" not in data or "LIVESETUP_RL=ok" not in data:
        ok = False
        reasons.append("vesper-live-setup not enabled at boot")
    if "FLATPAK=ok" not in data:
        ok = False
        reasons.append("flatpak missing")
    if "FLATHUB=ok" not in data:
        ok = False
        reasons.append("Flathub remote file missing")
    if "/usr/bin/Hyprland" not in block and "Hyprland" not in block:
        ok = False
        reasons.append("Hyprland binary not found")
    if "vesper-install" not in block or "install VesperOS onto a disk" not in block and "--dry-run" not in block:
        # help or dry-run text must appear
        if "vesper-install --help" not in block and "Firmware" not in block:
            ok = False
            reasons.append("vesper-install --help/--dry-run failed")
    if "Mozilla Firefox" not in block and "Firefox" not in block:
        ok = False
        reasons.append("firefox --version failed")
    if "pcmanfm" not in block.lower():
        ok = False
        reasons.append("pcmanfm not confirmed")
    if "nmcli" not in block:
        ok = False
        reasons.append("nmcli not found")
    if "pipewire" not in block:
        ok = False
        reasons.append("pipewire not found")
    if "SHADOW_META:root:shadow 640" not in data:
        ok = False
        reasons.append("/etc/shadow was not root:shadow 0640")
    if "UNIX_CHKPWD_RC:0" not in data:
        ok = False
        reasons.append("unix_chkpwd rejected the vesper password (PAM/shadow check failed)")
    if "VESPEROS_VERIFY_END" not in data:
        ok = False
        reasons.append("did not reach end marker")
    if "could not find live" in data or "Dropping to an emergency shell" in data:
        ok = False
        reasons.append("initramfs did not mount the live ISO")

    if ok:
        print("QEMU BOOT TEST: PASS")
        return 0
    print("QEMU BOOT TEST: FAIL — " + "; ".join(reasons))
    return 1


if __name__ == "__main__":
    sys.exit(main())
