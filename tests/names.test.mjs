import test from "node:test";
import assert from "node:assert/strict";
import { agentLabel, nameChanges, nameSnapshot, tabLabel } from "../mods/yorha/names.js";

const session = { tab: "a", pane: "p", app: "codex", title: "Live" };
const named = { id: "a", named: true, name: "Chosen", panes: 1 };

function snapshot(tabName, paneName = "", options = {}) {
  const tab = { ...named, name: tabName, panes: options.paired ? 2 : 1 };
  const agents = [{ ...session, ...options.agent }];
  if (options.paired) agents.push({ ...session, pane: "q" });
  return nameSnapshot([{ tabs: [tab], machine: options.machine }],
    [{ tab: "a", pane: "p", name: paneName, terminal: options.terminal || "t1" }], agents, options.terminals || []);
}

test("explicit titles win over live status and launch defaults", () => {
  assert.equal(tabLabel({ ...named, named: false }), "");
  assert.equal(agentLabel(session, { ...named, name: "Codex" }), "Live");
  assert.equal(agentLabel(session, named), "Chosen");
  assert.equal(agentLabel(session, named, true), "Live");
  assert.equal(agentLabel({ ...session, pane_name: "Pane" }, named, true), "Pane");
});

test("startup, status changes, provider changes, replacement terminals and remote hosts do not rename sessions", () => {
  const original = snapshot("Old");
  assert.deepEqual(nameChanges(undefined, original), []);
  for (const next of [
    snapshot("Old", "", { agent: { title: "New" } }),
    snapshot("New", "", { agent: { app: "claude-code" } }),
    snapshot("New", "", { terminal: "t2" }),
    snapshot("New", "", { machine: "other" }),
    snapshot(""),
  ]) assert.deepEqual(nameChanges(original, next), []);
});

test("single tab changes supersede a previous pane label", () => {
  const changes = nameChanges(snapshot("Old", "Before"), snapshot("New", "Before"));
  assert.deepEqual(changes, [
    { command: "pane.rename", args: { pane: "p", name: "" } },
    { provider: "codex", name: "New", terminal: "t1", tab: "a", pane: "p" },
  ]);
  assert.deepEqual(nameChanges(snapshot("New", "Before"), snapshot("New")), []);
});

test("a single terminal rename updates the actual tab without echoing another session write", () => {
  const renamed = snapshot("Before", "Chosen");
  assert.deepEqual(nameChanges(snapshot("Before"), renamed), [
    { command: "tab.rename", args: { id: "a", name: "Chosen" } },
    { provider: "codex", name: "Chosen", terminal: "t1", tab: "a", pane: "p" },
  ]);
  assert.deepEqual(nameChanges(renamed, snapshot("Chosen", "Chosen")), []);
});

test("a shared tab groups sessions without overwriting either individual title", () => {
  const paired = { paired: true, agent: { app: "claude-code" } };
  const before = snapshot("Old", "", paired);
  assert.deepEqual(nameChanges(before, snapshot("New", "", paired)), []);
  assert.deepEqual(nameChanges(before, snapshot("Old", "Review", paired)),
    [{ provider: "claude-code", name: "Review", terminal: "t1", tab: "a", pane: "p" }]);
});

test("renaming a Pair chat agent stays in the desktop", () => {
  const paired = { paired: true, terminals: [{ address: "t1", argv: ["/usr/bin/python3", "-I", "/tools/pair_chat.py", "term"] }, { address: "t2" }] };
  assert.deepEqual(nameChanges(snapshot("Old", "", paired), snapshot("Old", "Review", paired)), []);
  const mentioned = { terminals: [{ address: "t1", argv: ["codex", "Review tools/pair_chat.py"] }] };
  assert.equal(nameChanges(snapshot("Old", "", mentioned), snapshot("New", "", mentioned)).length, 1);
});
