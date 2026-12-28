import test from "node:test";
import assert from "node:assert/strict";
import { agentFamilies } from "../mods/yorha/families.js";

const agent = (address, status = "working", seq = 0) => ({ address, status, seq });
const outline = families => families.map(({ agent, children }) => children.length ? [agent.address, outline(children)] : agent.address);

test("agents sit under the one that started them, however deep, in the order they started", () => {
  const terminals = [{ address: "chat" }, { address: "codex", parent: "chat" }, { address: "claude", parent: "chat" }, { address: "helper", parent: "codex" }];
  const agents = [agent("helper"), agent("claude"), agent("codex"), agent("chat"), agent("other", "idle")];
  assert.deepEqual(outline(agentFamilies(agents, terminals)), [["chat", [["codex", ["helper"]], "claude"]], "other"]);
});

test("a family sorts by its most urgent member", () => {
  const terminals = [{ address: "alone" }, { address: "chat" }, { address: "codex", parent: "chat" }];
  const agents = [agent("alone", "working", 9), agent("chat", "idle"), agent("codex", "blocked")];
  assert.deepEqual(outline(agentFamilies(agents, terminals)), [["chat", ["codex"]], "alone"]);
});

test("agents of equal urgency keep the most recent first", () => {
  assert.deepEqual(outline(agentFamilies([agent("old", "idle", 1), agent("new", "idle", 2)], [])), ["new", "old"]);
});

test("an agent whose parent is not listed joins the nearest listed ancestor or stands alone", () => {
  const terminals = [{ address: "lead" }, { address: "shell", parent: "lead" }, { address: "child", parent: "shell" }, { address: "orphan", parent: "gone" }];
  assert.deepEqual(outline(agentFamilies([agent("lead"), agent("child"), agent("orphan")], terminals)), [["lead", ["child"]], "orphan"]);
});
