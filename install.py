import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from tools import companion

ROOT = Path(__file__).resolve().parent
CLONES = {
    "yorha-side": "mods/sheet-side",
    "yorha-tabs": "mods/sheet-tabs",
    "yorha-pane": "mods/sheet-pane",
    "yorha-new-menu": "mods/new-menu",
    "yorha-picker": "mods/picker",
    "yorha-palette": "frame/palette",
    "yorha-changes": "mods/changes",
}
DUEL_COMMANDS = {"yorha." + action for action in (
    "work", "reviews", "review", "watch", "evidence", "statuses", "state", "oncall", "incident", "telemetry")}
EXECUTABLES = {Path("yorha-tools/yorha.py"), Path("yorha-tools/pair_chat.py")}


def stage_image(stage, stem, extension, data):
    digest = hashlib.sha256(data).hexdigest()[:12]
    path = f"{stem}-{digest}.{extension}"
    (stage / path).parent.mkdir(exist_ok=True)
    (stage / path).write_bytes(data)
    return path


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
        paths[key] = stage_image(stage, f"my-icons/yorha-{key}", "png", data)
        programs.setdefault(key, {}).update(icon=paths[key], tint=False)
    if codex or claude:
        (stage / "programs.json").write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    return paths


def installed_wallpaper(home, layout_path):
    try:
        options = json.loads((home / layout_path).read_text())["options"]
        image = options["wallpaper"]["set"]["on"]["board"]["background"]["image"]
    except (FileNotFoundError, KeyError, TypeError):
        return None
    if isinstance(image, str) and re.fullmatch(r"backgrounds/yorha-[0-9a-f]{12}\.(jpg|png)", image):
        if (home / image).is_file():
            return image
    return None


def stage_wallpaper(stage, source):
    data = source.read_bytes()
    if data.startswith(b"\xff\xd8\xff"):
        return stage_image(stage, "backgrounds/yorha", "jpg", data)
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return stage_image(stage, "backgrounds/yorha", "png", data)
    raise ValueError("Provide a local JPEG or PNG wallpaper.")


def stage_layout(home, stage, wallpaper=None):
    path = Path("layouts/yorha.json")
    layout = json.loads((ROOT / path).read_text())
    image = stage_wallpaper(stage, wallpaper) if wallpaper else installed_wallpaper(home, path)
    if image:
        backdrop = {"image": image, "fit": "cover"}
        layout["options"]["wallpaper"] = {
            "kind": "switch",
            "label": "Wallpaper",
            "description": "Show the local artwork behind boards and terminals.",
            "default": True,
            "set": {"on": {
                "root": {"terminal_opacity": 0.69},
                "board": {"background": backdrop},
                "main": {"background": backdrop, "content": {"pane": {"background": "#00000000"}}},
            }},
        }
    (stage / "layouts").mkdir(exist_ok=True)
    (stage / path).write_text(json.dumps(layout, indent=2, ensure_ascii=False) + "\n")


def configure_commands(home, stage, duel):
    keys = json.loads((home / "keys.json").read_text())
    shortcuts = keys.setdefault("layout:yorha", {})
    defaults = json.loads((ROOT / "bindings.json").read_text())
    for key, command in defaults.items():
        if duel or command not in DUEL_COMMANDS:
            shortcuts[key] = command
        elif shortcuts.get(key) == command:
            del shortcuts[key]
    (stage / "keys.json").write_text(json.dumps(keys, indent=2, ensure_ascii=False) + "\n")
    if not duel:
        menu = stage / "mods/yorha/mod.json"
        manifest = json.loads(menu.read_text())
        manifest["palette"] = [item for item in manifest["palette"] if item["command"] not in DUEL_COMMANDS]
        menu.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")


