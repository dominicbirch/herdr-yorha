const names = { pi: "Pi", opencode: "Evil OpenCode" };

export async function localHarnesses(exec, home) {
  try {
    const result = await exec("/usr/bin/python3", ["-I", home + "/yorha-tools/yorha.py", "harnesses"], { timeout: 3000 });
    if (result.code === 0) {
      const found = JSON.parse(result.stdout);
      return Object.keys(names).filter(key => found.includes(key));
    }
  } catch {}
  return [];
}

export function menuAgents(agents, available, remote) {
  if (remote || !available.length) return agents;
  const standalone = agents.filter(a => a.installed || !available.includes(a.key));
  return [...standalone, ...available.map(key => ({
    key: "local-" + key, name: names[key] + " · local", icon: "icons/" + key + ".svg",
    installed: true, tint: true, command: "yorha." + key,
  }))];
}
