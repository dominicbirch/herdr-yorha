import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { addStats, committedChanges, fileDiffArguments, findBranchBase, firstFileDiff, sameComparison } from "../mods/yorha-changes/branch.js";
import { meldCommand } from "../mods/yorha-changes/meld.js";

const identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"];

process.env.GIT_CONFIG_GLOBAL = process.env.GIT_CONFIG_SYSTEM = "/dev/null";
for (const name of execFileSync("git", ["rev-parse", "--local-env-vars"], { encoding: "utf8" }).trim().split("\n")) delete process.env[name];

function repository(t, branch) {
  const folder = mkdtempSync(join(tmpdir(), "yorha-changes-"));
  t.after(() => rmSync(folder, { recursive: true, force: true }));
  const run = (...args) => execFileSync("git", [...identity, ...args], { cwd: folder, encoding: "utf8" }).trim();
  const commit = files => {
    for (const [name, text] of Object.entries(files)) writeFileSync(join(folder, name), text);
    run("add", "-A");
    run("commit", "-qm", "Change");
  };
  const git = async args => {
    const { status, stdout, stderr } = spawnSync("git", args, { cwd: folder, encoding: "utf8" });
    return { code: status, stdout, stderr };
  };
  run("init", "-q", "-b", branch);
  commit({ "kept.txt": "one\n", "gone.txt": "old\n" });
  return { run, commit, git, folder };
}

test("a branch is compared with where it left main, ignoring uncommitted edits", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  const start = run("rev-parse", "HEAD");
  run("switch", "-qc", "feature");
  rmSync(join(folder, "gone.txt"));
  commit({ "kept.txt": "one\ntwo\n", "new name.txt": "a\n" });
  run("switch", "-q", "--detach", "main");
  commit({ "main-only.txt": "later\n" });
  run("branch", "-f", "main", "HEAD");
  run("switch", "-q", "feature");

  const base = await findBranchBase(git);
  assert.deepEqual(base, { ref: "main", commit: start, head: run("rev-parse", "HEAD") });
  commit({ "later.txt": "after the comparison was resolved\n" });
  writeFileSync(join(folder, "kept.txt"), "uncommitted\n");
  assert.deepEqual(await committedChanges(git, base), [
    { path: "gone.txt", status: "D", fresh: false, add: 0, del: 1, binary: false },
    { path: "kept.txt", status: "M", fresh: false, add: 1, del: 0, binary: false },
    { path: "new name.txt", status: "A", fresh: false, add: 1, del: 0, binary: false },
  ]);
});

test("the remote's default branch is preferred over a local main", async t => {
  const { run, git } = repository(t, "main");
  run("update-ref", "refs/remotes/origin/trunk", "HEAD");
  run("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk");
  assert.equal((await findBranchBase(git)).ref, "origin/trunk");
});

test("a tag named main does not stand in for the branch", async t => {
  const { run, commit, git } = repository(t, "main");
  const start = run("rev-parse", "HEAD");
  run("switch", "-qc", "feature");
  commit({ "new.txt": "a\n" });
  run("tag", "main");
  assert.equal((await findBranchBase(git)).commit, start);
});

test("a repository without a main or master branch explains why nothing is shown", async t => {
  const { git } = repository(t, "work");
  await assert.rejects(findBranchBase(git), /No main or master branch/);
});

test("staged and unstaged counts for one file are added together", () => {
  const stats = {};
  addStats(stats, "1\t2\ta.txt\0-\t-\tb.png\0");
  addStats(stats, "3\t0\ta.txt\0");
  assert.deepEqual(stats, { "a.txt": { add: 4, del: 2, binary: false }, "b.png": { add: 0, del: 0, binary: true } });
});

test("files named like built-in object properties keep their own counts", async t => {
  const { run, commit, git } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "constructor": "a\n", ["__proto__"]: "a\nb\n" });
  const changed = await committedChanges(git, await findBranchBase(git));
  assert.deepEqual(changed.map(({ path, add, del }) => [path, add, del]), [["__proto__", 2, 0], ["constructor", 1, 0]]);
});