def prepare(home, stage, folder, channel, codex_icon, claude_icon, wallpaper, start_folder=None, *, duel=True,
            launcher=None, remove_companion=False, companion_icon=None):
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
    for name in ("main.js", "work.js", "agents.js", "reviews.js", "tasks.js", "launcher.js", "outside.js", "oncall.js",
                 "ui.js", "link.js", "mark.svg", "companion.svg", "source.py", "mod.json", "harnesses.js", "names.js", "families.js", "status.js"):
        shutil.copyfile(ROOT / "mods/yorha" / name, board / name)
    shutil.copyfile(board / "harnesses.js", mods / "yorha-new-menu/harnesses.js")
    for mod in ("yorha-side", "yorha-pane", "yorha-tabs"):
        shutil.copyfile(board / "names.js", mods / mod / "names.js")
    for name in ("drop.js", "companion-tabs.js", "hierarchy.js"):
        shutil.copyfile(ROOT / "mods/yorha-side" / name, mods / "yorha-side" / name)
    for module in ("branch.js", "meld.js"):
        shutil.copyfile(ROOT / "mods/yorha-changes" / module, mods / "yorha-changes" / module)
    tools = stage / "yorha-tools"
    tools.mkdir()
    for name in ("yorha.py", "pair_chat.py", "companion.py", "browser.py", "browser_mcp.py", "cleanup.py", "memory.py", "models.py", "harness.py", "sandbox.py", "move.py",
                 "bridge.mjs", "harness-status.mjs", "opencode-status.mjs", "start.html", "knowledge.py", "host_mcp.py", "account_mcp.py", "standards_mcp.py", "remote.py", "names.py", "rename.mjs", "oncall.py"):
        shutil.copyfile(ROOT / "tools" / name, tools / name)
    (tools / "yorha-local").mkdir()
    shutil.copyfile(ROOT / "tools/SKILL.md", tools / "yorha-local/SKILL.md")
    (tools / "root.json").write_text(json.dumps(str(folder)) + "\n")
    settings = companion.configure(home / "yorha-tools/profile.json", duel, launcher, remove_companion)
    (tools / "profile.json").write_text(json.dumps(settings) + "\n")
    saved_start = home / "yorha-tools/start.json"
    if start_folder is None and saved_start.is_file():
        start_folder = json.loads(saved_start.read_text())
    if start_folder:
        start_folder = str(start_folder)
        (tools / "start.json").write_text(json.dumps(start_folder) + "\n")
    icons = stage_agent_icons(home, stage, codex=codex_icon, claude=claude_icon)
    program_file = stage / "programs.json"
    existing = program_file if program_file.exists() else home / "programs.json"
    settings = json.loads(existing.read_text()) if existing.exists() else {}
    programs = settings.setdefault("programs", {})
    if programs.get("kimi") == {"name": "Kimi", "icon": "icons/agent.svg", "tint": True}:
        del programs["kimi"]
    for key, label, icon in (("2b", "2B", "mods/yorha/companion.svg"),
                             ("pair-chat", "Pair chat", "icons/agent.svg"),
                             ("qwen", "Qwen", "icons/agent.svg"), ("nemochonk", "NemoChonk", "icons/agent.svg")):
        programs.setdefault(key, {"name": label, "icon": icon, "tint": True})
    if companion_icon:
        data = companion_icon.read_bytes()
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Provide the companion icon as a PNG.")
        programs["2b"].update(icon=stage_image(stage, "my-icons/yorha-2b", "png", data), tint=False)
    art = {"icon": programs["2b"].get("icon") or "mods/yorha/companion.svg",
           "tint": programs["2b"].get("tint", True)}
    for mod in (board, mods / "yorha-side", mods / "yorha-new-menu"):
        (mod / "companion-art.js").write_text(f"export const companionArt = {json.dumps(art)};\n")
    program_file.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")

    (board / "local.js").write_text(
        f"export const defaultFolder = {json.dumps(str(folder))};\n"
        f"export const duelEnabled = {json.dumps(duel)};\n"
        f"export const startFolder = {json.dumps(start_folder)};\n"
        f"export const reviewChannel = {json.dumps(channel)};\n"
        f"export const agentIcons = {json.dumps(icons)};\n"
    )
    stage_layout(home, stage, wallpaper)
    (stage / "themes").mkdir()
    shutil.copyfile(ROOT / "themes/yorha.json", stage / "themes/yorha.json")
    configure_commands(home, stage, duel)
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
    priority = {"my-icons": 0, "backgrounds": 0, "yorha-tools": 0, "mods": 1}
    changes.sort(key=lambda p: (priority.get(p.parts[0], 2), p.name == "main.js", str(p)))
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
            if path in EXECUTABLES:
                os.fchmod(tmp.fileno(), 0o700)
        os.replace(tmp.name, dest)


