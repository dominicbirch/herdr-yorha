export function tabLabel(tab) {
  if (!tab?.named || ["Codex", "Claude", "Claude Code", "Pair"].includes(tab.name)) return "";
  return tab.name;
}

export function agentLabel(agent, tab, paired = false) {
  return agent.pane_name || (!paired && tabLabel(tab)) || agent.title || agent.program?.name || agent.tab_name;
}

// These show an agent that runs in another Herdr session, so its saved session cannot be renamed from here.
function pairChatTerminals(terminals) {
  const members = terminals.filter(({ argv }) => argv?.[1] === "-I" && argv[2]?.endsWith("/pair_chat.py"));
  return new Set(members.map(({ address }) => address));
}

export function nameSnapshot(spaces, panes, agents, terminals) {
  const shownElsewhere = pairChatTerminals(terminals);
  const tabs = new Map(spaces.flatMap(s => s.tabs.map(t => [t.id, { ...t, machine: s.machine }])));
  const sessions = new Map(agents.map(a => [a.pane, a]));
  const counts = new Map();
  for (const a of agents) counts.set(a.tab, (counts.get(a.tab) || 0) + 1);
  const snapshot = new Map();
  for (const p of panes) {
    const tab = tabs.get(p.tab);
    if (!tab || tab.machine || !p.terminal) continue;
    const agent = sessions.get(p.pane);
    snapshot.set(p.pane, {
      pane: p.pane, tab: p.tab, terminal: p.terminal, provider: shownElsewhere.has(p.terminal) ? undefined : agent?.app,
      paneName: p.name || "", tabName: tab.named ? tab.name : "",
      single: tab.panes === 1, paired: counts.get(p.tab) > 1,
    });
  }
  return snapshot;
}

export function nameChanges(before, after) {
  const changes = [];
  for (const [id, current] of after) {
    const old = before?.get(id);
    if (!old || current.terminal !== old.terminal || current.tab !== old.tab) continue;
    const paneChanged = old.paneName !== current.paneName;
    const tabChanged = old.tabName !== current.tabName;
    if (!paneChanged && !tabChanged) continue;
    const { paneName, tabName, terminal, tab, pane, provider, single, paired } = current;
    if (single && paneChanged && !tabChanged && paneName && paneName !== tabName) {
      changes.push({ command: "tab.rename", args: { id: tab, name: paneName } });
    }
    if (single && tabChanged && !paneChanged && paneName) {
      if (paneName === tabName) continue;
      changes.push({ command: "pane.rename", args: { pane, name: "" } });
    }
    if (!provider || provider !== old.provider || !["codex", "claude-code"].includes(provider)) continue;
    if (!paneChanged && (paired || (!single && paneName))) continue;
    const name = (paneChanged ? paneName : tabName).trim();
    if (name) changes.push({ terminal, tab, pane, provider, name });
  }
  return changes;
}
