import assert from "node:assert/strict";
import test from "node:test";
import piStatus from "../tools/harness-status.mjs";
import { terminalStatus } from "../tools/opencode-status.mjs";

test("harnesses report turn state and outstanding approvals to the terminal", async t => {
  t.mock.getter(process, "stderr", () => output);
  const reports = [];
  const output = { isTTY: true, write: value => reports.push(value) };
  const hooks = new Map();
  piStatus({ on: (event, fn) => hooks.set(event, fn) });
  for (const event of ["session_start", "agent_start", "agent_end"]) hooks.get(event)();
  const plugin = await terminalStatus();
  const send = (type, properties) => plugin.event({ event: { type, properties } });
  send("session.status", { sessionID: "main", status: { type: "busy" } });
  send("permission.asked", { id: "read" });
  send("session.status", { sessionID: "main", status: { type: "idle" } });
  send("permission.replied", { requestID: "read" });
  output.isTTY = false;
  hooks.get("agent_start")();
  assert.deepEqual(reports, [["pi", "idle"], ["pi", "working"], ["pi", "done"],
    ["opencode", "idle"], ["opencode", "working"], ["opencode", "blocked"],
    ["opencode", "blocked"], ["opencode", "done"]].map(([app, state]) =>
    `\x1b]7501;state=${state}:app=${app}\x1b\\`));
});
