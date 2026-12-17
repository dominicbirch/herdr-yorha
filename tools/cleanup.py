from collections import Counter
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import time


def git(repo, *args):
    return subprocess.run(
        ["git", "--no-optional-locks", "--no-replace-objects", "-c", "core.fsmonitor=false", "-C", repo, *args],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45,
    ).stdout


@dataclass(frozen=True)
class Tree:
    repo: Path
    path: Path
    head: str
    branch: str
    protected: bool


def registered(repo):
    records = git(repo, "worktree", "list", "--porcelain", "-z").split(b"\0\0")
    for record in records[1:]:
        if not record:
            continue
        fields = {}
        for line in record.split(b"\0"):
            key, _, value = os.fsdecode(line).partition(" ")
            fields[key] = value
        yield Tree(repo, Path(fields["worktree"]), fields.get("HEAD", ""),
                   fields.get("branch", "detached"), "locked" in fields or "prunable" in fields)


def active_paths():
    terminals = json.loads(subprocess.check_output(["hc", "ls"], timeout=10))["terminals"]
    spaces = json.loads(subprocess.check_output(["herdr-app", "ls"], timeout=10))["spaces"]
    paths = {Path(t["cwd"]).resolve() for t in terminals if t.get("cwd")}
    paths.update(Path(s["folder"]).resolve() for s in spaces if not s["machine"] and s.get("folder"))
    for pid in Path("/proc").glob("[0-9]*"):
        try:
            if pid.stat().st_uid != os.getuid():
                continue
            for link in [pid / "cwd", *pid.glob("fd/*")]:
                try:
                    target = link.readlink()
                    if target.is_absolute():
                        paths.add(target)
                except PermissionError:
                    if link.name == "cwd" and (pid / "comm").read_text().strip() in {"codex", "claude", "opencode"}:
                        parent = (pid / "stat").read_text().rsplit(")", 1)[1].split()[1]
                        shell = Path("/proc") / parent
                        if (shell / "comm").read_text().strip() not in {"fish", "bash", "zsh", "sh"}:
                            raise ValueError("Cannot establish the folder of a running agent.")
                        paths.add((shell / "cwd").readlink())
                except (FileNotFoundError, ProcessLookupError):
                    continue
        except (FileNotFoundError, ProcessLookupError):
            continue
    return paths


def default_tip(repo):
    ref = git(repo, "symbolic-ref", "refs/remotes/origin/HEAD").strip()
    return git(repo, "rev-parse", "--verify", ref + b"^{commit}").strip().decode()


def in_use(tree, paths):
    return any(path.is_relative_to(tree.path) for path in paths)


def reason(tree, tip, paths):
    path = tree.path
    if tree.protected or not tree.head or not (path / ".git").is_file():
        return "locked or unavailable"
    if path.resolve() != path or (path / ".git").is_symlink() or path == tree.repo:
        return "unsafe path"
    if in_use(tree, paths):
        return "in use"
    meta = Path(os.fsdecode(git(path, "rev-parse", "--absolute-git-dir").rstrip(b"\n")))
    if (meta.parent != tree.repo / ".git/worktrees" or meta.resolve() != meta
            or (meta / "gitdir").read_bytes().rstrip(b"\n") != bytes(path / ".git")):
        return "unexpected Git directory"
    if any((meta / name).exists() for name in (
        "locked", "index.lock", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
        "BISECT_START", "rebase-merge", "rebase-apply", "sequencer", "refs/bisect",
    )):
        return "operation in progress"
    activity = [path, meta / "HEAD", meta / "index"]
    if (meta / "logs/HEAD").exists():
        activity.append(meta / "logs/HEAD")
    if time.time() - max(p.stat().st_mtime for p in activity) < 86400:
        return "used within 24h"
    if git(tree.repo, "rev-list", "-1", tree.head, "--not", tip):
        return "unmerged"
    if git(path, "status", "--porcelain=v1", "-z", "--ignored=matching",
           "--ignore-submodules=none", "--untracked-files=all"):
        return "changes or extra files"
    if any(entry and not entry.startswith(b"H ") for entry in git(path, "ls-files", "-v", "-z").split(b"\0")):
        return "hidden index entries"
    if (path / ".gitmodules").exists():
        return "submodules"
    history = git(path, "reflog", "show", "-n", "101", "--format=%H", "HEAD").splitlines()
    if len(history) > 100 or (history and git(path, "rev-list", "-1", *history, "--not", "--all")):
        return "check reflog"
    return None


def remove(tree):
    if tree not in registered(tree.repo):
        raise ValueError("Worktree registration or HEAD changed.")
    blocked = reason(tree, default_tip(tree.repo), active_paths())
    if blocked:
        raise ValueError(blocked)
    if tree not in registered(tree.repo) or in_use(tree, active_paths()):
        raise ValueError("Worktree changed or became active during verification.")
    git(tree.repo, "worktree", "remove", "--", tree.path)
    if tree.path.exists() or any(t.path == tree.path for t in registered(tree.repo)):
        raise ValueError("Could not verify removal.")


def scan(root, include_siblings=True):
    paths = active_paths()
    candidates = []
    skipped = Counter()
    repos = {root, *root.iterdir()}
    if include_siblings:
        repos.update(root.parent.iterdir())
    for repo in sorted(repos):
        if not (repo / ".git/worktrees").is_dir() or repo.is_symlink():
            continue
        try:
            trees = list(registered(repo))
            tip = default_tip(repo)
        except (OSError, subprocess.SubprocessError):
            skipped["repos without a verified default branch"] += 1
            continue
        for tree in trees:
            try:
                blocked = reason(tree, tip, paths)
            except (OSError, subprocess.SubprocessError):
                blocked = "unable to verify"
            if blocked:
                skipped[blocked] += 1
            else:
                candidates.append(tree)
    return candidates, skipped


def cleanup(root, preview_only, include_siblings=True):
    print("YoRHa  /  Checking local worktrees and live sessions…", flush=True)
    candidates, skipped = scan(root, include_siblings)
    for label, count in skipped.most_common():
        print(f"  {count:>4}  kept · {label}")
    print(f"\n{len(candidates)} eligible · clean, older than 24h, merged into local origin default")
    for i, tree in enumerate(candidates, 1):
        print(f"{i:>4}  {tree.head[:10]}  {ascii(tree.branch.removeprefix('refs/heads/'))}  {ascii(str(tree.path))}")
    if preview_only or not candidates or not os.isatty(0):
        return
    print("Check for open editors and detached sessions. Only select checkouts you have finished with.")
    numbers = input("\nNumbers separated by spaces · Enter cancels\n› ").split()
    if not numbers:
        return
    if any(not n.isdecimal() or not 1 <= int(n) <= len(candidates) for n in numbers):
        raise ValueError("Invalid selection. Nothing removed.")
    selected = [candidates[i - 1] for i in sorted(set(map(int, numbers)))]
    for tree in selected:
        print("Remove checkout", ascii(str(tree.path)))
    if input(f"Keep branches and remove {len(selected)} checkouts? Type REMOVE to confirm\n› ") != "REMOVE":
        return
    for tree in selected:
        try:
            remove(tree)
            print("Removed", ascii(str(tree.path)))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print("Stopped", ascii(str(tree.path)), ascii(str(exc)))
            break
