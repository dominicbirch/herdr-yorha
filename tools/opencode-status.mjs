export const terminalStatus = async () => {
  const busy = new Set();
  const pending = new Set();
  function report(state) {
    if (process.stderr.isTTY) process.stderr.write(`\x1b]7501;state=${state}:app=opencode\x1b\\`);
  }
  report("idle");
  return {
    event({ event: { type, properties } }) {
      if (type === "session.status") {
        if (properties.status.type === "idle") busy.delete(properties.sessionID);
        else busy.add(properties.sessionID);
      } else if (type === "permission.asked" || type === "question.asked") {
        pending.add(properties.id);
      } else if (["permission.replied", "question.replied", "question.rejected"].includes(type)) {
        pending.delete(properties.requestID);
      } else return;
      report(pending.size ? "blocked" : busy.size ? "working" : "done");
    },
  };
};
