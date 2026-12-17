import { createServer, connect } from "node:net";
import { spawn } from "node:child_process";

const bridge = createServer(client => {
  const upstream = connect("/model/model.sock");
  upstream.on("error", () => client.destroy());
  client.on("error", () => upstream.destroy());
  client.on("close", () => upstream.destroy());
  client.pipe(upstream).pipe(client);
});
bridge.listen(8701, "127.0.0.1", () => {
  const agent = spawn("/pi/node_modules/.bin/pi", process.argv.slice(2), { stdio: "inherit" });
  agent.on("exit", code => process.exit(code ?? 1));
});
