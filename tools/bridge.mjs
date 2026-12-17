import { createServer, connect } from "node:net";
import { spawn } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";

const openCode = "/usr/bin/evil-opencode";

async function interactiveOpenCode() {
  // The fork's built-in UI worker stalls here. Keep both processes on isolated loopback.
  const url = "http://127.0.0.1:8702";
  const service = spawn(openCode, ["serve", "--hostname", "127.0.0.1", "--port", "8702"],
    { stdio: ["ignore", "ignore", "inherit"] });
  service.once("exit", () => {
    console.error("OpenCode stopped before the terminal closed.");
    process.exit(1);
  });
  for (let attempt = 0; attempt < 80; attempt++) {
    const response = await fetch(url + "/global/health", { signal: AbortSignal.timeout(1000) }).catch(() => null);
    if (response?.ok) return ["attach", url];
    await delay(100);
  }
  throw new Error("Timed out starting the isolated OpenCode terminal.");
}

const bridge = createServer(client => {
  const upstream = connect("/model/model.sock");
  upstream.on("error", () => client.destroy());
  client.on("error", () => upstream.destroy());
  client.on("close", () => upstream.destroy());
  client.pipe(upstream).pipe(client);
});
bridge.listen(8701, "127.0.0.1", async () => {
  const [name, ...args] = process.argv.slice(2);
  const executable = name === "opencode" ? openCode : "/pi/node_modules/.bin/pi";
  const flags = name === "opencode" && !args.length ? await interactiveOpenCode() : args;
  const agent = spawn(executable, flags, { stdio: "inherit" });
  agent.on("exit", code => process.exit(code ?? 1));
});
