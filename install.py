import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
CLONES = {
    "yorha-side": "mods/sheet-side",
    "yorha-tabs": "mods/sheet-tabs",
    "yorha-new-menu": "mods/new-menu",
    "yorha-picker": "mods/picker",
    "yorha-palette": "frame/palette",
}


def stage_agent_icons(home, stage, *, codex=None, claude=None):
    config = home / "programs.json"
    settings = json.loads(config.read_text()) if config.exists() else {}
    programs = settings.setdefault("programs", {})
    paths = {}
    for key, source in (("codex", codex), ("claude", claude)):
        if source is None:
            paths[key] = programs.get(key, {}).get("icon") or f"icons/{key}.svg"
            continue
        data = source.read_bytes()
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"Provide the {key} desktop icon as a PNG.")
        digest = hashlib.sha256(data).hexdigest()[:12]
        paths[key] = f"my-icons/yorha-{key}-{digest}.png"
        (stage / "my-icons").mkdir(exist_ok=True)
        (stage / paths[key]).write_bytes(data)
        programs.setdefault(key, {}).update(icon=paths[key], tint=False)
    if codex or claude:
        (stage / "programs.json").write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    return paths


def prepare(home, stage, folder, channel, codex_icon, claude_icon):
    mods = stage / "mods"
    for name, origin in CLONES.items():
        target = mods / name
        target.mkdir(parents=True)
        for src in (home / origin).iterdir():
            if src.suffix in {".js", ".svg"} or src.name == "mod.json":
                (target / src.name).write_bytes(src.read_bytes().rstrip(b"\n") + b"\n")
    subprocess.run(["patch", "-p1", "--batch", "--forward", "--fuzz=0",
                    "-i", ROOT / "navigation.patch"], cwd=mods, check=True)
    board = mods / "yorha"
    board.mkdir()
    for name in ("main.js", "work.js", "agents.js", "reviews.js", "tasks.js", "launcher.js",
                 "ui.js", "mark.svg", "source.py", "mod.json"):
        shutil.copyfile(ROOT / "mods/yorha" / name, board / name)
    icons = stage_agent_icons(home, stage, codex=codex_icon, claude=claude_icon)
    (board / "local.js").write_text(
        f"export const defaultFolder = {json.dumps(str(folder))};\n"
        f"export const reviewChannel = {json.dumps(channel)};\n"
        f"export const agentIcons = {json.dumps(icons)};\n"
    )
    for directory in ("layouts", "themes"):
        (stage / directory).mkdir()
        shutil.copyfile(ROOT / directory / "yorha.json", stage / directory / "yorha.json")
    keys = json.loads((home / "keys.json").read_text())
    keys.setdefault("layout:yorha", {}).update(json.loads((ROOT / "bindings.json").read_text()))
    (stage / "keys.json").write_text(json.dumps(keys, indent=2, ensure_ascii=False) + "\n")
    for mod in sorted(mods.iterdir()):
        subprocess.run(["herdr-app", "check", mod], check=True)


def install(home, stage, check):
    changes = []
    for src in stage.rglob("*"):
        if not src.is_file() or src.name in {"gpui-kit.d.ts", "jsconfig.json"}:
            continue
        path = src.relative_to(stage)
        dest = home / path
        if dest.is_symlink() or not dest.resolve().is_relative_to(home):
            raise ValueError(f"Refusing linked destination {path}")
        if dest.exists() and dest.read_bytes().rstrip(b"\n") == src.read_bytes().rstrip(b"\n"):
            continue
        changes.append(path)
    if not changes:
        print("Already up to date.")
        return
    changes.sort(key=lambda p: (p.parts[0] != "my-icons", p.parts[0] != "mods", p.name == "main.js", str(p)))
    print("Changes:", *changes, sep="\n  ")
    if check:
        return
    backups = home / "backups"
    backups.mkdir(mode=0o700, exist_ok=True)
    backup = Path(tempfile.mkdtemp(dir=backups, prefix="before-yorha-"))
    print("Backup:", backup)
    new_files = []
    for path in changes:
        dest = home / path
        if dest.exists():
            (backup / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, backup / path)
        else:
            new_files.append(str(path))
    (backup / "added-files.json").write_text(json.dumps(new_files, indent=2))
    for path in changes:
        dest = home / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=".yorha-", delete=False) as tmp:
            tmp.write((stage / path).read_bytes())
        os.replace(tmp.name, dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--duel-root", type=Path, required=True)
    parser.add_argument("--channel-id", default="")
    parser.add_argument("--codex-icon", type=Path, help="Local OpenAI desktop PNG for Codex")
    parser.add_argument("--claude-icon", type=Path, help="Local Claude desktop PNG for Claude Code")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    folder = args.duel_root.resolve(strict=True)
    if not folder.is_dir() or (args.channel_id and not re.fullmatch(r"[CG][A-Z0-9]+", args.channel_id)):
        parser.error("Provide a directory and an optional Slack channel ID.")
    home = Path(os.environ.get("HERDR_APP_HOME", Path.home() / ".config/herdr-app")).resolve(strict=True)
    with tempfile.TemporaryDirectory() as stage:
        prepare(home, Path(stage), folder, args.channel_id, args.codex_icon, args.claude_icon)
        install(home, Path(stage), args.check)
