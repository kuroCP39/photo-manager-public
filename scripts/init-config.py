#!/usr/bin/env python3
"""Interactive new installation only; does not create media or database directories."""
import getpass
import hashlib
import os
import re
import secrets
from pathlib import Path

def quote(value):
    # Compose dotenv single quotes suppress dollar expansion.
    if any(c in value for c in ("'", "\n", "\r", "\0", "\\")):
        raise ValueError("Unsupported character in setting")
    return "'" + value + "'"

def make_hash(password, salt):
    digest=hashlib.scrypt(password.encode(),salt=salt.encode(),n=16384,r=8,p=1,dklen=64).hex()
    return f"scrypt${salt}${digest}"

def main():
    project=Path(__file__).resolve().parent.parent
    target=project/".env"
    if target.exists() or target.is_symlink():
        raise SystemExit("既存 .env は上書きしません。")
    uid,gid=os.getuid(),os.getgid()
    if uid==0: raise SystemExit("通常ユーザーで実行してください（sudo 不要）。")
    media=input("写真の既存ディレクトリ（絶対パス）: ").strip()
    data=input("DB用ディレクトリ（絶対パス）: ").strip()
    if not (Path(media).is_absolute() and Path(data).is_absolute() and Path(media)!=Path(data)):
        raise SystemExit("異なる絶対パスを指定してください。")
    if not Path(media).is_dir() or not Path(data).is_dir():
        raise SystemExit("両ディレクトリを先に用意してください。")
    m,d=Path(media).resolve(),Path(data).resolve()
    if m==d or m in d.parents or d in m.parents:
        raise SystemExit("写真とDBは互いに独立したディレクトリを指定してください。")
    username=input("ユーザー名 [admin]: ").strip() or "admin"
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}",username):
        raise SystemExit("ユーザー名に使用できない文字があります。")
    pwd=getpass.getpass("パスワード（12文字以上）: ")
    if len(pwd)<12 or len(pwd)>1024 or pwd!=getpass.getpass("パスワード再入力: "):
        raise SystemExit("パスワードが短い・長い、または一致しません。")
    settings={"COMPOSE_PROJECT_NAME":"photo-manager","PHOTO_MEDIA_PATH":str(m),"PHOTO_DATA_PATH":str(d),
              "PHOTO_UID":str(uid),"PHOTO_GID":str(gid),"PHOTO_HTTP_BIND":"127.0.0.1",
              "PHOTO_HTTP_PORT":"8080","PHOTO_SCAN_INTERVAL_SECONDS":"300","PHOTO_BACKUP_INTERVAL_SECONDS":"86400",
              "COOKIE_SECURE":"true","AUTH_USERNAME":username,
              "AUTH_PASSWORD_HASH":make_hash(pwd,secrets.token_hex(16)),"SESSION_SECRET":secrets.token_hex(32)}
    content="\n".join(f"{k}={quote(v)}" for k,v in settings.items())+"\n"
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:f.write(content)
    print(".env を作成しました。写真の識別マーカーとディレクトリ権限を確認してください。")
if __name__=="__main__":main()
