#!/usr/bin/env python3
"""Read-only, deliberately prints no credentials from Compose config."""
import argparse, importlib.util, json, subprocess, sys
from pathlib import Path

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--storage-admin",action="store_true",help="Check the optional host adapter")
    parser.add_argument("--new-install",action="store_true",help="Permit an absent database only for a new empty install")
    args=parser.parse_args()
    project=Path(__file__).resolve().parent.parent
    spec=importlib.util.spec_from_file_location("deployment_config",project/"host/deployment_config.py")
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    command=["docker","compose","--project-directory",str(project),"--env-file",str(project/".env"),"-f",str(project/"docker-compose.yml")]
    if args.storage_admin:command+=["-f",str(project/"docker-compose.storage.yml")]
    command+=["config","--format","json"]
    result=subprocess.run(command,cwd=project,capture_output=True,text=True)
    if result.returncode:raise ValueError("Compose設定を解決できません。docker compose config --quiet で確認してください。")
    config=helper.deployment(json.loads(result.stdout),require_admin=args.storage_admin)
    media,data=Path(config["media_path"]),Path(config["data_path"])
    if not media.is_dir() or not data.is_dir():raise ValueError("写真・DBディレクトリがありません（自動生成しません）。")
    if media.resolve()==data.resolve() or media.resolve() in data.resolve().parents or data.resolve() in media.resolve().parents:
        raise ValueError("写真とDBディレクトリは分離してください。")
    marker=media/".photo-manager-storage-id"
    if not marker.is_file() or marker.is_symlink() or marker.read_text().strip()!="photo-manager-storage-v1":
        raise ValueError("対象ストレージの識別マーカーを確認できません。")
    db=data/"photo-manager.db"
    if not args.new_install and not db.is_file():raise ValueError("既存DBがありません。新規構築以外はコピーを確認してください。")
    if db.is_symlink():raise ValueError("DBファイルにシンボリックリンクは使用できません。")
    for key,value in config.items():print(f"{key}: {value}")
    print("設定・ディレクトリ・識別マーカーを確認しました。")
if __name__=="__main__":
    try:main()
    except Exception as e:sys.exit("確認失敗: "+str(e))
