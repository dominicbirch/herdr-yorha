import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { openOutside } from "../mods/yorha/outside.js";

const here = { id: "s1", machine: null };
const pane = { space: "s1", tab: "tb1", terminal: "t2" };
const answer = (result, calls = []) => async (...call) => {
  calls.push(call);
  return { code: 0, stdout: "", stderr: "", ...result };
};

test("the page of the focused pane opens in the default browser or in a new window", async () => {
  for (const [inNewWindow, flags] of [[false, []], [true, ["--window"]]]) {
    const calls = [];
    const notice = await openOutside({ exec: answer({}, calls), home: "/my home", spaces: [here], pane, inNewWindow });
    assert.equal(notice, undefined);
    assert.deepEqual(calls, [["/usr/bin/env", ["HC_TERMINAL_ID=t2", "/usr/bin/python3", "-I",
      "/my home/yorha-tools/yorha.py", "outside", ...flags]]]);
  }
});

test("a pane without a local terminal opens nothing and says what to do", async () => {
  const calls = [];
  const laptop = { id: "s2", machine: "laptop" };
  for (const focused of [null, { ...pane, terminal: null }, { ...pane, space: "s2", terminal: "laptop/t2" }]) {
    const notice = await openOutside({ exec: answer({}, calls), home: "/h", spaces: [here, laptop], pane: focused });
    assert.match(notice.body, /Click a browser page on this computer/);
    assert.equal(notice.level, "warning");
  }
  assert.deepEqual(calls, []);
});

test("what the command says is shown, and a failure to start it is named", async () => {
  const open = exec => openOutside({ exec, home: "/h", spaces: [here], pane, inNewWindow: true });
  assert.deepEqual(await open(answer({ stdout: "Opened it normally.\n" })), { title: "Page opened", body: "Opened it normally." });
  assert.deepEqual(await open(answer({ code: 1, stderr: "No browser in this Herdr tab.\n" })),
    { title: "Page not opened", body: "No browser in this Herdr tab.", level: "warning" });
  assert.equal((await open(async () => { throw new Error("private address"); })).body, "Could not run yorha outside.");
});

test("the command palette offers both ways", async () => {
  const { palette } = JSON.parse(await readFile(new URL("../mods/yorha/mod.json", import.meta.url), "utf8"));
  const command = title => palette.find(entry => entry.title === title)?.command;
  assert.equal(command("Open page in default browser"), "yorha.outside");
  assert.equal(command("Open page in a new window"), "yorha.newwindow");
});
