import hashlib
import json
import math
from pathlib import Path
import subprocess
import time

from models import embed

CONTAINER = "yorha-memory"
DOCKER = ["docker", "--host=unix:///var/run/docker.sock"]
LABEL = "io.yorha.memory"
MOUNT = "/var/lib/postgresql/data"


def project():
    result = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            text=True, capture_output=True)
    return Path(result.stdout.rstrip("\n")).resolve().parent if not result.returncode else Path.cwd()


def scope():
    return hashlib.sha256(bytes(project())).hexdigest()


def docker(*args):
    return subprocess.check_output([*DOCKER, *args], text=True, timeout=25)


def verify_container():
    info = json.loads(docker("inspect", "--type=container", CONTAINER))[0]
    if (info["Config"]["Labels"].get(LABEL) != "1" or info["HostConfig"]["NetworkMode"] != "none"
            or not any(m.get("Name") == CONTAINER and m["Destination"] == MOUNT for m in info["Mounts"])):
        raise ValueError("Expected an isolated YoRHa memory container with its own volume.")
    if not info["State"]["Running"]:
        docker("start", CONTAINER)
        ready()


def sql(query):
    return subprocess.run([*DOCKER, "exec", "-i", "-u", "postgres", CONTAINER,
                           "psql", "-XqAt", "-v", "ON_ERROR_STOP=1"],
                          input=query, text=True, capture_output=True, check=True, timeout=20).stdout.strip()


def ready():
    for _ in range(90):
        try:
            if docker("exec", CONTAINER, "cat", "/proc/1/comm").strip() == "postgres" and sql("SELECT 1;") == "1":
                return
        except subprocess.CalledProcessError:
            pass
        time.sleep(0.25)
    raise ValueError("Memory did not start.")


def setup():
    if not docker("ps", "-aq", "--filter", f"name=^/{CONTAINER}$").strip():
        docker("volume", "create", "--label", LABEL + "=1", CONTAINER)
        labels = json.loads(docker("volume", "inspect", CONTAINER))[0]["Labels"]
        if not labels or labels.get(LABEL) != "1":
            raise ValueError("Volume name already in use.")
        docker("run", "--detach", "--name", CONTAINER, "--label", LABEL + "=1", "--pull=never",
               "--network=none", "--memory=512m", "--cpus=1", "-v", f"{CONTAINER}:{MOUNT}",
               "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "pgvector/pgvector:pg17",
               "postgres", "-c", "listen_addresses=", "-c", "log_min_error_statement=panic")
    verify_container()
    ready()
    sql("""CREATE EXTENSION IF NOT EXISTS vector;
           CREATE TABLE IF NOT EXISTS notes (
               id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
               project text NOT NULL, note text NOT NULL, embedding vector(384) NOT NULL,
               saved_at timestamptz NOT NULL DEFAULT now(), UNIQUE(project, note)
           );""")
    print("Project memory ready · local Docker socket only")


def vector(text):
    if not text.strip() or len(text.encode()) > 1500:
        raise ValueError("Use 1–1500 bytes per note or query.")
    values = embed(text)
    if len(values) != 384 or not all(math.isfinite(v) for v in values):
        raise ValueError("Invalid local embedding.")
    return "'" + json.dumps(values) + "'::vector"


def memory(action, text=""):
    verify_container()
    key = scope()
    if action == "save":
        encoded = text.encode().hex()
        return sql(f"""INSERT INTO notes(project, note, embedding)
                        VALUES ('{key}', convert_from(decode('{encoded}', 'hex'), 'UTF8'), {vector(text)})
                        ON CONFLICT(project,note) DO UPDATE SET embedding=EXCLUDED.embedding RETURNING id;""")
    if action == "forget":
        return sql(f"DELETE FROM notes WHERE project='{key}' AND id={int(text)} RETURNING id;")
    order = "ORDER BY id DESC LIMIT 30"
    if action == "recall":
        if sql(f"SELECT 1 FROM notes WHERE project='{key}' LIMIT 1;") != "1":
            return []
        distance = "embedding <=> " + vector(text)
        order = f"AND {distance} < 0.45 ORDER BY {distance} LIMIT 4"
    elif action != "list":
        raise ValueError("Unknown memory operation.")
    rows = sql(f"SELECT json_build_array(id,note) FROM notes WHERE project='{key}' {order};")
    return [json.loads(row) for row in rows.splitlines()]
