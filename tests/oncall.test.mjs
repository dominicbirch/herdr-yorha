import test from "node:test";
import assert from "node:assert/strict";
import { onCallTask, pageId } from "../mods/yorha/oncall.js";

test("only a normalised identifier reaches an investigation", () => {
  const id = "00000000-1111-2222-3333-000000000000";
  assert.equal(pageId("#57"), "57");
  assert.equal(pageId(" https://app.datadoghq.eu/on-call/pages/" + id + "?source=alert "), id);
  assert.equal(pageId(""), "");
  for (const bad of ["x", "57\nacknowledge", "https://example.org/on-call/pages/56", "57;echo"]) {
    assert.throws(() => onCallTask("incident", "codex", bad));
  }
  assert.match(onCallTask("incident", "claude", "").task, /Ask me if ambiguous/);
});

for (const provider of ["codex", "claude"]) {
  test(provider + " launches bounded ops-watch investigations and a separate watcher", () => {
    const health = onCallTask("health", provider);
    const telemetry = onCallTask("telemetry", provider);
    const page = onCallTask("incident", provider, "23");
    for (const job of [health, telemetry, page]) {
      assert.deepEqual(job.argv, [provider]);
      assert.ok(job.task.includes(provider === "codex" ? "$ops-watch:ops-watch" : "ops-watch:ops-watch"));
      assert.match(job.task, /--read-only --no-agent/);
      assert.match(job.task, /No acknowledgements/);
    }
    assert.match(health.task, /--once/);
    assert.match(telemetry.task, /one hour/);
    assert.match(telemetry.task, /deployed revision/);
    assert.match(telemetry.task, /regression test/);
    assert.match(page.task, /page 23\./);
    const watch = onCallTask("pages", provider, "", "/temp home");
    assert.deepEqual(watch.argv, ["/usr/bin/python3", "-I", "/temp home/yorha-tools/oncall.py", provider]);
    assert.equal(watch.task, undefined);
  });
}
