#!/usr/bin/env python3
"""Graphical QEMU boot: screenshot the desktop, check ACPI, test power button."""
from __future__ import annotations

import json
import os
import select
import socket
import subprocess
import sys
import time

ISO_DEFAULT = "/workspace/vesper-os/releases/vesperos-1.0.3-x86_64.iso"
SHOT_DEFAULT = "/workspace/vesper-os/releases/screenshots/vesperos-1.0.3-desktop.png"
LOG_DEFAULT = "/workspace/vesper-os/stage/qemu-verify.log"
QMP_PORT = 4555

CHECKS = r"""echo VESPEROS_VERIFY_BEGIN
cat /etc/os-release
echo '--- cmdline ---'
cat /proc/cmdline
echo '--- acpi firmware ---'
if [ -d /sys/firmware/acpi ]; then echo ACPI_FW=ok; ls /sys/firmware/acpi | head; else echo ACPI_FW=missing; fi
echo '--- acpi=off ---'
if grep -Eqw 'acpi=off|noacpi|acpi=noirq' /proc/cmdline; then echo ACPI_CMDLINE=disabled; else echo ACPI_CMDLINE=enabled; fi
echo '--- acpid ---'
command -v acpid; command -v acpi; command -v acpi_listen; command -v upower; command -v start-hyprland
rc-service acpid status || true
pgrep -a acpid || echo 'pgrep acpid: none'
rc-update show default 2>/dev/null | tr -s ' ' | grep -E 'acpid|dbus|elogind' || true
echo '--- session ---'
pgrep -a start-hyprland || echo 'pgrep start-hyprland: none'
pgrep -a Hyprland || echo 'pgrep Hyprland: none'
pgrep -a waybar || echo 'pgrep waybar: none'
pgrep -a swaybg || echo 'pgrep swaybg: none'
test -x /usr/bin/start-hyprland && echo START_HYPRLAND=ok
grep -n disable_hyprland_guiutils_check /home/vesper/.config/hypr/hyprland.conf || true
echo VESPEROS_VERIFY_END
"""


def qmp_connect(timeout: float = 15) -> socket.socket:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(5)
            s.connect(("127.0.0.1", QMP_PORT))
            # greeting
            try:
                s.recv(4096)
            except socket.timeout:
                pass
            qmp_cmd(s, '{"execute":"qmp_capabilities"}')
            return s
        except (FileNotFoundError, ConnectionRefusedError, socket.timeout, OSError) as e:
            last = e
            time.sleep(0.2)
    raise RuntimeError(f"QMP connect failed: {last}")


def qmp_cmd(sock: socket.socket, cmd: str) -> str:
    sock.sendall((cmd + "\n").encode())
    sock.settimeout(8)
    data = b""
    try:
        while True:
            chunk = sock.recv(8192)
            if not chunk:
                break
            data += chunk
            if b"\n" in chunk:
                break
    except socket.timeout:
        pass
    return data.decode("utf-8", "replace")