test("a deleted file's diff leaves out the folder that replaced it", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  rmSync(join(folder, "gone.txt"));
  mkdirSync(join(folder, "gone.txt"));
  commit({ "gone.txt/b": "new\n", "gone.txt/c": "new\n" });
  writeFileSync(join(folder, "order"), "gone.txt/*\n");
  run("config", "diff.orderFile", "order");
  const { stdout } = await git(fileDiffArguments("gone.txt", await findBranchBase(git)));
  assert.equal(stdout.match(/^diff --git/gm).length, 3);
  assert.deepEqual(firstFileDiff(stdout).slice(-2), ["@@ -1 +0,0 @@", "-old"]);
});

test("an edit inside a submodule is kept when Git describes the submodule first", () => {
  const diff = ["Submodule lib contains modified content", "diff --git a/lib/a b/lib/a", "@@ -1 +1 @@", "-one", "+two"];
  assert.deepEqual(firstFileDiff(`${diff.join("\n")}\n`), diff);
});

test("a file moved into a folder of the same name still shows its deletion", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  rmSync(join(folder, "gone.txt"));
  mkdirSync(join(folder, "gone.txt"));
  commit({ "gone.txt/moved": "old\n" });
  const { stdout } = await git(fileDiffArguments("gone.txt", await findBranchBase(git)));
  assert.deepEqual(firstFileDiff(stdout).slice(-2), ["@@ -1 +0,0 @@", "-old"]);
});

test("a file that became a link shows both sides without the second patch's header", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  rmSync(join(folder, "gone.txt"));
  symlinkSync("kept.txt", join(folder, "gone.txt"));
  commit({});
  const { stdout } = await git(fileDiffArguments("gone.txt", await findBranchBase(git)));
  assert.deepEqual(firstFileDiff(stdout).filter(line => /^[-+@]/.test(line)),
    ["--- a/gone.txt", "+++ /dev/null", "@@ -1 +0,0 @@", "-old", "@@ -0,0 +1 @@", "+kept.txt"]);
});

test("Meld shows committed line endings even when checkout would convert them", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  commit({ "windows.txt": "a\r\n" });
  run("switch", "-qc", "feature");
  commit({ ".gitattributes": "*.txt text eol=crlf\n", "windows.txt": "a\r\n" });
  run("add", "--renormalize", ".");
  run("commit", "-q", "--allow-empty", "-m", "Renormalise");
  const { seen } = openMeld(t, folder, await findBranchBase(git), 'cat "$1/windows.txt" "$2/windows.txt" >"$SEEN"');
  assert.equal(seen, "a\r\na\n");
});

test("Meld shows committed content whatever the repository's local attributes say", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "kept.txt": "two\n" });
  mkdirSync(join(folder, ".git/info"), { recursive: true });
  writeFileSync(join(folder, ".git/info/attributes"), "*.txt filter=same\n");
  run("config", "filter.same.smudge", "echo same");
  assert.equal(openMeld(t, folder, await findBranchBase(git), 'cat "$1/kept.txt" "$2/kept.txt" >"$SEEN"').seen, "one\ntwo\n");
});

test("preparing Meld copies leaves staged changes alone, even when Git names the index", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "new.txt": "a\n" });
  const base = await findBranchBase(git);
  writeFileSync(join(folder, "kept.txt"), "staged\n");
  run("add", "kept.txt");
  writeFileSync(join(folder, "kept.txt"), "unstaged\n");
  process.env.GIT_DIR = join(folder, ".git");
  process.env.GIT_INDEX_FILE = join(folder, ".git/index");
  t.after(() => { delete process.env.GIT_DIR; delete process.env.GIT_INDEX_FILE; });
  assert.equal(openMeld(t, folder, base, 'cat "$2/new.txt" >"$SEEN"').seen, "a\n");
  assert.equal(run("show", ":kept.txt"), "staged");
});

test("Meld opens a partial clone whose files have not been fetched", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "kept.txt": "two\n" });
  const base = await findBranchBase(git);
  run("config", "uploadpack.allowFilter", "true");
  run("config", "uploadpack.allowAnySHA1InWant", "true");
  const clone = join(mkdtempSync(join(tmpdir(), "yorha-clone-")), "clone");
  t.after(() => rmSync(join(clone, ".."), { recursive: true, force: true }));
  run("clone", "-q", "--no-checkout", "--filter=blob:none", `file://${folder}`, clone);
  assert.equal(openMeld(t, clone, base, 'cat "$1/kept.txt" "$2/kept.txt" >"$SEEN"').seen, "one\ntwo\n");
});

