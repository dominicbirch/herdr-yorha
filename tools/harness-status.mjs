function report(app, state) {
  if (process.stderr.isTTY) process.stderr.write(`\x1b]7501;state=${state}:app=${app}\x1b\\`);
}

export default function piStatus(pi) {
  pi.on("session_start", () => report("pi", "idle"));
  pi.on("agent_start", () => report("pi", "working"));
  pi.on("agent_end", () => report("pi", "done"));
}
