#!/bin/sh
# vim: set ts=4 sw=4:
#
# This is the default ACPI handler script that is configured in
# /etc/acpi/events/anything to be called for every ACPI event.
# You can edit it and add your own actions; treat it as a configuration file.
#
# lid-closed, power-supply-ac and suspend are scripts located in
# /usr/share/acpid/.
#
PATH="/usr/share/acpid:$PATH"
alias log='logger -t acpid'

# <dev-class>:<dev-name>:<notif-value>:<sup-value>
case "$1:$2:$3:$4" in

button/power:PWRF:* | button/power:PBTN:*)
	log 'Power button pressed'
	# If we have a lid (notebook), suspend to RAM, otherwise power off.
	for f in /proc/acpi/button/lid/LID*; do break; done
	if [ -e "$f" ]; then
		# Through elogind so the session locks before sleeping.
		loginctl suspend 2>/dev/null || suspend
	else
		/sbin/poweroff
	fi
;;
button/sleep:SLPB:*)
	# VesperOS 4.0: elogind handles the sleep key (HandleSuspendKey).
	log 'Sleep button pressed'
;;
button/lid:*:close:*)
	# VesperOS 4.0: elogind handles the lid (logind.conf.d/20-vesper.conf),
	# so it is not suspended twice and the screen locks first.
	log 'Lid closed'
;;
# Volume / brightness: some laptops emit only ACPI events (not evdev XF86 keys).
# vesper-osd forwards these into the graphical session.
button/volumeup:*|button/volup:*|video/volumeup:*)
	/usr/local/bin/vesper-osd volume up ;;
button/volumedown:*|button/voldown:*|video/volumedown:*)
	/usr/local/bin/vesper-osd volume down ;;
button/mute:*|button/f20:*|video/mute:*)
	/usr/local/bin/vesper-osd volume mute ;;
button/f21:*|video/micmute:*)
	/usr/local/bin/vesper-osd mic mute ;;
video/brightnessup:*|video/brightnessUp:*|button/brightnessup:*)
	/usr/local/bin/vesper-osd brightness up ;;
video/brightnessdown:*|video/brightnessDown:*|button/brightnessdown:*)
	/usr/local/bin/vesper-osd brightness down ;;
esac

exit 0
