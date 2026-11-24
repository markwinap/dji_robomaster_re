#!/bin/sh
# blackbox_pull.sh - read-only capture of the S1's blackbox log corpus.
#
# The robot writes its own DUML/transport records to the 1.8 GB `blackbox`
# partition (/blackbox, one directory per daemon). Reading them needs no
# device-side state change - unlike SET_PUSH_PARAM - so this is the safe way to
# get at historical ESC / gimbal / armor / app traffic.
#
#   tools/blackbox_pull.sh                 # list what is on the device
#   tools/blackbox_pull.sh --pull [dir]    # tar the interesting dirs into dir/
#   tools/blackbox_pull.sh --parse FILE    # run DJI's own dji_mb_parser on-device
#   tools/blackbox_pull.sh --all [dir]     # pull every /blackbox subdirectory
#
# Transport comes from tools/rmsh (USB adb forward by default, RM_TRANS=lan or
# RM_HOST=<ip> to go over WiFi). Nothing here writes to the device.

set -e

here=$(dirname "$0")
rmsh() { sh "$here/rmsh" rm "$@"; }
BB=/blackbox
DEFAULT_DIRS="dji_mb_ctrl dji_hdvt_uav misc dji_system dji_sw_uav_monitor"

case "$1" in
	--pull|--all)
		mode=$1
		out=${2:-blackbox_logs}
		mkdir -p "$out"
		if [ "$mode" = --all ]; then
			dirs=$(rmsh "ls $BB")
		else
			dirs=""
			for d in $DEFAULT_DIRS; do
				if rmsh "[ -d $BB/$d ] && echo yes" | grep -q yes; then dirs="$dirs $d"; fi
			done
		fi
		if [ -z "$dirs" ]; then
			echo "no matching directories under $BB" >&2
			exit 1
		fi
		echo "pulling:$dirs -> $out"
		# busybox tar (the device has no GNU tar); -C keeps paths relative
		rmsh "/system/xbin/busybox tar cf - -C $BB $dirs" | tar xf - -C "$out"
		echo "saved under $out"
		;;
	--parse)
		shift
		# FILE is a path on the DEVICE (the parser needs libduml_*.so, which only
		# exist there). Push the file first with --pull, or point at /blackbox/...
		rmsh "/system/bin/dji_mb_parser $*"
		;;
	*)
		echo "== /blackbox listing =="
		rmsh "ls -l $BB"
		echo
		echo "== per-directory sizes (top level) =="
		rmsh "for d in $BB/*; do [ -d \"\$d\" ] && echo \"\$d: \$(/system/xbin/busybox du -sk \"\$d\" 2>/dev/null)\"; done"
		echo
		echo "next: $0 --pull   then: $0 --parse /blackbox/dji_mb_ctrl/<file>"
		;;
esac
