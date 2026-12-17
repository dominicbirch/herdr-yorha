from contextlib import contextmanager
import fcntl
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

DATA = Path.home() / ".local/share/herdr-yorha"
MODELS = {
    "qwen": ("Qwen4 35B-A3B", "Qwen4-35B-A3B-UD-IQ2_XS-00001-of-00002.gguf"),
    "kimi": ("Kimi Linear 48B", "moonshotai_Kimi-Linear-48B-A3B-Instruct-IQ2_M.gguf"),
}
BGE = "bge-small-en-v1.5-f16.gguf"


@contextmanager
def gpu():
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (DATA / "gpu.lock").open("a") as lock:
        print("Waiting for the local GPU…", file=sys.stderr, flush=True)
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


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


@contextmanager
def server(model, options):
    runtime = DATA / "llama"
    weights = DATA / "models" / model
    if not weights.is_file() or not (runtime / "llama-server").is_file():
        raise ValueError("Missing local runtime or model: " + model)
    with tempfile.TemporaryDirectory(prefix="yorha-", dir="/tmp") as directory:
        path = Path(directory) / "model.sock"
        env = {"PATH": os.defpath, "HOME": str(Path.home()), "LD_LIBRARY_PATH": str(runtime)}
        args = [runtime / "llama-server", "--offline", "--host", path, "--no-ui", "--no-warmup",
                "-m", weights, "-np", "1", "-t", "4", *options]
        with tempfile.TemporaryFile() as log:
            process = subprocess.Popen(args, env=env, stderr=log, stdout=log, stdin=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 180
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        log.seek(0)
                        raise RuntimeError(log.read().decode(errors="replace")[-600:])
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
                yield path
            finally:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def embed(text):
    with server(BGE, ["--embedding", "--pooling", "cls", "--device", "none", "-c", "512"]) as path:
        result = request(path, "/v1/embeddings", {"input": text, "model": "local"})
    return result["data"][0]["embedding"]


@contextmanager
def language_model(model, context=8192):
    title, filename = MODELS[model]
    with gpu():
        print(title + " · offline · loading and thinking…", file=sys.stderr, flush=True)
        with server(filename, ["--lazy-mode", "on", "--fit-target", "1536", "--reasoning", "off",
                               "-c", str(context), "-b", "512", "-ub", "256"]) as path:
            yield path


def complete(model, messages, tokens=1536):
    with language_model(model) as path:
        result = request(path, "/v1/chat/completions", {"messages": messages, "model": "local",
                                                       "temperature": 0.3, "max_tokens": tokens})
    answer = result["choices"][0]["message"]["content"]
    if not answer:
        raise ValueError("Empty answer. Try a shorter prompt.")
    return answer.strip()
