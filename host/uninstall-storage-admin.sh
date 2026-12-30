#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'sudo bash host/uninstall-storage-admin.sh'; exit 1; }
echo '先に統合Composeを停止し、HDDを正常にマウントした上で通常の docker-compose.yml に戻してください。'
systemctl disable --now photo-manager-hdd.service || true
rm -f /etc/systemd/system/photo-manager-hdd.service /opt/photo-manager-hdd/hdd-broker.py /opt/photo-manager-hdd/deployment_config.py
rm -f /run/photo-manager-hdd/control.sock
systemctl daemon-reload
echo 'ホスト操作サービスを停止しました。写真、DB、fstabは変更していません。'
