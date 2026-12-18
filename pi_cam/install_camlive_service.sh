#!/bin/bash
# Cai camlive thanh dich vu chay nen, tu bat khi Pi khoi dong (chay 1 lan): bash install_camlive_service.sh
# Go bo:  sudo systemctl disable --now camlive && sudo rm /etc/systemd/system/camlive.service
set -e
DIR="$(dirname "$(readlink -f "$0")")"
RUN_USER="${SUDO_USER:-$USER}"

sudo tee /etc/systemd/system/camlive.service >/dev/null <<UNIT
[Unit]
Description=Camlive daemon (camera live + dieu khien tu web)
After=network-online.target tailscaled.service
Wants=network-online.target

[Service]
User=$RUN_USER
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 $DIR/camlive.py --width 640 --height 480
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable --now camlive
echo "Da cai dat. Xem trang thai: systemctl status camlive   |   Trang dieu khien: AGV Live http://<IP Pi>:8083/ (8081 = luong + API)"
