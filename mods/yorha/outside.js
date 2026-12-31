const refused = body => ({ title: "Page not opened", body, level: "warning" });

export async function openOutside({ exec, home, spaces, pane, inNewWindow }) {
  const isRemote = spaces.find(space => space.id === pane?.space)?.machine;
  if (!pane?.terminal || isRemote) return refused("Click a browser page on this computer first, then try again.");
  try {
    const { code, stdout, stderr } = await exec("/usr/bin/env", [
      "HC_TERMINAL_ID=" + pane.terminal, "/usr/bin/python3", "-I", home + "/yorha-tools/yorha.py",
      "outside", ...(inNewWindow ? ["--window"] : []),
    ]);
    if (code) return refused(stderr.trim());
    if (stdout) return { title: "Page opened", body: stdout.trim() };
  } catch {
    return refused("Could not run yorha outside.");
  }
}
