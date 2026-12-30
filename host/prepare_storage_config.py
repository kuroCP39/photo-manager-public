import json, os, re, stat, subprocess, sys
from pathlib import Path
from deployment_config import deployment, SUPPORTED_FS

def cmd(args):
    p=subprocess.run(args,capture_output=True,text=True,check=True)
    return p.stdout.strip()

def mount_for(path):
    result=json.loads(cmd(["findmnt","-J","-T",str(path),"-o","TARGET,SOURCE,FSTYPE,OPTIONS"]))
    if len(result.get("filesystems",[]))!=1:raise ValueError("Mount identification failed")
    return result["filesystems"][0]

def block_parent(source):
    # A filesystem source may include subvolume notation. Only the adapter
    # target is restricted to direct devices; compare the other disk when known.
    source=source.split("[",1)[0]
    if not source.startswith("/dev/"):
        return None
    parent=cmd(["lsblk","-dn","-o","PKNAME",source])
    return parent or Path(source).resolve().name

def prepare(compose,project,user):
    cfg=deployment(compose)
    media,data=Path(cfg["media_path"]),Path(cfg["data_path"])
    if not media.is_dir() or not data.is_dir():raise ValueError("写真・DBディレクトリを先に用意してください。")
    if media.resolve()!=media or data.resolve()!=data:raise ValueError("シンボリックリンクではない実パスを設定してください。")
    mount=mount_for(media)
    target=Path(mount["target"])
    if target==Path("/") or not target.is_absolute() or (target!=media and target not in media.parents):
        raise ValueError("専用HDDマウントが必要です。通常のローカルフォルダは基本Composeを使ってください。")
    if mount["fstype"] not in SUPPORTED_FS or "rw" not in mount["options"].split(","):
        raise ValueError("読み書き可能な ntfs3/ext4/xfs/exfat の専用マウントが必要です。")
    for other in (data,Path(project).resolve()):
        other_mount=mount_for(other)
        if target==other or target in other.parents or other_mount["source"]==mount["source"] or (
            block_parent(mount["source"]) is not None and block_parent(mount["source"])==block_parent(other_mount["source"])):
            raise ValueError("DB・アプリ本体は取り外すHDDと別のストレージに配置してください。")
    source=mount["source"]
    if not source.startswith("/dev/") or not stat.S_ISBLK(Path(source).stat().st_mode):
        raise ValueError("ブロックデバイスの直接マウントが必要です。")
    uuid=cmd(["blkid","-s","UUID","-o","value",source])
    if not re.fullmatch(r"[A-Za-z0-9-]+",uuid):raise ValueError("Invalid storage UUID")
    fstab=cmd(["findmnt","--fstab","-rn","-M",str(target),"-o","SOURCE,FSTYPE"])
    if fstab.split()!=["UUID="+uuid,mount["fstype"]]:
        raise ValueError("fstabのUUID/ファイルシステムがマウントと一致しません。")
    marker=media/".photo-manager-storage-id"
    if not marker.is_file() or marker.is_symlink() or cmd(["timeout","8","cat",str(marker)])!="photo-manager-storage-v1":
        raise ValueError("正しいHDD識別マーカーが必要です。")
    return dict(cfg,project=project,user=user,uuid=uuid,mount_path=str(target),fstype=mount["fstype"])

if __name__=="__main__":
    try: print(json.dumps(prepare(json.load(sys.stdin),sys.argv[1],sys.argv[2])))
    except Exception as e: raise SystemExit("HDD setup refused: "+str(e))
