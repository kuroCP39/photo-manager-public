# ストレージ管理の統合（オプション）

Photo Managerの既存ログインと同一URL（通常 :8080）でHDD管理ができます。画像の閲覧とスキャンを停止しても、管理画面・認証・Nginx・SDカード側のDBバックアップは稼働を維持します。

## 対応環境

- Linux/systemd、Docker Compose V2、専用のUUID付きマウント（ntfs3/ext4/xfs/exfat）
- ホストのHDDマウント先・メディアパスは .env の PHOTO_MEDIA_PATH と実マウントから特定（fstab に UUID=... を設定）
- DBとアプリ本体は取り外すディスクとは別の物理ストレージに配置
- 既存の認証用 .env、SQLite DB、HDDマーカーを利用
- PHOTO_UID/GIDで非rootコンテナIDを指定。rootless Docker・ユーザー名前空間の再マップは未対応
- 既存の写真管理ユーザーのみが取り外しを行うことを想定。別の管理者権限は現状の認証構成では分離されていません。

通常の `docker-compose.yml` だけを利用する環境では、追加機能は有効になりません。

## 更新する前に

1. 既存の写真管理環境のDBと写真のバックアップを確保してください。
2. 旧自動監視 `photo-hdd-watch.timer` と独立した管理画面 `photo-hdd-panel.service` が有効な場合は停止・無効化してください。並行してHDD操作をしないでください。

```bash
sudo systemctl disable --now photo-hdd-panel.service
sudo systemctl disable --now photo-hdd-watch.timer
```

既に削除したユニットについては「存在しない」というメッセージを無視できます。旧タイマーのCompose追加設定が残っている場合は元のCompose構成で起動し直してください。

## 導入

HDDを正常に読み書きできる状態で接続し、Photo Managerの既存ディレクトリにこの変更を取り込みます。

```bash
cd ~/photo-manager
python3 scripts/check-deployment.py --storage-admin
sudo bash host/install-storage-admin.sh
docker compose --env-file .env -f docker-compose.yml -f docker-compose.storage.yml up -d --build
```

インストーラーが異なるプロジェクト名を表示した場合は、表示された -p オプションを使用してください。HDDのUUIDはホストで取得し、公開リポジトリに書き込みません。

Photo Manager のいつものURLを開き、従来のユーザーでログインしてください。ヘッダーの「ストレージ管理」からアクセスできます。直接開く場合は `/storage-admin/` です。HDDを安全に取り外したあとも、トップページは管理画面へ転送され、ログインも利用可能です。

設定を変更した場合はホストアダプターを再インストールしてください。設定の不一致時は操作を拒否します。
新規構築・移行は [DEPLOYMENT.md](DEPLOYMENT.md) を参照。ホストアダプターは専用の直接マウントされたブロックデバイス向けで、NASやOSの起動ディスクは対象外です。HDDを他のアプリやコンテナと共用しないでください。

## 操作

- 安全な取り外し: 対象HDDを確認、photo-manager / photo-manager-scan を停止して実行状態を検査、sync -f、通常 umount を実施。成功時だけ取り外せます。管理画面・Nginx・バックアップは止めません。
- 再接続・起動: UUID と fstab を検査し、既存の正しいマウントは通常アンマウント、再マウント、設定されたファイルシステム・読み書き可能なマウントとマーカーを確認して、HDD依存の2コンテナのみ再作成。
- 失敗時には強制/遅延アンマウントやファイルシステム修復をしません。ファイル転送中は操作しないでください。コンテナ停止には60秒の猶予を設定していますが、それを超える処理は停止される可能性があります。
- 既存の unless-stopped 設定を維持しています。手動停止済みのサービスは再起動では自動開始されません。強制切断に対する自動監視は含みません。
- 管理画面は既存の通信方式を利用します。既存URLがHTTPならLAN上の通信自体は暗号化されません。信頼できるLANまたはTailscaleを使い、公開インターネットにポートを開放しないでください。

## 確認

```bash
systemctl status photo-manager-hdd.service
sudo journalctl -u photo-manager-hdd.service -n 80 --no-pager
docker compose -f docker-compose.yml -f docker-compose.storage.yml ps
```

## 元に戻すとき

HDDを再接続してマウント・写真管理を復旧した上で、統合サービスを停止して通常構成に戻します。

```bash
docker compose -f docker-compose.yml -f docker-compose.storage.yml down
sudo bash host/uninstall-storage-admin.sh
docker compose up -d
```

DB・写真・fstabは変更しません。旧Photo HDD Panelの証明書が不要になった場合は、各端末からそのCAを削除してください。

## 開発・テスト

HDDを参照しない管理コンテナだけに専用UnixソケットをROバインドし、固定3操作に制限したホストサービスを利用します。DockerソケットをWebコンテナへ公開しません。既存のセッション、Origin・カスタムヘッダー・確認フラグを検証します。

```bash
node --test tests/storage-admin.test.js
python3 host/test_hdd_broker.py
```

上記は外部サービスを使わない単体テスト。実コンテナ、ラズパイ、実HDD、Nginxの統合試験は別途必要です。
