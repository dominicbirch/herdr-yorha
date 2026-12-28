import assert from "node:assert/strict";
import test from "node:test";
import { choices, destination, localTab, startup } from "../mods/yorha/tasks.js";
import { localHarnesses, menuAgents } from "../mods/yorha/harnesses.js";

test("per-machine start folder only reuses matching local spaces", () => {
  const remote = { id: "other", machine: "remote", folder: "/laptop" };
  const here = { id: "here", machine: "", folder: "/laptop" };
  assert.equal(startup([here], null), undefined);
  assert.equal(startup([{ ...here, active: true }], "/laptop"), undefined);
  assert.deepEqual(startup([remote, here], "/laptop"), ["space.select", { id: "here" }]);
  assert.deepEqual(startup([remote], "/laptop"), ["space.new", { machine: "", folder: "/laptop" }]);
});

test("remote launcher only forwards a local terminal ID to phone instructions", () => {
  assert.deepEqual(choices("remote", "t1f").map(c => c.tool), [
    ["remote", "phone", "t1f"], ["remote", "enable"], ["remote", "pair"],
    ["remote", "disable"], ["remote", "claude"],
  ]);
  assert.deepEqual(choices("remote", "machine/t3")[0].tool, ["remote", "phone"]);
});

test("offline delegation keeps tool commands separate from normal agent sessions", () => {
  assert.deepEqual(choices("local").map(r => r.tool), [
    ["chat", "qwen"], ["chat", "kimi"], ["pi", "qwen"], ["pi", "kimi"], ["pi", "--context", "32768", "qwen"], ["wan"], ["ltx"],
  ]);
  const subject = "PLAT-10 · handle spaces and $(date)";
  const plans = choices("outline", subject);
  assert.equal(plans.length, 2);
  for (const row of plans) {
    assert.equal(row.tool.length, 3);
    assert.ok(row.tool[2].endsWith(subject));
    assert.equal(row.task, undefined);
  }
});

test("local agent menu replaces missing commands and leaves other machines alone", async () => {
  const installed = { key: "codex", installed: true, run: ["codex"] };
  const known = [installed, { key: "pi", installed: false }, { key: "opencode", installed: false }];
  const available = await localHarnesses(async (exe, args) => {
    assert.equal(exe, "/usr/bin/python3");
    assert.deepEqual(args, ["-I", "/my home/yorha-tools/yorha.py", "harnesses"]);
    return { code: 0, stdout: '["pi","opencode","unrecognised"]' };
  }, "/my home");
  const rows = menuAgents(known, available, "");
  assert.equal(rows[0], installed);
  assert.deepEqual(rows.slice(1).map(a => a.command), ["yorha.pi", "yorha.opencode"]);
  assert.ok(rows.every(a => a.installed));
  assert.equal(menuAgents(known, available, "ssh"), known);
  assert.equal(menuAgents(known, []), known);
  assert.deepEqual(await localHarnesses(async () => ({code: 1}), "/tmp"), []);
  assert.deepEqual(await localHarnesses(async () => ({code: 0, stdout: "bad data"}), "/tmp"), []);
});

test("local harness shortcuts choose only the selected offline agent and model", () => {
  for (const agent of ["pi", "opencode"]) {
    assert.deepEqual(choices(agent).map(row => row.tool), [[agent, "qwen"], [agent, "kimi"], [agent, "--context", "32768", "qwen"]]);
  }
  const tools = choices("local", "", "", ["pi", "opencode"]).map(row => row.tool);
  assert.deepEqual(tools.slice(0, 7), choices("local").map(row => row.tool));
  assert.deepEqual(tools.slice(7), choices("opencode").map(row => row.tool));
});

const target = {
  url: "https://github.com/dueltech/mono/pull/42", viewer: "me", author: "someone", mode: "approve",
  hint: "Claude", models: ["gpt-6.3-astra", "gpt-6.2-sol"],
};

test("offer both providers and pass the live GitHub verdict to the skill", () => {
  for (const mode of ["approve", "comment"]) {
    const rows = choices("review", { ...target, mode, author: mode === "comment" ? "me" : "someone" });
    assert.deepEqual(rows.map(r => r.argv[2]), [...target.models, "opus", "fable"]);
    for (const { argv, task } of rows) {
      assert.equal(argv[1], "--model");
      assert.ok(task.startsWith((argv[0] === "claude" ? "/" : "$") + "deep-review:deep-review " + target.url));
      assert.ok(task.includes("formal " + mode + " mode"));
      assert.match(task, /current head/);
      assert.doesNotMatch(task, /self-review/);
    }
  }
  assert.equal(choices("review", { ...target, hint: "Codex" })[0].argv[0], "claude");
});

