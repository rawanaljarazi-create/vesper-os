#!/usr/bin/env python3
"""Boot the VesperOS 4.0 ISO in QEMU and capture real Hyprland screenshots.

Drives the live session over the serial console (autologin as vesper) with
hyprctl, and grabs the actual display with QMP screendump. One pass, no retries.
"""
import os, socket, subprocess, sys, time

ISO = sys.argv[1] if len(sys.argv) > 1 else "/workspace/vesper-os/releases/vesperos-4.0.7-x86_64.iso"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/workspace/vesper-os/trailer/shots"
QMP = "/workspace/vesper-4.0-work/qmp.sock"
SER = "/workspace/vesper-4.0-work/serial.sock"
LOG = open("/workspace/vesper-4.0-work/shots-serial.log", "wb")
os.makedirs(OUT, exist_ok=True)
for p in (QMP, SER):
    try: os.unlink(p)
    except FileNotFoundError: pass

cmd = ["qemu-system-x86_64", "-machine", "q35,accel=kvm:tcg", "-cpu", "host", "-m", "3072", "-smp", "4",
       "-cdrom", ISO, "-boot", "d",
       "-device", "virtio-vga,xres=1920,yres=1080",
       "-display", "none", "-no-reboot", "-nic", "user,model=virtio-net-pci",
       "-audiodev", "none,id=snd0", "-device", "intel-hda", "-device", "hda-duplex,audiodev=snd0",
       "-chardev", f"socket,id=ser0,path={SER},server=on,wait=off", "-serial", "chardev:ser0",
       "-qmp", f"unix:{QMP},server=on,wait=off"]
print(" ".join(cmd), flush=True)
proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
time.sleep(2)

def connect(path):
    for _ in range(50):
        try:
            s = socket.socket(socket.AF_UNIX); s.connect(path); return s
        except OSError: time.sleep(0.2)
    raise SystemExit("cannot connect " + path)

q = connect(QMP); q.settimeout(5); q.recv(4096)
def qmp(c):
    q.sendall((c + "\n").encode())
    try: return q.recv(65536).decode("utf-8", "replace")
    except socket.timeout: return ""
qmp('{"execute":"qmp_capabilities"}')

ser = connect(SER); ser.setblocking(False)
buf = b""
def pump(t):
    global buf
    end = time.time() + t
    while time.time() < end:
        try:
            d = ser.recv(65536)
            if d: buf += d; LOG.write(d); LOG.flush()
        except BlockingIOError: time.sleep(0.1)
def wait_for(s, t):
    end = time.time() + t
    while time.time() < end:
        pump(0.5)
        if s.encode() in buf: return True
    return False
def sh(c, t=1.5):
    ser.sendall((c + "\n").encode()); pump(t)
def shot(name, settle=1.5):
    time.sleep(settle)
    path = os.path.join(OUT, name + ".png")
    r = qmp('{"execute":"screendump","arguments":{"filename":"%s","format":"png"}}' % path)
    print("shot", name, os.path.exists(path), r.strip()[:80], flush=True)

ok = wait_for("VesperOS 4.0.7 live is ready", 240)
print("ready marker:", ok, flush=True)
pump(3); sh("")
wait_for("$ ", 20)
ENV = ("export XDG_RUNTIME_DIR=/run/user/$(id -u); "
       "export WAYLAND_DISPLAY=$(cd $XDG_RUNTIME_DIR && ls -1 wayland-? | head -n1); "
       "export HYPRLAND_INSTANCE_SIGNATURE=$(ls -1t $XDG_RUNTIME_DIR/hypr | head -n1); "
       "export DBUS_SESSION_BUS_ADDRESS=$(tr '\\0' '\\n' < /proc/$(pgrep -u $(id -u) -x waybar | head -n1)/environ | sed -n 's/^DBUS_SESSION_BUS_ADDRESS=//p')")
# wait for the desktop (waybar up)
for _ in range(40):
    sh("pgrep -x waybar >/dev/null && echo WAYBAR_UP", 1.5)
    if b"WAYBAR_UP\r\n" in buf or b"WAYBAR_UP\n" in buf.replace(b"echo WAYBAR_UP", b""): break
time.sleep(12)
sh(ENV, 2)
sh("hyprctl version | head -1; hyprctl monitors | head -3; pgrep -a swaync; pgrep -a swaybg", 2)
H = lambda c, t=1.2: sh("hyprctl dispatch exec " + repr(c).replace("'", "\"") if False else "hyprctl dispatch exec -- " + c, t)

shot("01-desktop", 3)

sh("hyprctl dispatch exec '[workspace 2 silent] foot -o main.pad=18x14 sh -c \"fastfetch; exec sh\"'", 4)
sh("hyprctl dispatch workspace 2", 2)
sh("hyprctl dispatch exec 'foot -o main.pad=18x14 sh -c \"vesper-ctl container --help | head -32; exec sh\"'", 4)
shot("02-terminals", 3)

sh("hyprctl dispatch workspace 3", 1)
sh("hyprctl dispatch exec 'vesper-gui containers'", 8)
shot("03-containers", 3)

sh("hyprctl dispatch workspace 4", 1)
sh("hyprctl dispatch exec 'vesper-gui install'", 8)
shot("04-installer", 3)

sh("hyprctl dispatch workspace 5", 1)
sh("hyprctl dispatch exec 'vesper-gui settings'", 8)
shot("11-settings", 3)

sh("hyprctl dispatch workspace 1", 2)
sh("notify-send -a VesperOS 'Welcome to VesperOS 4.0' 'A calmer desktop. Press Super+N for notifications.'", 1)
sh("notify-send -a VesperOS -i system-software-update 'VesperOS 4.0.7 is available' 'A new beta release is ready. Update with:  doas vesper-update'", 2)
shot("05-notification", 6)
sh("timeout 5 swaync-client -op -sw || { sleep 4; timeout 5 swaync-client -op -sw; }", 3)
shot("06-notification-center", 4)
sh("timeout 5 swaync-client -cp -sw", 2)

sh("vesper-osd volume up; sleep 0.2; vesper-osd volume down", 0.5)
shot("07-osd", 0.3)

sh("hyprctl dispatch exec fuzzel", 3)
shot("08-launcher", 2)
sh("pkill -x fuzzel", 1)

sh("vesper-nightlight on", 1)
# Night light = screen shader. It must NEVER signal waybar (a real-time signal
# deadlocks waybar's main thread). Check the shader is set and waybar's main
# thread is still idle (poll), not stuck in a futex wait.
sh("hyprctl getoption decoration:screen_shader | head -1; W=$(pgrep -x waybar); echo WAYBAR_MAIN=$(cat /proc/$W/task/$W/wchan)", 1)
sh("hyprctl dispatch workspace 2", 2)
shot("09-nightlight", 2)
sh("vesper-nightlight off", 2)

sh("hyprctl dispatch workspace 1", 1)
sh("vesper-lock", 4)
shot("10-lock", 14)

sh("hyprctl getoption decoration:screen_shader; hyprctl getoption decoration:blur:enabled; hyprctl layers | head -20", 3)
qmp('{"execute":"quit"}')
proc.wait(timeout=20)
print("done", flush=True)
