"""Read-only inventory for a YoRHa installation. Never contacts an account or starts a service."""
import argparse
from importlib.util import find_spec
import json
import os
from pathlib import Path
import platform
import shutil
import sys

from install import CLONES
from tools.models import BGE, MODELS, QWEN_SHARDS

FEATURES = ("links", "browser", "codex", "claude", "names", "oncall", "worktrees", "models", "pi", "opencode",
            "memory", "video", "phone")


def executable(path):
    return path.is_file() and os.access(path, os.X_OK)


def inventory(home, folder, duel):
    user = Path.home()
    data = user / ".local/share/herdr-yorha"
    tools = home / "yorha-tools"
    checks = {}

    def check(group, ok, action):
        missing = checks.setdefault(group, [])
        if not ok:
            missing.append(action)

    def commands(group, *names):
        for name in names:
            check(group, shutil.which(name), f"install {name} or fix PATH")

    check("desktop", sys.platform == "linux", "use Linux")
    check("desktop", sys.version_info >= (3, 10) and executable(Path("/usr/bin/python3")),
          "provide /usr/bin/python3 (3.10+)")
    commands("desktop", "herdr-app", "hc", "patch", "git")
    check("desktop", executable(Path("/usr/bin/git")), "provide /usr/bin/git")
    stock = (home / "keys.json").is_file() and all((home / origin).is_dir() for origin in CLONES.values())
    check("desktop", stock, "launch Herdr Desktop once or check HERDR_APP_HOME")
    check("desktop", folder.is_dir(), "choose an existing project directory")
    if duel:
        for name in ("gh", "fish", "xdg-open"):
            check("duel", executable(Path("/usr/bin") / name), f"provide /usr/bin/{name}")
    for name in ("codex", "claude"):
        commands(name, name)
    commands("names", "node")
    check("names", find_spec("websocket"), "install python-websocket-client for system Python")
    check("names", (data / "names/node_modules/@anthropic-ai/claude-agent-sdk/sdk.mjs").is_file(),
          "install the Claude Agent SDK as described in README.md")
    commands("oncall", "pup")
    check("oncall", duel, "choose the authorised work profile for on-call actions")
    for name in ("codex", "claude"):
        cache = user / f".{name}/plugins/cache/duel-plugins/ops-watch"
        check("oncall", any(cache.glob("*/skills/ops-watch/SKILL.md")), f"install ops-watch in {name}")
    task_root = (folder.parent if duel else folder) / ".codex/worktrees"
    check("worktrees", task_root.is_dir(), "create the selected profile's .codex/worktrees directory")

    cli = user / ".local/bin/yorha"
    check("links", executable(cli) and cli.resolve() == (tools / "yorha.py").resolve(),
          "run install.py with --link-tools")
    check("links", shutil.which("yorha") == str(cli), "put ~/.local/bin first on PATH")
    for agent in (".agents", ".claude"):
        skill = user / agent / "skills/yorha-local"
        check("links", (skill / "SKILL.md").is_file() and skill.resolve() == (tools / "yorha-local").resolve(),
              f"check ~/{agent}/skills/yorha-local")
    for feature in ("browser", "models"):
        check(feature, platform.machine() == "x86_64", "bundled runtime requires x86-64 Linux")
        commands(feature, "bash", "curl", "tar", "sha256sum")
    check("browser", executable(data / "browser/bin/terminal-browser"), "run bash local-runtime.sh --browser-only")
    commands("models", "nvidia-smi", "node", "npm")
    for feature in ("models", "memory", "video"):
        check(feature, executable(Path("/usr/bin/bwrap")), "provide Bubblewrap with user namespaces")
    check("models", executable(data / "llama/llama-server"), "install the bundled llama.cpp runtime")
    for model in [*QWEN_SHARDS, MODELS["kimi"][1]]:
        check("models", (data / "models" / model).is_file(), "missing " + model)
    for agent in ("pi", "opencode"):
        for name in ("node", "bwrap", "rg"):
            check(agent, executable(Path("/usr/bin") / name), f"provide /usr/bin/{name}")
    check("pi", executable(data / "pi/node_modules/.bin/pi"), "install the bundled Pi runtime")
    check("opencode", executable(Path("/usr/bin/evil-opencode")), "optional fork requires /usr/bin/evil-opencode")
    commands("memory", "docker")
    check("memory", Path("/var/run/docker.sock").is_socket(), "check the local Docker socket")
    check("memory", executable(data / "llama/llama-server") and (data / "models" / BGE).is_file(),
          "install the runtime and BGE embedding weights")
    studio = folder / "Last-Click"
    check("video", executable(studio / "wan/.venv/bin/python") and (studio / "studio/shoot.py").is_file()
          and (studio / "studio/alternate.py").is_file() and (studio / "wan/ComfyUI").is_dir()
          and (studio / "wan/python").is_dir(), "separate local video studio required")
    commands("video", "systemd-run", "ffmpeg")
    commands("phone", "tailscale")
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    roots = parser.add_mutually_exclusive_group()
    roots.add_argument("--duel-root", type=Path)
    roots.add_argument("--project-root", type=Path)
    parser.add_argument("--require", nargs="+", choices=FEATURES, default=[])
    parser.add_argument("--json", action="store_true", help="Print group names and missing prerequisites")
    args = parser.parse_args()
    folder = (args.duel_root or args.project_root or Path.cwd()).expanduser().resolve()
    home = Path(os.getenv("HERDR_APP_HOME") or Path.home() / ".config/herdr-app").expanduser().resolve()
    checks = inventory(home, folder, args.duel_root is not None)
    required = {"desktop", "duel", *args.require}
    if required.intersection({"pi", "opencode"}):
        required.add("models")
    if args.json:
        print(json.dumps(checks))
    else:
        print("Local file and command checks only. Sign-ins, versions, GPU and services need live checks.")
        for group, missing in checks.items():
            state = ("MISSING" if group in required else "optional") if missing else "found"
            print(f"{state:8} {group:10}", " · ".join(missing))
    return int(any(missing for group, missing in checks.items() if group in required))


if __name__ == "__main__":
    sys.exit(main())
