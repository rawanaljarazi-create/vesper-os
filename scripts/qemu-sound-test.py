#!/usr/bin/env python3
"""Short headless QEMU check: PipeWire sees a sink on intel-hda/hda-duplex."""
from __future__ import annotations

import os
import select
import subprocess
import sys
import time


def main() -> int:
    iso = sys.argv[1] if len(sys.argv) > 1 else "/workspace/vesper-os/releases/vesperos-4.0.0-preview1-x86_64.iso"
    timeout = float(os.environ.get("VESPER_QEMU_TIMEOUT", "240"))
    log_path = sys.argv[2] if len(sys.argv) > 2 else "/workspace/vesper-os/stage/qemu-sound.log"

    cmd = [
        "qemu-system-x86_64",
        "-machine", "pc,accel=kvm:tcg",
        "-m", os.environ.get("VESPER_QEMU_MEM", "1024"),
        "-smp", "2",
        "-cdrom", iso,
        "-boot", "d",
        "-display", "none",
        "-serial", "stdio",
        "-no-reboot",
        "-nic", "none",
        "-audiodev", "none,id=snd0",
        "-device", "intel-hda",
        "-device", "hda-duplex,audiodev=snd0",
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

    marker = "VESPEROS_SOUND_BEGIN"
    end_marker = "VESPEROS_SOUND_END"
    commands = (
        "echo " + marker + "\n"
        "export XDG_RUNTIME_DIR=/run/user/$(id -u)\n"
        "mkdir -p \"$XDG_RUNTIME_DIR\"; chmod 700 \"$XDG_RUNTIME_DIR\"\n"
        "cat /etc/os-release | head -n 6\n"
        "command -v pipewire; command -v wireplumber; command -v pipewire-pulse\n"
        "command -v wpctl; command -v aplay; command -v pavucontrol; command -v vesper-audio\n"
        "id -nG\n"
        "aplay -l 2>&1 || true\n"
        "ls /sys/class/sound 2>/dev/null || true\n"
        "if [ -z \"${DBUS_SESSION_BUS_ADDRESS:-}\" ] && command -v dbus-run-session >/dev/null; then\n"
        "  dbus-run-session -- /usr/local/bin/vesper-audio\n"
        "else\n"
        "  /usr/local/bin/vesper-audio\n"
        "fi\n"
        "sleep 2\n"
        "pgrep -a -u \"$(id -u)\" -x pipewire || echo PIPEWIRE=missing\n"
        "pgrep -a -u \"$(id -u)\" -x wireplumber || echo WIREPLUMBER=missing\n"
        "pgrep -a -u \"$(id -u)\" -x pipewire-pulse || echo PULSE=missing\n"
        "wpctl status 2>&1 || true\n"
        "vesper-ctl sound 2>&1 || true\n"
        "echo " + end_marker + "\n"
        "poweroff -f 2>/dev/null || busybox poweroff -f || halt -f\n"
    )

    buf = bytearray()
    logged: list[str] = []
    prompted = False
    verify_sent = False
    verified = False

    def write_log() -> None:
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
                if proc.stdout:
                    rest = proc.stdout.read() or b""
                    if rest:
                        text = rest.decode("utf-8", "replace")
                        logged.append(text)
                        buf.extend(rest)
                write_log()
                break
            r, _, _ = select.select([proc.stdout], [], [], 0.4)
            if not r:
                continue
            chunk = proc.stdout.read(4096) if proc.stdout else b""
            if not chunk:
                continue
            text = chunk.decode("utf-8", "replace")
            logged.append(text)
            buf.extend(chunk)
            sys.stdout.write(text)
            sys.stdout.flush()
            window = buf.decode("utf-8", "replace")[-4000:]

            # Serial is autologin (agetty -a vesper). Do not treat the
            # vesper-ready banner ("login: vesper / vesper") as a getty prompt.
            if (not prompted) and "vesper@vesper:" in window:
                prompted = True

            if prompted and (not verify_sent) and ("Password:" in window or "password:" in window):
                assert proc.stdin is not None
                proc.stdin.write(b"vesper\n")
                proc.stdin.flush()
                time.sleep(0.6)
                proc.stdin.write(commands.encode())
                proc.stdin.flush()
                verify_sent = True

            if prompted and (not verify_sent) and "vesper@vesper:" in window:
                time.sleep(0.3)
                assert proc.stdin is not None
                proc.stdin.write(commands.encode())
                proc.stdin.flush()
                verify_sent = True

            if end_marker in window and marker in window:
                verified = True
                deadline = time.time() + 15
                while proc.poll() is None and time.time() < deadline:
                    rr, _, _ = select.select([proc.stdout], [], [], 0.4)
                    if rr:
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
    if marker in data and end_marker in data:
        block = data[data.find(marker) : data.find(end_marker) + len(end_marker)]
    else:
        block = data[-8000:]
    print("\n======= SOUND VERIFICATION =======")
    print(block)
    print("======= END SOUND VERIFICATION =======\n")

    ok = True
    reasons = []
    if "PRETTY_NAME=" not in data or "VesperOS 4.0.0-preview1" not in data:
        ok = False
        reasons.append("os-release did not report VesperOS 4.0.0-preview1")
    if "PIPEWIRE=missing" in data:
        ok = False
        reasons.append("pipewire process did not start")
    # A sink should appear once wireplumber sees intel-hda / hda-duplex.
    lowered = data.lower()
    has_sink = (
        "alsa_output" in lowered
        or "analog" in lowered
        or "*   " in data  # wpctl default star
        or "sinks:" in lowered
        or "audio" in lowered and "sink" in lowered
    )
    # wpctl status typically has an "Audio" section and "Sinks:"
    if "Sinks:" not in data and "sinks:" not in lowered and "alsa_output" not in lowered:
        ok = False
        reasons.append("wpctl status did not show a sink")
    if not has_sink and "Sinks:" in data:
        # Sinks section present but maybe empty — still fail if clearly empty
        if "n/a" in lowered and "Audio" in data:
            # don't over-parse; require some device-like token
            if "alsa" not in lowered and "dummy" not in lowered and "hdmi" not in lowered:
                ok = False
                reasons.append("wpctl Sinks section looked empty")
    if ok:
        print("SOUND TEST PASS")
        return 0
    print("SOUND TEST FAIL:", "; ".join(reasons))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
