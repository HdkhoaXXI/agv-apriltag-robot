#!/bin/bash
# Dung: Camlive                      -> HTTP MJPEG (web + VLC) + TCP
#       Camlive --rtp-host IP_LAPTOP -> them RTP/UDP (dung voi cam.sdp)
DIR="$(dirname "$(readlink -f "$0")")"
exec python3 "$DIR/camlive.py" "$@"
