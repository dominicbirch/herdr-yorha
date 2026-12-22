import assert from "node:assert/strict";
import test from "node:test";
import { companionTabIds, tabLeads } from "../mods/yorha-side/companion-tabs.js";

test("uses each companion pane's current tab after moves, splits, and closure", () => {
  const argv = ["/usr/bin/python3", "-I", "/profile/yorha-tools/yorha.py", "companion", "--pet"];
  const terminals = [{ address: "a", argv }, { address: "b", argv },
    { address: "c", argv: [...argv.slice(0, 3), "cleanup"] }];
  const panes = [{ terminal: "a", tab: "one" }, { terminal: "b", tab: "one" },
    { terminal: "c", tab: "unrelated" }];
  assert.deepEqual([...companionTabIds(terminals, panes)], ["one"]);
  panes[1].tab = "renamed-and-moved";
  assert.deepEqual([...companionTabIds(terminals, panes.slice(1))], ["renamed-and-moved"]);
});

test("ordinary tabs keep their pane and split tabs prefer their agent", () => {
  const shell = { tab: "shell" };
  const coding = { tab: "pair", program: { agent: true } };
  const leads = tabLeads([shell, { tab: "pair" }, coding, { tab: "pair" }]);
  assert.equal(leads.get("shell"), shell);
  assert.equal(leads.get("pair"), coding);
});
