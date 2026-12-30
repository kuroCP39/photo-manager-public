"""Extract only non-secret storage settings from resolved Docker Compose JSON."""
import json
import re
import subprocess
from pathlib import Path

MEDIA_TARGET="/data/Memory"
DATA_TARGET="/app/data"
SOCKET_TARGET="/run/photo-manager-hdd"
MEDIA_SERVICES=("photo-manager","photo-manager-scan")
DATA_SERVICES=MEDIA_SERVICES+("photo-manager-backup","photo-manager-admin")
SUPPORTED_FS={"ntfs3","ext4","xfs","exfat"}

# Compose-go historically omitted false; newer releases omit true instead.
# Calibrate against the same Compose invocation, not its version string.
PROBE_SERVICE="photo-manager-bind-format-probe"
PROBE={"services":{PROBE_SERVICE:{"image":"scratch","volumes":[
    {"type":"bind","source":"/","target":"/probe-false","bind":{"create_host_path":False}},
    {"type":"bind","source":"/","target":"/probe-true","bind":{"create_host_path":True}},
    "/:/probe-short",
]}}}
MISSING=object()

def bind_flag(volume):
    bind=volume.get("bind",{})
    if not isinstance(bind,dict):
        raise ValueError("Invalid Compose bind options")
    flag=bind.get("create_host_path",MISSING)
    if flag is not MISSING and type(flag) is not bool:
        raise ValueError("Invalid Compose create_host_path value")
    return flag

def probe_default(config):
    volumes=config["services"][PROBE_SERVICE]["volumes"]
    flags=[]
    for target in ("/probe-false","/probe-true","/probe-short"):
        matches=[v for v in volumes if v.get("target")==target and v.get("type")=="bind"]
        if len(matches)!=1:
            raise ValueError("Cannot determine Compose bind format")
        flags.append(bind_flag(matches[0]))
    if flags==[MISSING,True,True]:
        return False
    if flags[0] is False and all(f is True or f is MISSING for f in flags[1:]):
        # A missing value must not be accepted as false in either case.
        return True
    raise ValueError("Unsupported Compose bind format")

def resolve_compose(command, *, cwd=None, env=None, require_admin=True):
    # The extra service is used for config rendering only; it is never started.
    result=subprocess.run(command+["-f","-","config","--format","json"],
        input=json.dumps(PROBE),capture_output=True,text=True,cwd=cwd,env=env,timeout=30)
    if result.returncode:
        raise ValueError("Compose設定を解決できません。docker compose config --quiet で確認してください。")
    config=json.loads(result.stdout)
    return deployment(config,require_admin=require_admin,missing_flag=probe_default(config))

def bind_source(service,target,missing_flag=True):
    matches=[v for v in service.get("volumes",[]) if v.get("target")==target]
    if len(matches)!=1 or matches[0].get("type")!="bind":
        raise ValueError("Required bind mount missing: "+target)
    v=matches[0]
    flag=bind_flag(v)
    if (missing_flag if flag is MISSING else flag) is not False:
        raise ValueError("Unsafe bind mount: "+target)
    p=Path(v["source"])
    if not p.is_absolute():
        raise ValueError("Compose must resolve absolute host paths")
    return str(p)

def deployment(config, require_admin=True, *, missing_flag=True):
    services=config["services"]
    name=config["name"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*",name):raise ValueError("Invalid Compose project name")
    media={bind_source(services[s],MEDIA_TARGET,missing_flag) for s in MEDIA_SERVICES}
    if require_admin and "photo-manager-admin" not in services:
        raise ValueError("Storage-admin overlay is missing")
    data_services=DATA_SERVICES if "photo-manager-admin" in services else DATA_SERVICES[:-1]
    data={bind_source(services[s],DATA_TARGET,missing_flag) for s in data_services}
    identities={str(services[s].get("user","")) for s in data_services}
    if len(media)!=1 or len(data)!=1 or len(identities)!=1:
        raise ValueError("Compose services do not agree on storage paths and user")
    media,data=media.pop(),data.pop()
    identity=identities.pop()
    if not re.fullmatch(r"[0-9]+:[0-9]+",identity):raise ValueError("Numeric PHOTO_UID and PHOTO_GID required")
    uid,gid=map(int,identity.split(":"))
    if not uid or not gid:raise ValueError("Container root UID/GID is not supported")
    if "photo-manager-admin" in services:
        if any(v.get("target")==MEDIA_TARGET for v in services["photo-manager-admin"].get("volumes",[])):
            raise ValueError("Admin must not bind the media directory")
        if bind_source(services["photo-manager-admin"],SOCKET_TARGET,missing_flag)!=SOCKET_TARGET:
            raise ValueError("Unexpected broker socket source")
        if not any(v.get("target")==SOCKET_TARGET and v.get("read_only") is True for v in services["photo-manager-admin"]["volumes"]):
            raise ValueError("Broker directory must be read-only")
    m,d=Path(media),Path(data)
    if m==d or m in d.parents or d in m.parents:
        raise ValueError("Media and database paths must be separate")
    return dict(project_name=name,media_path=media,data_path=data,uid=uid,gid=gid)

if __name__=="__main__":
    import sys
    try: print(json.dumps(deployment(json.load(sys.stdin))))
    except Exception as e: raise SystemExit("Invalid deployment configuration: "+str(e))
