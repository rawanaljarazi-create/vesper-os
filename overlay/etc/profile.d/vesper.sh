# VesperOS live environment
export LANG="${LANG:-C.UTF-8}"
export CHARSET="${CHARSET:-UTF-8}"
export XDG_CONFIG_DIRS="${XDG_CONFIG_DIRS:-/etc/xdg}"
# Allow wlroots software rendering (QEMU / missing GPU). Real hardware still uses the GPU.
export WLR_RENDERER_ALLOW_SOFTWARE=1

if [ -z "${PS1:-}" ] || [ -n "${PS1:-}" ]; then
	export PS1='\u@\h:\w\$ '
fi

# One-line hint on real TTYs, not inside Hyprland/foot
if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -t 1 ] && [ "${0#-}" != "0" ]; then
	case "$(tty 2>/dev/null)" in
		/dev/tty*|/dev/ttyS*)
			echo "Hint: vesper-ctl info  |  vesper-ctl desktop start"
			;;
	esac
fi

# System theme (evening palette). Users can override in their own profile.
export GTK_THEME="${GTK_THEME:-Vesper:dark}"
export GTK_APPLICATION_PREFER_DARK_THEME=1
