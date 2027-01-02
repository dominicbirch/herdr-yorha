import fcntl
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import models
from sandbox import sandbox


class SandboxTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(models, "DATA", self.root))
        (self.root / "llama-b13837").mkdir()
        (self.root / "llama-b13837/llama-server").touch()
        self.weights = self.root / "models"
        self.weights.mkdir()
        self.ipc = self.root / "ipc"
        self.ipc.mkdir()
        for name in (*models.QWEN_SHARDS, models.MODELS["nemochonk"][1], models.BGE):
            (self.weights / name).touch()

    def test_inference_mounts_only_selected_weights_and_private_socket_directory(self):
        for names in [models.QWEN_SHARDS, (models.MODELS["nemochonk"][1],), (models.BGE,)]:
            with self.subTest(names=names):
                args = models.server_command(names[0], [], self.ipc)
                self.assertEqual(args[0], "/usr/bin/bwrap")
                for flag in ("--unshare-all", "--disable-userns", "--new-session", "--clearenv", "--offline"):
                    self.assertIn(flag, args)
                self.assertNotIn("--share-net", args)
                self.assertNotIn("/workspace", args)
                self.assertNotIn(str(Path.home()), args)
                self.assertEqual(args.count("--bind"), 1)
                self.assertEqual(args[args.index("--bind") + 1], self.ipc)
                self.assertEqual([args[i + 1] for i, arg in enumerate(args) if arg == "--dev-bind"],
                                 [] if names[0] == models.BGE else ["/dev/nvidiactl", "/dev/nvidia-uvm", "/dev/nvidia0"])
                for file in self.weights.iterdir():
                    if file.name in names:
                        self.assertEqual(args[args.index(file) - 1], "--ro-bind")
                    else:
                        self.assertNotIn(file, args)

    def test_default_context_and_runtime_with_an_existing_install(self):
        (self.root / "llama").mkdir()
        (self.root / "llama/llama-server").touch()
        for model in ("qwen", "nemochonk"):
            with self.subTest(model=model), patch.object(models, "server") as start:
                with models.language_model(model):
                    pass
                filename, flags = start.call_args.args
                self.assertEqual(flags[flags.index("-c") + 1], "262144")
                self.assertIn(self.root / "llama-b13837", models.server_command(filename, flags, self.ipc))
                if model == "nemochonk":
                    self.assertEqual(flags[flags.index("--reasoning-budget") + 1], "0")
        self.assertIn(self.root / "llama", models.server_command(models.BGE, [], self.ipc))

    def test_missing_second_shard_or_symlink_never_starts_inference(self):
        first, second = models.QWEN_SHARDS
        (self.weights / second).unlink()
        with patch.object(subprocess, "Popen") as start:
            with self.assertRaises(ValueError), models.server(first, []):
                self.fail()
            (self.weights / second).symlink_to(self.weights / first)
            with self.assertRaises(ValueError), models.server(first, []):
                self.fail()
            start.assert_not_called()

    def test_backend_exit_releases_gpu_while_disconnected_client_stays_open(self):
        fixture = """
import socket, sys
from pathlib import Path
with socket.socket(socket.AF_UNIX) as listener:
    listener.bind(str(Path(sys.argv[1]) / 'model.sock'))
    listener.listen()
    with listener.accept()[0] as client:
        client.recv(1024)
        client.sendall(b'HTTP/1.0 200 OK\\r\\n\\r\\n')
    with listener.accept()[0]:
        pass
"""
        with (patch.object(models, "server_command", side_effect=lambda model, options, directory:
                           [sys.executable, "-Ic", fixture, directory]), models.gpu() as lock,
              models.server("fixture", [], gpu_lock=lock) as path, (self.root / "gpu.lock").open() as queued):
            with self.assertRaises(BlockingIOError):
                fcntl.flock(queued, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with socket.socket(socket.AF_UNIX) as client:
                client.connect(str(path))
            deadline = time.monotonic() + 3
            while True:
                try:
                    fcntl.flock(queued, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        self.fail("Disconnected client retained the GPU lock")
                    time.sleep(0.01)

    def test_sandbox_failure_never_retries_on_host(self):
        with patch.object(subprocess, "Popen", side_effect=FileNotFoundError("bwrap")) as start:
            with self.assertRaises(FileNotFoundError):
                models.embed("sample")
            start.assert_called_once()
            self.assertEqual(start.call_args.args[0][0], "/usr/bin/bwrap")
            self.assertEqual(start.call_args.kwargs["env"], {})

    @unittest.skipUnless(os.getenv("YORHA_TEST_SANDBOX") == "1", "requires a host with Bubblewrap and user namespaces")
    def test_real_namespace_blocks_host_access_and_workspace_writes(self):
        probe = """
import errno, json, os, socket
from pathlib import Path
assert Path('/workspace/file').read_text() == 'original'
try:
    Path('/workspace/file').write_text('changed')
except OSError as exc:
    assert exc.errno in (errno.EROFS, errno.EACCES)
else:
    raise AssertionError('Workspace was writable')
assert not os.environ.get('YORHA_SECRET_TEST')
assert not list(Path('/home').iterdir())
assert not Path('/var/run/docker.sock').exists()
assert not list(Path('/dev').glob('nvidia*'))
assert [name for index, name in socket.if_nameindex()] == ['lo']
print(json.dumps([os.readlink('/proc/self/ns/' + name) for name in ['net','pid','mnt']]))
"""
        (self.ipc / "file").write_text("original")
        cmd = sandbox(["/usr/bin/python3", "-IB", "-c", probe], ["--ro-bind", self.ipc, "/workspace"])
        output = subprocess.check_output(cmd, env={"YORHA_SECRET_TEST": "private"}, timeout=10)
        for name, identifier in zip(["net", "pid", "mnt"], json.loads(output), strict=True):
            self.assertNotEqual(identifier, os.readlink("/proc/self/ns/" + name))
        self.assertEqual((self.ipc / "file").read_text(), "original")