def main() -> int:
    iso = sys.argv[1] if len(sys.argv) > 1 else ISO_DEFAULT
    shot = sys.argv[2] if len(sys.argv) > 2 else SHOT_DEFAULT
    log_path = sys.argv[3] if len(sys.argv) > 3 else LOG_DEFAULT
    timeout = float(os.environ.get("VESPER_QEMU_TIMEOUT", "180"))
    mem = os.environ.get("VESPER_QEMU_MEM", "1536")

    if not os.path.isfile(iso):
        print(f"ISO not found: {iso}", file=sys.stderr)
        return 2

    os.makedirs(os.path.dirname(shot), exist_ok=True)
    os.makedirs(os.path.dirname(log_path), exist_ok=True)

    # Prefer KVM via sudo when /dev/kvm is not group-accessible.
    qemu = ["qemu-system-x86_64"]
    if os.path.exists("/dev/kvm"):
        if os.access("/dev/kvm", os.R_OK | os.W_OK):
            qemu = ["qemu-system-x86_64", "-enable-kvm"]
        else:
            qemu = ["sudo", "-n", "qemu-system-x86_64", "-enable-kvm"]

    cmd = qemu + [
        "-machine", "pc",
        "-m", mem,
        "-smp", "2",
        "-cdrom", iso,
        "-boot", "d",
        "-vga", "virtio",
        "-display", "none",
        "-serial", "stdio",
        "-no-reboot",
        "-nic", "none",
        "-qmp", f"tcp:127.0.0.1:{QMP_PORT},server,nowait",
    ]
    print("QEMU:", " ".join(cmd), flush=True)
    start = time.time()
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,
    )

    buf = bytearray()
    logged: list[str] = []
    checks_sent = False
    shot_taken = False
    powerdown_sent = False
    got_begin = False
    got_end = False
    desktop_wait_from = None

    def write_log() -> None:
        with open(log_path, "w", encoding="utf-8", errors="replace") as fh:
            fh.write("".join(logged))

    qmp = None
    try:
        while time.time() - start < timeout:
            if proc.poll() is not None and not powerdown_sent:
                print(f"QEMU exited early (code {proc.returncode})")
                break
            if proc.poll() is not None and powerdown_sent:
                break

            ready, _, _ = select.select([proc.stdout], [], [], 0.4)
            if ready:
                chunk = os.read(proc.stdout.fileno(), 4096)
                if chunk:
                    buf.extend(chunk)
                    text = chunk.decode("utf-8", "replace")
                    logged.append(text)
                    sys.stdout.write(text)
                    sys.stdout.flush()

            data = buf.decode("utf-8", "replace")
            if desktop_wait_from is None and (
                "live is ready" in data
                or "vesper:~" in data
                or "vesper@vesper" in data
            ):
                desktop_wait_from = time.time()
                print("\n[verify] serial is up, waiting for desktop...", flush=True)

            # Give Hyprland / Waybar time to appear after login
            if desktop_wait_from and not shot_taken and time.time() - desktop_wait_from >= 20:
                try:
                    if qmp is None:
                        qmp = qmp_connect()
                    # png first, ppm fallback
                    os.makedirs(os.path.dirname(shot), exist_ok=True)
                    resp = qmp_cmd(
                        qmp,
                        json.dumps({
                            "execute": "screendump",
                            "arguments": {"filename": shot, "format": "png"},
                        }),
                    )
                    if "error" in resp.lower() or not os.path.exists(shot):
                        ppm = shot.rsplit(".", 1)[0] + ".ppm"
                        qmp_cmd(
                            qmp,
                            json.dumps({
                                "execute": "screendump",
                                "arguments": {"filename": ppm},
                            }),
                        )
                        if os.path.exists(ppm) and not os.path.exists(shot):
                            subprocess.run(["convert", ppm, shot], check=False)
                            if not os.path.exists(shot):
                                # raw ppm keep; try pil
                                try:
                                    from PIL import Image
                                    Image.open(ppm).save(shot)
                                except Exception as e:
                                    print(f"[verify] png convert failed: {e}", flush=True)
                    if os.path.exists(shot):
                        print(f"\n[verify] screenshot: {shot} ({os.path.getsize(shot)} bytes)", flush=True)
                        shot_taken = True
                    else:
                        print(f"\n[verify] screenshot failed: {resp}", flush=True)
                        shot_taken = True  # don't loop
                except Exception as e:
                    print(f"\n[verify] screenshot error: {e}", flush=True)
                    shot_taken = True

            if shot_taken and not checks_sent and proc.stdin:
                proc.stdin.write(CHECKS.encode())
                proc.stdin.flush()
                checks_sent = True
                print("\n[verify] sent in-guest checks", flush=True)

            if "VESPEROS_VERIFY_BEGIN" in data:
                got_begin = True
            if "VESPEROS_VERIFY_END" in data and got_begin and not powerdown_sent:
                got_end = True
                try:
                    if qmp is None:
                        qmp = qmp_connect()
                    print("\n[verify] sending QMP system_powerdown", flush=True)
                    resp = qmp_cmd(qmp, '{"execute":"system_powerdown"}')
                    print(f"[verify] QMP resp: {resp.strip()}", flush=True)
                    powerdown_sent = True
                    # give acpid time to power off
                    powerdown_at = time.time()
                except Exception as e:
                    print(f"[verify] system_powerdown failed: {e}", flush=True)
                    powerdown_sent = True

            if powerdown_sent:
                # wait up to 25s for qemu to exit
                if proc.poll() is not None:
                    break
                if time.time() - start > timeout:
                    break
                # inner deadline after powerdown
                # (handled by loop timeout too)
        else:
            print(f"\n[verify] timed out after {timeout:.0f}s", flush=True)

        # If powerdown was sent, wait a bit more for exit
        if powerdown_sent and proc.poll() is None:
            for _ in range(25):
                if proc.poll() is not None:
                    break
                time.sleep(1)

        rc = proc.poll()
        powerdown_ok = powerdown_sent and rc is not None
        if proc.poll() is None:
            print("[verify] QEMU still running; forcing quit", flush=True)
            try:
                if qmp:
                    qmp_cmd(qmp, '{"execute":"quit"}')
            except Exception:
                pass
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            powerdown_ok = False

        write_log()
        data = "".join(logged)
        print("\n======== VERIFY SUMMARY ========", flush=True)
        print(f"screenshot: {'yes' if os.path.exists(shot) else 'NO'} {shot}")
        for key, ok in [
            ("os-release 1.0.3", "VesperOS 1.0.3" in data),
            ("ACPI firmware", "ACPI_FW=ok" in data),
            ("ACPI cmdline enabled", "ACPI_CMDLINE=enabled" in data),
            ("acpid binary", "acpid" in data and "command -v acpid" not in data or "/sbin/acpid" in data or "STARTED" in data or "status: started" in data),
            ("acpid running", "pgrep acpid: none" not in data and "acpid" in data),
            ("start-hyprland binary", "START_HYPRLAND=ok" in data),
            ("start-hyprland running", "pgrep start-hyprland: none" not in data and "start-hyprland" in data),
            ("Hyprland running", "pgrep Hyprland: none" not in data and "Hyprland" in data),
            ("waybar running", "pgrep waybar: none" not in data and "waybar" in data),
            ("swaybg running", "pgrep swaybg: none" not in data and "swaybg" in data),
            ("system_powerdown shut down VM", powerdown_ok),
        ]:
            print(f"  {'OK' if ok else 'FAIL'}  {key}")
        print(f"QEMU exit: {rc}  log: {log_path}", flush=True)
        return 0 if powerdown_ok and os.path.exists(shot) else 1
    finally:
        write_log()
        if qmp:
            try:
                qmp.close()
            except Exception:
                pass
        if proc.poll() is None:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
