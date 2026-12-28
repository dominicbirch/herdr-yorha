function groupBy(items, keyOf) {
  const groups = new Map();
  for (const item of items) {
    const key = keyOf(item);
    if (groups.has(key)) groups.get(key).push(item);
    else groups.set(key, [item]);
  }
  return groups;
}

function withLines(rows) {
  const continues = []; // By depth, whether a later row joins the same parent.
  return rows.toReversed().map(row => {
    const lines = Array.from({ length: row.depth }, (_, level) => {
      const joinsLater = continues[level + 1];
      return level + 1 === row.depth ? (joinsLater ? "├" : "└") : joinsLater ? "│" : "";
    });
    continues.length = row.depth + 1;
    continues[row.depth] = true;
    return { ...row, lines };
  }).toReversed();
}

export function terminalTree(panes, terminals) {
  const parents = new Map(terminals.map(({ address, parent }) => [address, parent]));
  const children = groupBy(terminals, terminal => terminal.parent);
  const shown = new Map(panes.filter(pane => pane.terminal).map(pane => [pane.terminal, pane]));
  const parentTabOf = address => {
    let ancestor = parents.get(address);
    while (ancestor && !shown.has(ancestor)) ancestor = parents.get(ancestor);
    return shown.get(ancestor)?.tab;
  };
  const leadPanes = panes.filter(pane => !pane.terminal || parentTabOf(pane.terminal) !== pane.tab);
  const leads = groupBy(leadPanes.filter(pane => pane.terminal), pane => pane.tab);

  const rowsFor = tabs => {
    const shownTabs = new Map(tabs.map(tab => [tab.id, tab]));
    const leadsOf = tab => leads.get(tab.id) ?? [];
    const startedElsewhere = tab => {
      const parentTabs = new Set(leadsOf(tab).map(({ terminal }) => parentTabOf(terminal)));
      return parentTabs.size === 1 && shownTabs.has([...parentTabs][0]);
    };

    const rows = [];
    const placed = new Set();
    const placeChildren = (address, tab, depth) => {
      for (const child of children.get(address) ?? []) {
        const pane = shown.get(child.address);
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
    return withLines(rows);
  };
  return { leadPanes, rowsFor };
}
