#!/usr/bin/env python3
"""Persistent QEMU helper (4.0.7 night-light click-freeze reproduction/regression).
Run scripts/qemu-nightlight-check.sh in the guest after clicking the bar night button.
  vm.py start ISO      boot in background (sockets in this dir)
  vm.py sh 'cmd' [t]   run cmd over serial (autologin vesper), print output
  vm.py shot name      screendump to ./name.png
  vm.py click x y      absolute left click at pixel x,y (1920x1080)
  vm.py move x y
  vm.py key KEY        send key (qcode, e.g. ret, esc)
  vm.py stop
"""
import json, os, socket, subprocess, sys, time, uuid
D = os.path.dirname(os.path.abspath(__file__))
QMP = D + "/qmp.sock"; SER = D + "/ser.sock"; PIDF = D + "/qemu.pid"
W, H = 1920, 1080

def conn(p, n=60):
    for _ in range(n):
        try:
            s = socket.socket(socket.AF_UNIX); s.connect(p); return s
        except OSError: time.sleep(0.3)
    sys.exit("cannot connect " + p)

def qmp(cmd, args=None):
    s = conn(QMP); s.settimeout(10); s.recv(4096)
    def send(c):
        s.sendall((json.dumps(c) + "\n").encode()); time.sleep(0.15)
        try: return s.recv(65536).decode()
        except socket.timeout: return ""
    send({"execute": "qmp_capabilities"})
    r = send({"execute": cmd, "arguments": args or {}}); s.close(); return r

def abs_ev(x, y):
    return [{"type": "abs", "data": {"axis": "x", "value": int(x * 32767 / W)}},
            {"type": "abs", "data": {"axis": "y", "value": int(y * 32767 / H)}}]

def serial(cmd, t=8):
    s = conn(SER); s.settimeout(0.5)
    tag = uuid.uuid4().hex[:8]
    s.sendall(("\n" + cmd + "\necho __END_" + tag + "__\n").encode())
    buf = b""; end = time.time() + t
    while time.time() < end:
        try:
            d = s.recv(65536)
            if not d: break
            buf += d
            if buf.count(b"__END_" + tag.encode() + b"__") >= 2: break
        except socket.timeout: pass
    s.close()
    return buf.decode("utf-8", "replace")

a = sys.argv[1:]
if a[0] == "start":
    for p in (QMP, SER):
        try: os.unlink(p)
        except FileNotFoundError: pass
    cmd = ["sudo", "-u", "box", "-g", "pulse-access", "qemu-system-x86_64", "-machine", "q35,accel=kvm:tcg", "-cpu", "host",
           "-m", "3072", "-smp", "4", "-cdrom", a[1], "-boot", "d",
           "-device", "virtio-vga,xres=1920,yres=1080", "-display", "none", "-no-reboot",
           "-nic", "user,model=virtio-net-pci", "-device", "qemu-xhci", "-device", "usb-tablet",
           "-device", "usb-kbd",
           "-audiodev", "none,id=snd0", "-device", "intel-hda", "-device", "hda-duplex,audiodev=snd0",
           "-chardev", f"socket,id=ser0,path={SER},server=on,wait=off", "-serial", "chardev:ser0",
           "-qmp", f"unix:{QMP},server=on,wait=off", "-daemonize", "-pidfile", PIDF]
    print(subprocess.run(cmd, capture_output=True, text=True))
elif a[0] == "sh":
    print(serial(a[1], float(a[2]) if len(a) > 2 else 8))
elif a[0] == "shot":
    print(qmp("screendump", {"filename": f"{D}/{a[1]}.png", "format": "png"}))
elif a[0] in ("click", "move"):
    x, y = float(a[1]), float(a[2])
    qmp("input-send-event", {"events": abs_ev(x, y)})
    if a[0] == "click":
        time.sleep(0.2)
        qmp("input-send-event", {"events": [{"type": "btn", "data": {"button": "left", "down": True}}]})
        time.sleep(0.1)
        qmp("input-send-event", {"events": [{"type": "btn", "data": {"button": "left", "down": False}}]})
elif a[0] == "key":
    qmp("send-key", {"keys": [{"type": "qcode", "data": k} for k in a[1].split("+")]})
elif a[0] == "stop":
    qmp("quit")
