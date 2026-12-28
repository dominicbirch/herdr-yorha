import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { addStats, committedChanges, findBranchBase } from "../mods/yorha-changes/branch.js";

const identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"];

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
