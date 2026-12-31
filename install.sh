#!/bin/bash
# VPS par: sudo bash install.sh
set -e
[ "$(id -u)" = 0 ] || { echo "sudo se chalao"; exit 1; }
command -v python3 >/dev/null || { apt-get update; apt-get install -y python3; }
read -rp "Bot token paste karo: " TOKEN </dev/tty
read -rp "Apni Telegram ID (number) daalo: " ADMIN </dev/tty
(umask 077; printf 'BOT_TOKEN=%s\nADMIN_ID=%s\nAUTO_APPROVE=0\n' "$TOKEN" "$ADMIN" > /etc/welcome.env)
DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p /opt/welcome
[ "$DIR" = /opt/welcome ] || cp "$DIR/bot.py" "$DIR/caption.txt" /opt/welcome/
chmod 755 /opt/welcome; chmod 644 /opt/welcome/bot.py /opt/welcome/caption.txt
cat > /etc/systemd/system/welcome.service <<'UNIT'
[Unit]
Description=Welcome Bot
Wants=network-online.target
After=network-online.target

[Service]
EnvironmentFile=/etc/welcome.env
Environment=PYTHONUNBUFFERED=1
ExecStart=/usr/bin/python3 /opt/welcome/bot.py
Restart=always
RestartSec=5
DynamicUser=yes
StateDirectory=welcome

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable welcome
systemctl restart welcome
sleep 3
journalctl -u welcome -n 10 --no-pager