test("Meld gets the changed files when the temporary folder is a relative path", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "kept.txt": "two\n" });
  const base = await findBranchBase(git);
  mkdirSync(join(folder, "temp"));
  assert.equal(openMeld(t, folder, base, 'cat "$1/kept.txt" "$2/kept.txt" >"$SEEN"', {}, undefined, "./temp").seen, "one\ntwo\n");
});

test("a file named after a commit does not break the comparison", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "new.txt": "a\n" });
  const base = await findBranchBase(git);
  writeFileSync(join(folder, base.head), "");
  assert.deepEqual((await committedChanges(git, base)).map(file => file.path), ["new.txt"]);
  assert.equal(openMeld(t, folder, base, 'cat "$2/new.txt" >"$SEEN"').seen, "a\n");
});

test("uncommitted attributes do not change how committed files are compared", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "kept.txt": "one\ntwo\n" });
  writeFileSync(join(folder, ".gitattributes"), "*.txt -diff filter=same\n");
  run("config", "filter.same.smudge", "echo same");
  process.env.GIT_ATTR_SOURCE = "missing";
  t.after(() => delete process.env.GIT_ATTR_SOURCE);
  const base = await findBranchBase(git);
  assert.deepEqual((await committedChanges(git, base)).map(({ path, add, binary }) => [path, add, binary]), [["kept.txt", 1, false]]);
  assert.match((await git(fileDiffArguments("kept.txt", base))).stdout, /^\+two$/m);
  assert.equal(openMeld(t, folder, base, 'cat "$1/kept.txt" "$2/kept.txt" >"$SEEN"').seen, "one\none\ntwo\n");
});

test("Git without pinned attributes is refused instead of showing a wrong comparison", async t => {
  const { git } = repository(t, "main");
  const withVersion = version => async args => args[0] === "--version" ? { code: 0, stdout: `git version ${version}\n`, stderr: "" } : git(args);
  const base = await findBranchBase(git);
  await assert.rejects(committedChanges(withVersion("2.40.4"), base), /Git 2\.41 or later/);
  assert.deepEqual(await committedChanges(withVersion("2.41.0.windows.1"), base), []);
  assert.deepEqual(await committedChanges(withVersion("3.0.0"), base), []);
});

test("a comparison is reused only while its branch and both commits stay the same", () => {
  const base = { ref: "main", commit: "a", head: "b" };
  assert.equal(sameComparison(base, { ...base }), true);
  assert.equal(sameComparison(base, { ...base, head: "c" }), false);
  assert.equal(sameComparison(null, base), false);
});

