# 配置・サーバー移行ガイド

## 基本方針

Photo Manager本体はDocker Composeで動作し、OS固有のHDDマウント操作は任意のLinuxホストアダプターだけが担当します。本体は固定のコンテナ内パス（/data/Memory、/app/data）を使い、ホストの実パスは外部設定で指定します。通常のディレクトリ・NASをOS上でマウントしたパスなどでは、HDD取り外し機能を使わず基本Composeのみを利用できます。ただしメディアストレージには既存機能が必要とするハードリンク・アクセス権などの動作確認が必要です。SQLite DBはローカルの書込可能なディスクに置いてください。

## 設定一覧 (.env)

| 変数 | 既存環境との互換既定値 | 用途 |
|---|---|---|
| PHOTO_MEDIA_PATH | /mnt/photo-hdd/Memory | ホストの写真保存先 |
| PHOTO_DATA_PATH | ./data | ホストのDB・DBバックアップ保存先 |
| PHOTO_UID | 1000 | 非rootコンテナUID |
| PHOTO_GID | 1003 | 非rootコンテナGID |
| PHOTO_HTTP_BIND | 0.0.0.0 | 待受アドレス（既定IPv4） |
| PHOTO_HTTP_PORT | 8080 | ホスト側HTTPポート |
| PHOTO_SCAN_INTERVAL_SECONDS | 300 | スキャン間隔（10秒以上） |
| PHOTO_BACKUP_INTERVAL_SECONDS | 86400 | DBバックアップ間隔（60秒以上） |
| COOKIE_SECURE | 既存設定のまま | HTTPSのみなら true |
| AUTH_USERNAME / AUTH_PASSWORD_HASH / SESSION_SECRET | 既存設定のまま | 認証情報 |

環境変数を端末のシェルで上書きするとCompose設定が変わるため、運用時は .env に集約してください。既存の .env を上書きしないでください。新しい環境の公開設定やIPは .env.example を参考にします。従来の8080でTailscale Serveを使い続けるならポートは変更しません。HTTPSのみ利用するなら動作確認後に PHOTO_HTTP_BIND=127.0.0.1 と COOKIE_SECURE=true を設定することで直接HTTPを制限できます。これらは今回自動適用しません。Tailscale Serveの設定はサーバー側にあり、移行先で別途構成が必要です。

## 現行ラズパイの更新

1. HDDを正しくマウントした状態で、ファイル操作がないことを確認。現DB・写真を別物理媒体にバックアップ。
2. 更新版を取得。現在の .env と data/ は変更しない。
3. 統合ストレージ管理を使っている場合:

```bash
python3 scripts/check-deployment.py --storage-admin
sudo bash host/install-storage-admin.sh
docker compose --env-file .env -f docker-compose.yml -f docker-compose.storage.yml up -d --build
```

ホストインストーラーが別のプロジェクト名を表示する場合は、出力された -p 付きコマンドを使ってください。設定された保存先と実際の既存コンテナの保存先が異なる場合は、上書きせずに中止します。

基本Composeのみの場合:

```bash
python3 scripts/check-deployment.py
docker compose --env-file .env up -d --build
```

既存DBが存在しない場合は、移行済みのDBを確認するまで起動しないでください。写真・DBのbind先は自動生成しません。手動で既存・新規ディレクトリを準備してください。

## 新規導入（DBなし）

Docker Compose V2とPython 3を準備し、写真保存先・DB保存先を別々に作成して、実行UID/GIDに適切な読み書き権を付けます。外部ストレージなら必ず実マウントを確認します。

```bash
python3 scripts/init-config.py
```

既存 .env があれば拒否します。認証情報を安全に生成し、既定ではホストのループバックのみで待ち受ける設定になります。端末からアクセスするにはHTTPSリバースプロキシを構成してください。新規フォルダ上では、正しいストレージであると確認した上で、READMEの形式で `.photo-manager-storage-id` を作成します（未接続のHDDの下地ディレクトリには絶対に作らない）。次に:

```bash
python3 scripts/check-deployment.py --new-install
docker compose --env-file .env up -d --build
```

HDDの取り外し管理も使う場合は、上記チェックに --storage-admin を追加して、host/install-storage-admin.sh を実行し、両方のComposeファイルを指定する。専用HDDのUUIDとfstabが必要です。詳しくは STORAGE_ADMIN.md。

## 別サーバーへの移行

1. 旧サーバーで写真操作・自動スキャンを停止し、Compose全サービスを停止する（使用中のComposeファイルをすべて指定）。
2. 停止した状態で旧 .env、DBディレクトリ全体（WAL/SHMを含む）、写真ディレクトリ全体（隠し管理ファイルを含む）を別媒体にバックアップする。ソースはGitから取得する。コピー前に実マウント先を確認し、コピーの途中で元データを削除しない。
3. 新サーバーに保存先を用意し、写真・DB・.envをコピー。 .env の PHOTO_MEDIA_PATH / PHOTO_DATA_PATH / PHOTO_UID / PHOTO_GID / PHOTO_HTTP_BIND / PHOTO_HTTP_PORT を移行先に合わせる。認証用ハッシュやシークレットは従来のものを保持する。 .env は一般公開しない。
4. ファイル権限を確認し、check-deployment.pyを実行する。移行の場合は --new-install を使わない。HDD取り外しを使うLinux環境では、そのホストのfstabとUUIDでホストアダプターを再インストールする。独自のホスト設定ファイルや旧UUIDはコピーしない。
5. Composeを起動し、ログイン、写真数、ゴミ箱、アップロード、移動・削除・復元、HDD操作の順に確認。異常があれば旧データを保ったまま原因調査。
6. 必要に応じて新サーバーのHTTPSを構成し、端末のURLを更新。
7. 完全な動作確認と復旧テストが終わるまで旧サーバー・バックアップを保管する。

この段階では自動的なファイル移行・DB変換・削除は実装しません。これらは将来のバックアップ/復元機能として別途設計します。
