function tabFinder(panes, terminals) {
  const parents = new Map(terminals.map(({ address, parent }) => [address, parent]));
  const shown = new Map(panes.filter(pane => pane.terminal).map(pane => [pane.terminal, pane]));
  return {
    paneOf: address => shown.get(address),
    parentTabOf(address) {
      let ancestor = parents.get(address);
      while (ancestor && !shown.has(ancestor)) ancestor = parents.get(ancestor);
      return shown.get(ancestor)?.tab;
    },
  };
}

export function tabLeadPanes(panes, terminals) {
  const { parentTabOf } = tabFinder(panes, terminals);
  return panes.filter(pane => !pane.terminal || parentTabOf(pane.terminal) !== pane.tab);
}

export function tabTree(tabs, panes, terminals) {
  const { paneOf, parentTabOf } = tabFinder(panes, terminals);
  const shownTabs = new Map(tabs.map(tab => [tab.id, tab]));
  const childrenOf = address => terminals.filter(terminal => terminal.parent === address);
  const leads = tabLeadPanes(panes, terminals).filter(pane => pane.terminal);
  const leadsOf = tab => leads.filter(pane => pane.tab === tab.id);
  const startedElsewhere = tab => {
    const own = leadsOf(tab);
    return own.length > 0 && own.every(({ terminal }) => shownTabs.has(parentTabOf(terminal)));
  };

  const rows = [];
  const placed = new Set();
  const placeChildren = (address, tab, depth) => {
    for (const child of childrenOf(address)) {
      const pane = paneOf(child.address);
      if (!pane && child.state !== "live") {
        placeChildren(child.address, tab, depth);
      } else if (!pane || pane.tab === tab.id) {
        rows.push({ depth, child, pane });
        placeChildren(child.address, tab, depth + 1);
      } else if (shownTabs.has(pane.tab) && startedElsewhere(shownTabs.get(pane.tab))) {
        placeTab(shownTabs.get(pane.tab), depth);
      }
    }
  };
  const placeTab = (tab, depth) => {
    if (placed.has(tab.id)) return;
    placed.add(tab.id);
    rows.push({ depth, tab });
    for (const { terminal } of leadsOf(tab)) placeChildren(terminal, tab, depth + 1);
  };
  for (const tab of tabs) if (!startedElsewhere(tab)) placeTab(tab, 0);
  // Two split tabs can each have started the other's terminals.
  for (const tab of tabs) placeTab(tab, 0);
  return rows;
}
