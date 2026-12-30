#!/usr/bin/python3 -I
"""Root-only, fixed actions for photo-manager. Never executes browser input."""
import socket
import importlib.util
import socketserver
import struct
import threading
import json
import os
import stat
import subprocess
from pathlib import Path

CONFIG_PATH = Path("/etc/photo-manager-hdd/config.json")
MOUNT = None
MARKER = None
FSTYPE = None
SERVICES = {"photo-manager", "photo-manager-scan"}
SERVICE_ARGS = sorted(SERVICES)
SOCKET_DIR = Path("/run/photo-manager-hdd")
SOCKET = SOCKET_DIR / "control.sock"
LOCK = threading.Lock()
DEVICE = None
COMPOSE = None
CFG = None

def configure(config):
    global DEVICE, COMPOSE, CFG, MOUNT, MARKER, FSTYPE
    CFG = config
    MOUNT = Path(config["mount_path"])
    MARKER = Path(config["media_path"]) / ".photo-manager-storage-id"
    FSTYPE = config["fstype"]
    DEVICE = Path("/dev/disk/by-uuid") / config["uuid"]
    project = config["project"]
    COMPOSE = ["/usr/sbin/runuser", "-u", config["user"], "--", "/usr/bin/docker", "compose",
               "--project-directory", project, "--env-file", project+"/.env", "-p", config["project_name"],
               "-f", project+"/docker-compose.yml", "-f", project+"/docker-compose.storage.yml"]
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"}

def run(args, timeout=20, check=True):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=ENV)
    if check and p.returncode:
        raise RuntimeError((p.stderr or p.stdout or "command failed").strip()[-2000:])
    return p

def mount_info():
    p = run(["findmnt", "-J", "-M", str(MOUNT), "-o", "SOURCE,FSTYPE,OPTIONS,MAJ:MIN,ID"], check=False)
    if p.returncode == 1 and not p.stdout.strip():
        return None
    if p.returncode:
        raise RuntimeError(p.stderr.strip() or "findmnt failed")
    mounts = json.loads(p.stdout).get("filesystems", [])
    if len(mounts) != 1:
        raise RuntimeError("Unexpected mount table")
    return mounts[0]

def identity(info):
    if not info or not DEVICE.exists():
        return False
    st = DEVICE.stat()
    if not stat.S_ISBLK(st.st_mode):
        return False
    mm = f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"
    return (info["fstype"] == FSTYPE and str(info["maj:min"]).strip() == mm
            and Path(info["source"]).resolve() == DEVICE.resolve())

def valid(info):
    if not identity(info) or "rw" not in info["options"].split(","):
        return False
    if not MARKER.is_file() or MARKER.is_symlink():
        return False
    p = run(["cat", str(MARKER)], timeout=8, check=False)
    return p.returncode == 0 and p.stdout.strip() == "photo-manager-storage-v1"

def services():
    p = run(COMPOSE + ["ps", "--status", "running", "--services"] + SERVICE_ARGS, timeout=20)
    return sorted(p.stdout.split())

def status():
    info = mount_info()
    connected = DEVICE.exists()
    good = valid(info) if info else False
    active = services()
    result = dict(connected=connected, mounted=bool(info), valid=good,
                  services=active, ready=good and set(active) == SERVICES,
                  can_eject=bool(info) and identity(info),
                  can_connect=connected and (not info or identity(info)),
                  capacity=None)
    if good:
        s = os.statvfs(MOUNT)
        result["capacity"] = {"total": s.f_blocks*s.f_frsize, "used": (s.f_blocks-s.f_bfree)*s.f_frsize,
                              "free": s.f_bavail*s.f_frsize}
    return result

def stop():
    # Check running containers' real media source, not only desired Compose config.
    for name in SERVICE_ARGS:
        p = run(COMPOSE + ["ps", "-q", name])
        for cid in p.stdout.split():
            info = run(["/usr/sbin/runuser", "-u", CFG["user"], "--", "/usr/bin/docker", "inspect", "--format", "{{json .Mounts}}", cid])
            mounts = json.loads(info.stdout)
            matches = [m for m in mounts if m.get("Destination")=="/data/Memory"]
            if len(matches)!=1 or matches[0].get("Source")!=CFG["media_path"]:
                raise RuntimeError("既存コンテナの写真保存先が設定と一致しません。手動確認してください。")
    run(COMPOSE + ["stop", "-t", "60"] + SERVICE_ARGS, timeout=150)
    # Include restarting or otherwise active containers, not just running.
    p = run(COMPOSE + ["ps", "--all", "--format", "json"] + SERVICE_ARGS)
    raw = p.stdout.strip()
    if raw:
        try:
            rows = json.loads(raw)
            if isinstance(rows, dict): rows = [rows]
        except json.JSONDecodeError:
            rows = [json.loads(line) for line in raw.splitlines()]
        if any(row.get("State") not in {"exited", "created", "dead"} for row in rows):
            raise RuntimeError("Containers still active; HDD not unmounted")

