from contextlib import contextmanager
import fcntl
import http.client
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time

if __package__:
    from .sandbox import sandbox
else:
    from sandbox import sandbox

DATA = Path.home() / ".local/share/herdr-yorha"
DEFAULT_CONTEXT = 262144
MODELS = {
    "qwen": ("Qwen4 35B-A3B", "Qwen4-35B-A3B-UD-IQ2_XS-00001-of-00002.gguf"),
    "nemochonk": ("NemoChonk Nano 95B", "NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ2_XXS.gguf"),
}
REASONING_TOKENS = {"off": 0, "low": 1024, "high": 4096}
REPLY_TOKENS = 1536
BGE = "bge-small-en-v1.5-f16.gguf"
QWEN_SHARDS = (MODELS["qwen"][1], MODELS["qwen"][1].replace("00001-", "00002-"))


@contextmanager
def gpu():
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (DATA / "gpu.lock").open("a") as lock:
        print("Waiting for the local GPU…", file=sys.stderr, flush=True)
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield lock


def request(path, endpoint, body):
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(900)
        sock.connect(str(path))
        conn = http.client.HTTPConnection("localhost")
        conn.sock = sock
        conn.request("POST", endpoint, json.dumps(body), {"Content-Type": "application/json"})
        response = conn.getresponse()
        result = json.loads(response.read())
        if response.status != 200:
            raise ValueError(f"Local model failed ({response.status}). Check the input size.")
        return result


def server_command(model, options, directory):
    runtime = DATA / "llama-b13837"
    if model == BGE and (DATA / "llama/llama-server").is_file():
        runtime = DATA / "llama"
    if model not in (QWEN_SHARDS[0], MODELS["nemochonk"][1], BGE):
        raise ValueError("Unknown local model.")
    if runtime.is_symlink() or not (runtime / "llama-server").is_file():
        raise ValueError("Missing local runtime or model: " + model)
    mounts = ["--ro-bind", runtime, "/runtime", "--bind", directory, "/ipc"]
    for filename in QWEN_SHARDS if model == QWEN_SHARDS[0] else (model,):
        weights = DATA / "models" / filename
        if not weights.is_file() or weights.is_symlink():
            raise ValueError("Missing or linked model file: " + filename)
        mounts.extend(["--ro-bind", weights, "/weights/" + filename])
    command = ["/runtime/llama-server", "--offline", "--host", "/ipc/model.sock", "--no-ui", "--no-warmup",
               "-m", "/weights/" + model, "-np", "1", "-t", "4", *options]
    return sandbox(command, mounts, gpu=model != BGE, env={"LD_LIBRARY_PATH": "/runtime"})


def release_gpu_on_exit(process, lock, stopping):
    status = process.wait()
    if not stopping.is_set():
        fcntl.flock(lock, fcntl.LOCK_UN)
        print(f"The local model server exited (status {status}). GPU released. "
              "Start a new local session to reconnect.", file=sys.stderr, flush=True)


@contextmanager
def server(model, options, gpu_lock=None):
    with tempfile.TemporaryDirectory(prefix="yorha-", dir="/tmp") as directory:
        path = Path(directory) / "model.sock"
        args = server_command(model, options, directory)
        with tempfile.TemporaryFile() as log:
            process = subprocess.Popen(args, env={}, stderr=log, stdout=log, stdin=subprocess.DEVNULL)
            stopping = threading.Event()
            watcher = None
            try:
                deadline = time.monotonic() + 180
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        log.seek(0)
                        raise RuntimeError(log.read().decode(errors="replace")[-600:])
                    if path.is_symlink():
                        raise RuntimeError("Refusing linked inference socket.")
                    if path.is_socket():
                        try:
                            with socket.socket(socket.AF_UNIX) as probe:
                                probe.settimeout(2)
                                probe.connect(str(path))
                                probe.sendall(b"GET /health HTTP/1.0\r\nHost: localhost\r\n\r\n")
                                if b" 200 " in probe.recv(128):
                                    break
                        except ConnectionRefusedError:
                            pass
                    time.sleep(0.15)
                else:
                    raise TimeoutError("Local model startup timed out.")
                if gpu_lock is not None:
                    watcher = threading.Thread(target=release_gpu_on_exit, args=(process, gpu_lock, stopping),
                                               daemon=True)
                    watcher.start()
                yield path
            finally:
                stopping.set()
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                if watcher is not None:
                    watcher.join()


def embed(text):
    with server(BGE, ["--embedding", "--pooling", "cls", "--device", "none", "-c", "512"]) as path:
        result = request(path, "/v1/embeddings", {"input": text, "model": "local"})
    return result["data"][0]["embedding"]


@contextmanager
def language_model(model, context=DEFAULT_CONTEXT, reasoning="off"):
    title, filename = MODELS[model]
    if reasoning not in REASONING_TOKENS or (reasoning != "off" and model != "qwen"):
        raise ValueError("Choose off, low or high for Qwen. NemoChonk supports off only.")
    options = ["--lazy-mode", "on", "--fit-target", "1536", "-c", str(context), "-b", "512", "-ub", "256"]
    if model == "nemochonk":
        options += ["--moe-cache-fit", "--load-mode", "mmap", "--moe-cache-host-mib", "10240",
                    "--ctx-checkpoints", "32", "--checkpoint-min-step", "1024",
                    "--reasoning", "on", "--reasoning-budget", "0", "--reasoning-effort", "low"]
    elif reasoning == "off":
        options += ["--reasoning", "off"]
    else:
        options += ["--reasoning", "on", "--reasoning-effort", reasoning, "--reasoning-format", "deepseek",
                    "--reasoning-budget", str(REASONING_TOKENS[reasoning]), "--no-reasoning-preserve"]
    with gpu() as lock:
        print(f"{title} · offline · reasoning {reasoning} · loading…", file=sys.stderr, flush=True)
        with server(filename, options, gpu_lock=lock) as path:
            yield path


def complete(model, messages, tokens=REPLY_TOKENS, *, reasoning="off"):
    with language_model(model, reasoning=reasoning) as path:
        result = request(path, "/v1/chat/completions", {"messages": messages, "model": "local",
                                                       "temperature": 0.3, "max_tokens": tokens + REASONING_TOKENS[reasoning]})
    answer = result["choices"][0]["message"]["content"]
    if not answer:
        raise ValueError("Empty answer. Try a shorter prompt.")
    return answer.strip()
