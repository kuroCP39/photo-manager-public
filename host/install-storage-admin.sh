#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 && -n "${SUDO_USER:-}" && "$SUDO_USER" != root ]] || { echo '通常ユーザーで sudo bash host/install-storage-admin.sh を実行してください。'; exit 1; }
fail(){ echo "ERROR: $*" >&2; exit 1; }
PROJECT=$(cd "$(dirname -- "$0")/.." && pwd -P)
USER_NAME=$SUDO_USER
[[ -f "$PROJECT/docker-compose.yml" && -f "$PROJECT/docker-compose.storage.yml" && -f "$PROJECT/.env" ]] || fail 'Composeと既存の .env が必要です。'
for old in photo-hdd-watch.timer photo-hdd-panel.service; do
  if systemctl is-active --quiet "$old" || systemctl is-enabled --quiet "$old"; then fail "以前の管理サービス $old を停止・無効化してください。"; fi
done
runuser -u "$USER_NAME" -- docker info --format '{{.ServerVersion}}' >/dev/null || fail 'Dockerを利用できません。'
# Resolve using the same .env and project directory as the broker; never print raw config (credentials are present).
compose=(runuser -u "$USER_NAME" -- docker compose --project-directory "$PROJECT" --env-file "$PROJECT/.env" -f "$PROJECT/docker-compose.yml" -f "$PROJECT/docker-compose.storage.yml")
config=$("${compose[@]}" config --format json | python3 "$PROJECT/host/prepare_storage_config.py" "$PROJECT" "$USER_NAME") || fail 'ストレージ設定の確認に失敗しました。'
PROJECT_NAME=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["project_name"])' <<< "$config")
# Existing containers may be absent on a new server. If present, verify their project and mounts.
for container in photo-manager photo-manager-scan photo-manager-backup photo-manager-admin; do
  if raw=$(runuser -u "$USER_NAME" -- docker inspect "$container" 2>/dev/null); then
    python3 "$PROJECT/host/validate_existing_container.py" "$PROJECT_NAME" "$PROJECT" "$container" "$config" <<< "$raw" || fail '既存コンテナと設定の不一致。旧構成を停止・削除してから更新してください（データは削除しない）。'
  fi
done
install -d -m 0755 /etc/photo-manager-hdd /opt/photo-manager-hdd
install -o root -g root -m 0755 "$PROJECT/host/hdd-broker.py" /opt/photo-manager-hdd/hdd-broker.py
install -o root -g root -m 0644 "$PROJECT/host/deployment_config.py" /opt/photo-manager-hdd/deployment_config.py
python3 -c 'import os,json,sys,tempfile; cfg=json.load(sys.stdin); fd,p=tempfile.mkstemp(dir="/etc/photo-manager-hdd"); f=os.fdopen(fd,"w"); json.dump(cfg,f); f.close(); os.replace(p,"/etc/photo-manager-hdd/config.json")' <<< "$config"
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
printf '次のコマンドを一般ユーザーで実行してください:\ncd %q\ndocker compose --env-file .env -p %q -f docker-compose.yml -f docker-compose.storage.yml up -d --build\n' "$PROJECT" "$PROJECT_NAME"