def tool_links(home, check):
    links = {
        Path.home() / ".local/bin/yorha": "yorha.py",
        Path.home() / ".agents/skills/yorha-local": "yorha-local",
        Path.home() / ".claude/skills/yorha-local": "yorha-local",
    }
    browser = Path.home() / ".local/bin/terminal-browser"
    if not (browser.exists() or browser.is_symlink() or shutil.which("terminal-browser")):
        links[browser] = "yorha.py"
    for link, name in links.items():
        target = home / "yorha-tools" / name
        if link.is_symlink() and link.readlink() == target:
            continue
        skill = link / "SKILL.md"
        migrate = (name == "yorha-local" and not link.is_symlink() and skill.is_symlink()
                   and skill.readlink() == home / "yorha-tools/SKILL.md" and list(link.iterdir()) == [skill])
        if not migrate and (link.exists() or link.is_symlink()):
            raise ValueError(f"Refusing to replace {link}")
        print("Link:", link)
        if not check:
            link.parent.mkdir(parents=True, exist_ok=True)
            if migrate:
                skill.unlink()
                link.rmdir()
            link.symlink_to(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    roots = parser.add_mutually_exclusive_group(required=True)
    roots.add_argument("--project-root", type=Path, help="Personal projects without Duel integrations")
    roots.add_argument("--duel-root", type=Path, help="Enable the Duel work and review integrations")
    parser.add_argument("--start-folder", type=Path, help="Open this local folder when YoRHa loads")
    parser.add_argument("--channel-id", default="")
    parser.add_argument("--companion-icon", type=Path, help="Local PNG for 2B in menus and agent lists")
    parser.add_argument("--codex-icon", type=Path, help="Local OpenAI desktop PNG for Codex")
    parser.add_argument("--claude-icon", type=Path, help="Local Claude desktop PNG for Claude Code")
    parser.add_argument("--wallpaper", type=Path, help="Local JPEG or PNG behind boards and terminals")
    assistant = parser.add_mutually_exclusive_group()
    assistant.add_argument("--companion", type=Path, help="Pin a local 2B launcher for the work profile")
    assistant.add_argument("--remove-companion", action="store_true")
    parser.add_argument("--link-tools", action="store_true", help="Link the CLI and Codex/Claude skill")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.project_root and args.channel_id:
        parser.error("--channel-id requires --duel-root.")
    folder = (args.duel_root or args.project_root).expanduser().resolve()
    start = args.start_folder.expanduser().resolve() if args.start_folder else None
    if start and not start.is_dir():
        parser.error("Choose an existing starting directory.")
    if not folder.is_dir() or (args.channel_id and not re.fullmatch(r"[CG][A-Z0-9]+", args.channel_id)):
        parser.error("Provide a directory and an optional Slack channel ID.")
    home = Path(os.environ.get("HERDR_APP_HOME", Path.home() / ".config/herdr-app")).expanduser().resolve()
    if not all((home / path).is_dir() for path in CLONES.values()) or not (home / "keys.json").is_file():
        parser.error("Launch Herdr Desktop once to initialise its profile, then run python3 doctor.py.")
    if args.link_tools:
        tool_links(home, True)
    with tempfile.TemporaryDirectory() as stage:
        prepare(home, Path(stage), folder, args.channel_id, args.codex_icon, args.claude_icon, args.wallpaper,
                start, duel=args.duel_root is not None, launcher=args.companion,
                remove_companion=args.remove_companion, companion_icon=args.companion_icon)
        install(home, Path(stage), args.check)
        if args.link_tools and not args.check:
            tool_links(home, False)
