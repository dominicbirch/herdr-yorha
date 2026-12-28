export const urgencyOrder = ["blocked", "working", "done", "idle"];

const urgency = ({ status }) => {
  const index = urgencyOrder.indexOf(status);
  return index < 0 ? urgencyOrder.length : index;
};
const familyUrgency = ({ agent, children }) => Math.min(urgency(agent), ...children.map(familyUrgency));

export function agentFamilies(agents, terminals) {
  const parents = new Map(terminals.map(({ address, parent }) => [address, parent]));
  const startOrder = new Map(terminals.map(({ address }, index) => [address, index]));
  const families = new Map(agents.map(agent => [agent.address, { agent, children: [] }]));
  const leads = [];
  for (const [address, family] of families) {
    let ancestor = parents.get(address);
    while (ancestor && !families.has(ancestor)) ancestor = parents.get(ancestor);
    (families.get(ancestor)?.children ?? leads).push(family);
  }
  for (const { children } of families.values()) {
    children.sort((a, b) => startOrder.get(a.agent.address) - startOrder.get(b.agent.address));
  }
  return leads.sort((a, b) => familyUrgency(a) - familyUrgency(b) || b.agent.seq - a.agent.seq);
}