test("watch stays in this interactive Codex session, with a private option", () => {
  const rows = choices("watch", null, "C123");
  assert.deepEqual(rows.map(r => r.argv), [["codex"], ["codex"]]);
  for (const row of rows) {
    assert.match(row.task, /#review-queue.*C123/);
    assert.match(row.task, /dueltech/);
    assert.match(row.task, /head SHA/);
    assert.match(row.task, /sleep/);
  }
  assert.match(rows[0].task, /report mode/);
  assert.match(rows[1].task, /comment.*approve/);
});

test("delegate, evidence and status changes have distinct boundaries", () => {
  for (const action of ["delegate", "evidence", "statuses"]) {
    const rows = choices(action, "PLAT-123");
    assert.deepEqual(rows.map(r => r.argv), [["codex"], ["claude"]]);
    for (const { task } of rows) {
      if (action === "delegate") assert.match(task, /PLAT-123.*worktree/);
      if (action === "evidence") assert.match(task, /post-release.*read-only/);
      if (action === "statuses") assert.match(task, /approval.*status.*read back/);
    }
  }
  assert.throws(() => choices("delegate", "PLAT-12;echo"));
  assert.throws(() => choices("review", null));
});

test("start in the local Duel space even with no space or a remote one active", () => {
  const row = choices("evidence")[0];
  const remote = { id: "remote", machine: "server", folder: "/duel", active: true };
  for (const spaces of [[], [remote], [{ id: "other", folder: "/other" }]]) {
    const [cmd, args] = destination(spaces, "/duel", row);
    assert.equal(cmd, "space.new");
    assert.equal(args.machine, "");
    assert.equal(args.task, row.task);
    assert.equal(args.folder, "/duel");
  }
  const [cmd, args] = destination([remote, { id: "local", folder: "/duel" }], "/duel", row);
  assert.equal(cmd, "tab.new");
  assert.equal(args.space, "local");
  assert.equal(args.name, row.name);
});

test("an open tab is found by name in any local space, never on another machine", () => {
  const remote = { id: "far", machine: "server", tabs: [{ id: "t1", name: "2B state" }] };
  const other = { id: "a", machine: "", tabs: [{ id: "t2", name: "Browser" }] };
  const here = { id: "b", machine: "", tabs: [{ id: "t3", name: "2B state" }] };
  assert.equal(localTab([remote, other], "2B state"), undefined);
  assert.equal(localTab([remote, other, here], "2B state"), "t3");
});

test("installed 2B is a local option and preserves the existing number keys", async () => {
  const found = await localHarnesses(async () => ({code: 0, stdout: '["pi","opencode","companion"]'}), "/tmp");
  const current = choices("local", "", "", ["pi","opencode"]);
  const rows = choices("local", "", "", found);
  assert.deepEqual(rows.slice(0, current.length), current);
  assert.deepEqual(rows.at(-1).tool, ["companion", "--pet"]);
  assert.equal(menuAgents([], found, "").at(-1).command, "yorha.companion");
  assert.equal(menuAgents([], found, "").at(-1).icon, "mods/yorha/companion.svg");
  assert.deepEqual(menuAgents([], found, "office"), []);
  assert.equal(choices("outline", "private issue", "", found).length, 2);
});

test("reasoning applies to Qwen4 and 2B only, without moving other launchers", () => {
  const modes = ["opencode", "companion"];
  const normal = choices("local", "", "", modes);
  const slower = choices("local", "", "", modes, "high");
  assert.deepEqual(slower.map(row => row.label), normal.map(row => row.label));
  for (const [i, {tool}] of normal.entries()) {
    const [action, ...args] = tool;
    const expected = args.includes("qwen") || action === "companion"
      ? [action, "--reasoning", "high", ...args] : tool;
    assert.deepEqual(slower[i].tool, expected);
  }
  assert.deepEqual(choices("pi", "", "", [], "low")[2].tool,
    ["pi", "--reasoning", "low", "--context", "32768", "qwen"]);
  assert.deepEqual(choices("outline", "qwen", "", [], "high")[1].tool[1], "kimi");
});

test("the new assistant has its own key beyond the first nine rows", async () => {
  const { choiceKey } = await import("../mods/yorha/tasks.js");
  const rows = choices("local", "", "", ["pi", "opencode", "companion"]);
  assert.deepEqual(rows.map(choiceKey), ["1","2","3","4","5","6","7","8","9","0","b"]);
  assert.equal(rows.find((row, index) => choiceKey(row, index) === "b").tool[0], "companion");
});
