#!/bin/sh
# Unit test for overlay/usr/local/sbin/vesper-backlight against a fake sysfs.
set -eu
H=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)/overlay/usr/local/sbin/vesper-backlight
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export VESPER_SYSFS_ROOT=$T/sys VESPER_BL_STATE=$T/state/backlight VESPER_BL_MARK=$T/mark
mk() { mkdir -p "$T/sys/class/backlight/$1"; echo "$2" > "$T/sys/class/backlight/$1/brightness"; echo "$3" > "$T/sys/class/backlight/$1/max_brightness"; }
v() { cat "$T/sys/class/backlight/$1/brightness"; }
eq() { [ "$1" = "$2" ] || { echo "FAIL $3: got $1 want $2"; exit 1; }; echo "ok $3"; }
mk bl 120 255; sh "$H" save; echo 255 > "$T/sys/class/backlight/bl/brightness"; sh "$H" restore; eq "$(v bl)" 120 restore-after-reboot
mk bl 1000 1000; sh "$H" restore; eq "$(v bl)" 471 percent-kept-when-max-changes
mk bl 2 255; sh "$H" save; echo 255 > "$T/sys/class/backlight/bl/brightness"; sh "$H" restore; eq "$(v bl)" 12 clamp-5-percent
rm -f "$T/state/backlight"; mk bl 0 255; sh "$H" restore; eq "$(v bl)" 12 black-screen-raised
mk bl 100 1000; sh "$H" step up; eq "$(v bl)" 150 step-up
sh "$H" step down; sh "$H" step down; eq "$(v bl)" 50 step-down
mk bl 3 1000; sh "$H" step down; eq "$(v bl)" 2 step-floor
printf 'bl 100 255\n' > "$T/state/backlight"; rm -rf "$T/sys/class/backlight"/*; sh "$H" save; eq "$(cat "$T/state/backlight")" "bl 100 255" keep-state-without-device
echo ALL_OK