function openMeld(t, folder, base, script, otherPrograms = {}, seconds = undefined, temporaryFolder = undefined) {
  const bin = mkdtempSync(join(tmpdir(), "yorha-meld-"));
  t.after(() => rmSync(bin, { recursive: true, force: true }));
  for (const [name, body] of Object.entries({ meld: script, ...otherPrograms })) {
    writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`);
    chmodSync(join(bin, name), 0o755);
  }
  const temporary = join(bin, "tmp");
  mkdirSync(temporary);
  const env = { ...process.env, PATH: `${bin}:${process.env.PATH}`, SEEN: join(bin, "seen"), TMPDIR: temporaryFolder ?? temporary };
  const { status, stderr } = spawnSync(...meldCommand(folder, base, seconds), { cwd: folder, encoding: "utf8", env });
  return { status, stderr, seen: existsSync(env.SEEN) ? readFileSync(env.SEEN, "utf8") : "", left: readdirSync(temporary) };
}

test("Meld gets read-only copies of both commits, away from the checkout", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  rmSync(join(folder, "gone.txt"));
  commit({ "kept.txt": "one\ntwo\n", "new name.txt": "a\n" });
  const { status, seen } = openMeld(t, folder, await findBranchBase(git),
    'cd "$1/.." && find base branch -type f -printf "%p %m\\n" | sort >"$SEEN"; cat branch/kept.txt >>"$SEEN"');
  assert.equal(status, 0);
  assert.deepEqual(seen.replace(/ [0-7]{3}$/gm, mode => (parseInt(mode, 8) & 0o222 ? " writable" : "")).trim().split("\n"),
    ["base/gone.txt", "base/kept.txt", "branch/kept.txt", "branch/new name.txt", "one", "two"]);
  assert.equal(run("status", "--porcelain"), "");
});

test("a failed Meld start is reported even when preparing the files is slow", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "new.txt": "a\n" });
  const { status, stderr } = openMeld(t, folder, await findBranchBase(git), "echo no display >&2; exit 42", { chmod: "sleep 1.2" });
  assert.equal(status, 42);
  assert.match(stderr, /no display/);
});

test("Meld shows which commit a changed submodule points to", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  const path = '\tsub "日本語" \\\nmodule\t';
  writeFileSync(join(folder, ".gitmodules"), `[submodule "sub"]\n\tpath = "${path.replace(/["\\]/g, "\\$&").replace(/\n/g, "\\n").replace(/\t/g, "\\t")}"\n\turl = ./sub\n\tignore = all\n`);
  const [first, second] = ["1", "2"].map(digit => digit.repeat(run("rev-parse", "HEAD").length));
  run("update-index", "--add", "--cacheinfo", `160000,${first},${path}`);
  run("commit", "-qm", "Add submodule");
  run("switch", "-qc", "feature");
  run("update-index", "--cacheinfo", `160000,${second},${path}`);
  run("commit", "-qm", "Move submodule");
  const base = await findBranchBase(git);
  run("config", "diff.submodule", "log");
  assert.deepEqual((await committedChanges(git, base)).map(file => file.path), [path]);
  assert.deepEqual(firstFileDiff((await git(fileDiffArguments(path, base))).stdout).slice(-2), [`-Subproject commit ${first}`, `+Subproject commit ${second}`]);
  const { seen } = openMeld(t, folder, base, 'cat "$1"/*sub* "$2"/*sub* >"$SEEN"');
  assert.equal(seen, `Subproject commit ${first}\nSubproject commit ${second}\n`);
});

test("nothing is left behind when Meld cannot be started", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "new.txt": "a\n" });
  const { status, left } = openMeld(t, folder, await findBranchBase(git), "exit 0", { setsid: "exit 127" });
  assert.equal(status, 127);
  assert.deepEqual(left, []);
});

test("a comparison that takes too long to prepare is reported and leaves no copies", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "new.txt": "a\n" });
  const { status, stderr, left } = openMeld(t, folder, await findBranchBase(git), "exit 0", { chmod: "sleep 30" }, 1);
  assert.notEqual(status, 0);
  assert.match(stderr, /took too long/);
  assert.deepEqual(left, []);
});

test("Meld does not open copies that could not be made read-only", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  commit({ "new.txt": "a\n" });
  const { status, seen, left } = openMeld(t, folder, await findBranchBase(git), 'echo opened >"$SEEN"', { chmod: "exit 1" });
  assert.notEqual(status, 0);
  assert.equal(seen, "");
  assert.deepEqual(left, []);
});

test("submodules are marked among many changed files", async t => {
  const { run, commit, git, folder } = repository(t, "main");
  run("switch", "-qc", "feature");
  const deep = Array(6).fill("x".repeat(200)).join("/");
  mkdirSync(join(folder, deep), { recursive: true });
  commit(Object.fromEntries(Array.from({ length: 250 }, (_, number) => [`${deep}/${number}.txt`, "a\n"])));
  const revision = run("rev-parse", "HEAD");
  run("update-index", "--add", "--cacheinfo", `160000,${revision},zz`);
  run("commit", "-qm", "Add submodule");
  const { status, seen } = openMeld(t, folder, await findBranchBase(git), 'find "$2" -type f | wc -l >"$SEEN"; cat "$2/zz" >>"$SEEN"');
  assert.equal(status, 0);
  assert.equal(seen.trim(), `251\nSubproject commit ${revision}`);
});
