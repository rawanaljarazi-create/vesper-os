. /tmp/env.sh
W=$(pgrep -x waybar); echo "state=$(cat ~/.config/vesper/nightlight 2>&1)"
hyprctl getoption decoration:screen_shader | head -1
echo "waybar main=$(cat /proc/$W/task/$W/wchan)"
for t in /proc/$W/task/*; do echo "$(basename $t) $(awk '{print $14+$15}' $t/stat)"; done > /tmp/c1; sleep 3
for t in /proc/$W/task/*; do echo "$(basename $t) $(awk '{print $14+$15}' $t/stat)"; done > /tmp/c2
paste /tmp/c1 /tmp/c2 | awk '{d=$4-$2; if (d>20) print "BUSY thread", $1, d}'; echo busycheck_done
pgrep -a wlsunset || echo no_wlsunset
