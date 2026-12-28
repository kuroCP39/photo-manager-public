#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 && -n "${SUDO_USER:-}" && "$SUDO_USER" != root ]] || { echo '通常ユーザーで sudo bash host/install-storage-admin.sh を実行してください。'; exit 1; }
fail(){ echo "ERROR: $*" >&2; exit 1; }
PROJECT=$(cd "$(dirname -- "$0")/.." && pwd -P)
USER_NAME=$SUDO_USER
[[ -f "$PROJECT/docker-compose.yml" && -f "$PROJECT/docker-compose.storage.yml" ]] || fail 'PhotoManagerの統合版リポジトリで実行してください。'
if systemctl is-active --quiet photo-hdd-watch.timer || systemctl is-enabled --quiet photo-hdd-watch.timer; then fail '以前の自動監視タイマーを停止・無効化してください。'; fi
[[ "$(id -u "$USER_NAME")" == 1000 ]] || fail '現在のCompose設定（UID 1000）とホストユーザーのUIDが違います。'
if systemctl is-active --quiet photo-hdd-panel.service || systemctl is-enabled --quiet photo-hdd-panel.service; then fail '以前の独立HDD管理画面を停止・無効化してください。'; fi
mount_source=$(findmnt -rn -M /mnt/photo-hdd -o SOURCE) || fail 'インストール時は対象HDDをマウントしてください。'
[[ "$(findmnt -rn -M /mnt/photo-hdd -o FSTYPE)" == ntfs3 ]] || fail 'NTFS3マウントが必要です。'
UUID=$(blkid -s UUID -o value "$mount_source") || fail 'HDDのUUIDを確認できません。'
[[ "$(findmnt --fstab -rn -M /mnt/photo-hdd -o SOURCE,FSTYPE)" == "UUID=$UUID ntfs3" ]] || fail '/etc/fstab のUUIDとNTFS3設定を確認してください。'
[[ -f /mnt/photo-hdd/Memory/.photo-manager-storage-id && ! -L /mnt/photo-hdd/Memory/.photo-manager-storage-id ]] || fail 'HDD識別マーカーが必要です。'
[[ "$(timeout 8 cat /mnt/photo-hdd/Memory/.photo-manager-storage-id)" == photo-manager-storage-v1 ]] || fail 'HDD識別マーカーが不正です。'
PROJECT_NAME=$(runuser -u "$USER_NAME" -- docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' photo-manager) || fail '既存のphoto-managerコンテナが必要です。'
[[ "$PROJECT_NAME" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || fail 'Composeプロジェクト名が不正です。'
FILES=$(runuser -u "$USER_NAME" -- docker inspect --format '{{index .Config.Labels "com.docker.compose.project.config_files"}}' photo-manager)
[[ "$FILES" == "$PROJECT/docker-compose.yml" || "$FILES" == "$PROJECT/docker-compose.yml,$PROJECT/docker-compose.storage.yml" ]] || fail "既存Composeファイルが想定と違います: $FILES"
runuser -u "$USER_NAME" -- docker compose --project-directory "$PROJECT" -p "$PROJECT_NAME" -f "$PROJECT/docker-compose.yml" -f "$PROJECT/docker-compose.storage.yml" config --quiet
install -d -m 0755 /etc/photo-manager-hdd /opt/photo-manager-hdd
install -o root -g root -m 0755 "$PROJECT/host/hdd-broker.py" /opt/photo-manager-hdd/hdd-broker.py
python3 - "$PROJECT" "$USER_NAME" "$PROJECT_NAME" "$UUID" <<'PY'
import os,json,sys,tempfile
cfg=dict(project=sys.argv[1],user=sys.argv[2],project_name=sys.argv[3],uuid=sys.argv[4],uid=1000,gid=1003)
fd,temp=tempfile.mkstemp(dir="/etc/photo-manager-hdd")
with os.fdopen(fd,"w") as f:json.dump(cfg,f)
os.replace(temp,"/etc/photo-manager-hdd/config.json")
PY
cat > /etc/systemd/system/photo-manager-hdd.service <<'UNIT'
[Unit]
Description=Photo Manager restricted HDD operation broker
Before=docker.service

[Service]
Type=simple
ExecStart=/usr/bin/python3 -I /opt/photo-manager-hdd/hdd-broker.py
RuntimeDirectory=photo-manager-hdd
RuntimeDirectoryMode=0750
RuntimeDirectoryPreserve=yes
UMask=0077
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable photo-manager-hdd.service
systemctl restart photo-manager-hdd.service
for i in {1..20}; do
  [[ -S /run/photo-manager-hdd/control.sock ]] && break
  sleep 0.5
done
[[ -S /run/photo-manager-hdd/control.sock ]] || fail 'HDD管理ソケットの起動に失敗しました。journalctl -u photo-manager-hdd.service を確認してください。'
systemctl is-active --quiet photo-manager-hdd.service || fail 'HDDサービスが起動していません。'
echo 'Host broker installed. Compose stack not modified.'
printf '次のコマンドを一般ユーザーで実行してください:\ncd %q\ndocker compose -p %q -f docker-compose.yml -f docker-compose.storage.yml up -d --build\n' "$PROJECT" "$PROJECT_NAME"
