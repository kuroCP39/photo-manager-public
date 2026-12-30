"""Check existing named containers against the new deployment, without printing secrets."""
import json, sys

def validate(container,project_name,project,service,cfg):
    labels=container["Config"]["Labels"]
    if labels.get("com.docker.compose.project")!=project_name:
        raise ValueError("Container belongs to another Compose project")
    if labels.get("com.docker.compose.service")!=service:
        raise ValueError("Unexpected container service")
    files=labels.get("com.docker.compose.project.config_files")
    if files not in (project+"/docker-compose.yml",project+"/docker-compose.yml,"+project+"/docker-compose.storage.yml"):
        raise ValueError("Container uses an unexpected Compose configuration")
    mounts={m["Destination"]:m["Source"] for m in container["Mounts"]}
    if mounts.get("/app/data")!=cfg["data_path"]:
        raise ValueError("Existing database bind mount differs")
    if service in ("photo-manager","photo-manager-scan") and mounts.get("/data/Memory")!=cfg["media_path"]:
        raise ValueError("Existing media bind mount differs")

if __name__=="__main__":
    try:
        name,project,service,config=sys.argv[1:]
        validate(json.load(sys.stdin)[0],name,project,service,json.loads(config))
    except Exception as e: raise SystemExit("Existing container check failed: "+str(e))
