export function companionTabIds(terminals, panes) {
  const companions = new Set();
  for (const { address, argv } of terminals) {
    if (!Array.isArray(argv)) continue;
    const [program, flag, script, command] = argv;
    if ((program === "/usr/bin/python3" && flag === "-I" &&
         script?.endsWith("/yorha-tools/yorha.py") && command === "companion") ||
        ((program === "yorha" || program?.endsWith("/yorha")) && flag === "companion")) {
      companions.add(address);
    }
  }
  return new Set(panes.filter(pane => companions.has(pane.terminal)).map(pane => pane.tab));
}
