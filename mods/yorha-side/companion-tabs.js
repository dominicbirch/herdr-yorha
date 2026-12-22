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

export function tabLeads(panes) {
  const leads = new Map();
  for (const pane of panes) {
    const lead = leads.get(pane.tab);
    if (!lead || (!lead.program?.agent && pane.program?.agent)) leads.set(pane.tab, pane);
  }
  return leads;
}
