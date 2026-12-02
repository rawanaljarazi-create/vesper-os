#!/usr/bin/env python3
"""One-shot QEMU graphical screenshot. Never retries. Short timeout."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time


def qmp(sock: socket.socket, cmd: str) -> bytes:
    sock.sendall((cmd + "\n").encode())
    sock.settimeout(5)
    data = b""
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
            if b"\n" in chunk:
                break
    except socket.timeout:
        pass
    return data


def main() -> int:
    iso = sys.argv[1] if len(sys.argv) > 1 else "/workspace/vesper-os/releases/vesperos-4.0.0-preview1-x86_64.iso"
    out = sys.argv[2] if len(sys.argv) > 2 else "/workspace/vesper-os/releases/vesperos-boot.png"
    wait = float(os.environ.get("VESPER_SHOT_WAIT", "45"))
    sock_path = "/tmp/vesper-qmp.sock"
    try:
        os.unlink(sock_path)
    except FileNotFoundError:
        pass

    cmd = [
        "qemu-system-x86_64",
        "-machine", "pc,accel=kvm:tcg",
        "-m", "1536",
        "-smp", "2",
        "-cdrom", iso,
        "-boot", "d",
        "-vga", "virtio",
        "-display", "none",
        "-serial", "null",
        "-no-reboot",
        "-nic", "none",
        "-qmp", f"unix:{sock_path},server,nowait",
    ]
    print("QEMU screenshot:", " ".join(cmd), flush=True)
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    time.sleep(1)
    if proc.poll() is not None:
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        print("QEMU exited early:", err[-2000:])
        return 1

    print(f"waiting {wait:.0f}s for boot...", flush=True)
    time.sleep(wait)

    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect(sock_path)
        # greeting
        try:
            s.recv(4096)
        except socket.timeout:
            pass
        qmp(s, '{ "execute": "qmp_capabilities" }')
        # screendump (ppm if png support missing — try png first)
        resp = qmp(s, '{ "execute": "screendump", "arguments": { "filename": "%s", "format": "png" } }' % out)
        text = resp.decode("utf-8", "replace")
        if "error" in text.lower() or not os.path.exists(out):
            ppm = out.rsplit(".", 1)[0] + ".ppm"
            qmp(s, '{ "execute": "screendump", "arguments": { "filename": "%s" } }' % ppm)
            if os.path.exists(ppm) and not os.path.exists(out):
                # convert ppm->png if possible
                conv = subprocess.run(["python3", "-c", f"""
from pathlib import Path
p=Path({ppm!r})
data=p.read_bytes()
# leave ppm if no converter; try Pillow-less: just keep ppm and report
print('wrote', p, p.stat().st_size)
"""], check=False)
                if os.path.exists(ppm) and not os.path.exists(out):
                    out_used = ppm
                else:
                    out_used = out
            else:
                out_used = out if os.path.exists(out) else ppm
        else:
            out_used = out
        qmp(s, '{ "execute": "quit" }')
        s.close()
    except Exception as exc:
        print(f"screenshot failed: {exc}")
        proc.kill()
        return 1

    proc.wait(timeout=10)
    if os.path.exists(out):
        print(f"SCREENSHOT: {out} ({os.path.getsize(out)} bytes)")
        return 0
    alt = out.rsplit(".", 1)[0] + ".ppm"
    if os.path.exists(alt):
        print(f"SCREENSHOT: {alt} ({os.path.getsize(alt)} bytes) [ppm; png encode unavailable]")
        return 0
    print("SCREENSHOT: not captured (QEMU ran; no image file)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
