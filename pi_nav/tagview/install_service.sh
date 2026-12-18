#!/bin/bash
# Cai dat dich vu agv-tag.service (trang chan doan AprilTag, cong 8083). NGUOI DUNG tu chay: sudo ./install_service.sh
# Luu y: neu dang chay ban tay (Agvtag start) thi Agvtag stop truoc de khoi trung cong 8083.
set -e
SRC="$(dirname "$(realpath "$0")")/systemd/agv-tag.service"
DST="/etc/systemd/system/agv-tag.service"
echo "Sao chep $SRC -> $DST"
cp "$SRC" "$DST"
systemctl daemon-reload
systemctl enable agv-tag.service
systemctl restart agv-tag.service
echo "agv-tag.service da bat:"
systemctl status agv-tag.service --no-pager -l
