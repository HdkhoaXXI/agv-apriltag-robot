#!/bin/bash
# Cai dat dich vu agv-map.service. Chay bang sudo.
set -e
SRC="$(dirname "$(realpath "$0")")/systemd/agv-map.service"
DST="/etc/systemd/system/agv-map.service"
echo "Sao chep $SRC -> $DST"
cp "$SRC" "$DST"
systemctl daemon-reload
systemctl enable agv-map.service
systemctl restart agv-map.service
echo "agv-map.service da bat:"
systemctl status agv-map.service --no-pager -l
