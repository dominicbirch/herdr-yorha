import assert from "node:assert/strict";
import test from "node:test";
import { terminalTree } from "../mods/yorha-side/hierarchy.js";

const live = (address, parent = null, extra = {}) => ({ address, parent, state: "live", ...extra });
const outline = rows => rows.map(({ depth, tab, child }) => [depth, tab?.id ?? child.address]);
const tree = (tabs, panes, terminals) => outline(terminalTree(panes, terminals).rowsFor(tabs));

test("terminals started without a tab sit under the tab that started them", () => {
  const terminals = [live("t1"), live("t2", "t1"), live("t3", "t2"), live("t4", "t1", { state: "finished" })];
  assert.deepEqual(tree([{ id: "lead" }, { id: "other" }], [{ terminal: "t1", tab: "lead" }], terminals),
    [[0, "lead"], [1, "t2"], [2, "t3"], [0, "other"]]);
});

test("a child's own tab moves under its parent's tab, even through a hidden terminal", () => {
  const terminals = [live("t1"), live("t2", "t1"), live("t3", "t2")];
  const panes = [{ terminal: "t3", tab: "child" }, { terminal: "t1", tab: "lead" }];
  assert.deepEqual(tree([{ id: "child" }, { id: "lead" }], panes, terminals),
    [[0, "lead"], [1, "t2"], [2, "child"]]);
});

test("a child stays in its own space when its parent is elsewhere", () => {
  const terminals = [live("t1"), live("t2", "t1")];
  const panes = [{ terminal: "t1", tab: "elsewhere" }, { terminal: "t2", tab: "here" }];
  assert.deepEqual(tree([{ id: "here" }], panes, terminals), [[0, "here"]]);
  assert.deepEqual(tree([{ id: "elsewhere" }], panes, terminals), [[0, "elsewhere"]]);
});

test("a split tab with children of two tabs stays at the top level", () => {
  const terminals = [live("a"), live("b"), live("fromA", "a"), live("fromB", "b")];
  const panes = [{ terminal: "a", tab: "A" }, { terminal: "b", tab: "B" }, { terminal: "fromA", tab: "mixed" }, { terminal: "fromB", tab: "mixed" }];
  assert.deepEqual(tree([{ id: "A" }, { id: "B" }, { id: "mixed" }], panes, terminals), [[0, "A"], [0, "B"], [0, "mixed"]]);
});

test("split children are listed under their shared tab", () => {
  const terminals = [live("chat"), live("codex", "chat"), live("claude", "chat"), live("helper", "codex")];
  const panes = ["codex", "claude", "chat"].map(terminal => ({ terminal, tab: "pair" }));
  assert.deepEqual(tree([{ id: "pair" }], panes, terminals), [[0, "pair"], [1, "codex"], [2, "helper"], [1, "claude"]]);
});

test("connecting lines continue past a child's own helpers to its next sibling", () => {
  const terminals = [live("chat"), live("codex", "chat"), live("claude", "chat"), live("helper", "codex"), live("last", "claude")];
  const { rowsFor } = terminalTree([{ terminal: "chat", tab: "pair" }], terminals);
  assert.deepEqual(rowsFor([{ id: "pair" }, { id: "solo" }]).map(({ lines }) => lines), [[], ["├"], ["│", "└"], ["└"], ["", "└"], []]);
});

test("a live helper stays visible when the one that started it has finished", () => {
  const terminals = [live("chat"), { ...live("done", "chat"), state: "finished" }, live("survivor", "done"), live("helper", "survivor")];
  const panes = ["chat", "survivor"].map(terminal => ({ terminal, tab: "pair" }));
  assert.deepEqual(tree([{ id: "pair" }], panes, terminals), [[0, "pair"], [1, "survivor"], [2, "helper"]]);
});

test("a tab is represented by the terminal that started the others", () => {
  const terminals = [live("chat"), live("codex", "chat"), live("other")];
  const panes = [{ terminal: "codex", tab: "pair" }, { terminal: "chat", tab: "pair" }, { terminal: "other", tab: "solo" }, { terminal: null, tab: "mod" }];
  assert.deepEqual(terminalTree(panes, terminals).leadPanes.map(p => p.terminal), ["chat", "other", null]);
});

test("mod panes and terminals on other machines are not mistaken for each other", () => {
  const terminals = [live("t1"), live("box/t1"), live("box/t2", "box/t1")];
  const panes = [{ terminal: null, tab: "mod" }, { terminal: "t1", tab: "local" }];
  assert.deepEqual(tree([{ id: "mod" }, { id: "local" }], panes, terminals), [[0, "mod"], [0, "local"]]);
});