def unmount():
    if mount_info() is not None:
        run(["sync", "-f", str(MOUNT)], timeout=60)
        run(["umount", str(MOUNT)], timeout=60)
    if mount_info() is not None:
        raise RuntimeError("Unmount not confirmed")

def eject():
    info = mount_info()
    if not identity(info):
        raise RuntimeError("Expected mounted HDD not confirmed; no action taken")
    stop()
    # Re-check after stopping; never unmount an unexpected replacement disk.
    if not identity(mount_info()):
        raise RuntimeError("HDD changed during stop; inspect manually")
    unmount()
    return "アンマウント完了。HDDを安全に取り外せます。"

def fstab_matches():
    p = run(["findmnt", "--fstab", "-rn", "-M", str(MOUNT), "-o", "SOURCE,FSTYPE"], check=False)
    return p.returncode == 0 and p.stdout.split() == ["UUID="+CFG["uuid"], FSTYPE]

def connect():
    if not DEVICE.exists():
        raise RuntimeError("指定されたUUIDのHDDが接続されていません。")
    if not fstab_matches():
        raise RuntimeError("fstabのUUIDまたはファイルシステムが設定と一致しません。")
    info = mount_info()
    if info and not identity(info):
        raise RuntimeError("別のファイルシステムまたは古いマウントを検出。手動確認が必要です。")
    stop()
    if mount_info() is not None:
        if not identity(mount_info()):
            raise RuntimeError("HDD changed during stop")
        unmount()
    run(["mount", str(MOUNT)], timeout=60)
    if not valid(mount_info()):
        raise RuntimeError("HDDまたは識別マーカーを確認できません。アプリを停止したままにします。")
    try:
        run(COMPOSE + ["up", "-d", "--no-deps", "--force-recreate", "--no-build", "--pull", "never"] + SERVICE_ARGS, timeout=150)
        if not valid(mount_info()) or set(services()) != SERVICES:
            raise RuntimeError("起動の確認に失敗しました。")
    except Exception:
        stop()
        raise
    return "HDDの再マウントと写真管理・スキャンの起動が完了しました。"

def assert_deployment_unchanged():
    helper_path = Path(__file__).with_name("deployment_config.py")
    spec = importlib.util.spec_from_file_location("deployment_config", helper_path)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    result = run(COMPOSE + ["config", "--format", "json"], timeout=20, check=False)
    if result.returncode:
        raise RuntimeError("Compose設定を解決できません。")
    effective = helper.deployment(json.loads(result.stdout))
    if any(effective[k] != CFG[k] for k in effective):
        raise RuntimeError("設定が変更されました。HDD管理サービスを再インストールしてください。")

def execute(action):
    if action not in {"status", "eject", "connect"}:
        return {"ok": False, "message": "許可されていない操作"}
    if not LOCK.acquire(blocking=False):
        return {"ok": False, "busy": True, "message": "処理中です。"}
    try:
        assert_deployment_unchanged()
        if action == "status":
            return {"ok": True, **status()}
        result = {"ok": True, "message": {"eject": eject, "connect": connect}[action]()}
        print(f"{action}: {result['message']}", flush=True)
        return result
    except Exception as e:
        print(f"{action}: {type(e).__name__}: {e}", flush=True)
        return {"ok": False, "message": str(e)}
    finally:
        LOCK.release()

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        _, uid, gid = struct.unpack("3i", self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        # Only the configured container identity (or root for local diagnostics).
        if not (uid == 0 or (uid == CFG["uid"] and gid == CFG["gid"])):
            return
        try:
            raw = self.rfile.readline(32)
            action = raw.decode("ascii").strip() if raw.endswith(b"\n") else ""
        except (OSError, UnicodeError):
            return
        result = execute(action)
        try: self.wfile.write((json.dumps(result, ensure_ascii=False)+"\n").encode())
        except OSError: pass

class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

def main():
    if os.geteuid() != 0:
        raise RuntimeError("Root service required")
    configure(json.loads(CONFIG_PATH.read_text()))
    SOCKET_DIR.mkdir(mode=0o750, exist_ok=True)
    os.chown(SOCKET_DIR, 0, CFG["gid"])
    os.chmod(SOCKET_DIR, 0o750)
    if SOCKET.exists(): SOCKET.unlink()
    with Server(str(SOCKET), Handler) as server:
        os.chown(SOCKET, 0, CFG["gid"])
        os.chmod(SOCKET, 0o660)
        server.serve_forever()

if __name__ == "__main__":
    main()
