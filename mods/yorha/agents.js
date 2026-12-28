import { image, svg } from "gpui-kit";
import { agents, panes, run, spaces, terminals, theme } from "herdr";
import { agentIcon, button, card, col, empty, fill, layer, line, matches, mono, row, scroll, tag, text, visit } from "./ui.js";
import { openLauncher, watchTelemetry } from "./launcher.js";
import { duelEnabled } from "./local.js";
import { agentLabel } from "./names.js";
import { agentFamilies, urgencyOrder } from "./families.js";

const labels = { blocked: "Needs you", working: "Working", done: "Done", idle: "Idle" };

function elapsed(since) {
  if (since == null) return "";
  const minutes = Math.max(0, Math.floor((Date.now() - since) / 60000));
  if (!minutes) return "<1m";
  return minutes < 60 ? minutes + "m" : Math.floor(minutes / 60) + "h " + minutes % 60 + "m";
}

function sessionRow(agent, pane, context, wide) {
  const t = theme();
  const key = { "claude-code": "claude", codex: "codex" }[agent.app] || agent.program?.key;
  const provider = { claude: "Claude Code", codex: "Codex" }[key] || agent.program?.name || "Agent";
  const tab = context?.named ? agent.tab_name : "Tab " + agent.tab_name;
  const title = agentLabel(agent, context, context?.paired);
  const location = [agent.space_name, tab !== title && tab, pane?.branch, pane?.cwd].filter(Boolean).join("   /   ");
  const focus = () => {
    visit("terminal");
    run("agent.focus", { terminal: agent.address });
  };
  return row(14)
    .id("agent-" + agent.address)
    .flex_none()
    .px(16)
    .py(15)
    .rounded(5)
    .bg(layer(t.surface))
    .border(1)
    .border_color(agent.status === "blocked" ? t.blocked : t.border)
    .child(row(9).w(wide ? 134 : 28).flex_none()
      .child(agent.program?.icon
        ? (agent.program.tint ? svg(agent.program.icon).text_color(t.muted) : image(agent.program.icon)).size(22).flex_none()
        : agentIcon("agent", 22))
      .when(wide, e => e.child(text(provider, 13, t.muted).font_medium().truncate())))
    .child(col(6).flex_1().id("focus-" + agent.address).cursor_pointer().on_click(focus)
      .tooltip(location)
      .child(text(title, 15).font_semibold().truncate())
      .child(text((wide ? "" : provider + "   ·   ") + location, 12.5, t.dim).truncate()))
    .child(tag(labels[agent.status] || "Unknown", t[agent.status] || t.dim))
    .when(wide, e => e.child(mono(elapsed(agent.since), t.dim).w(62)))
    .child(button("rename-" + agent.address, "Rename", () => run("pane.rename", { pane: agent.pane })))
    .child(button("peek-" + agent.address, "Peek", () => run("terminal.peek", { terminal: agent.address })))
    .child(button("go-" + agent.address, "Focus  →", focus, agent.status === "blocked"));
}

function familyRows({ agent, children }, rowFor) {
  const lead = rowFor(agent);
  if (!children.length) return lead;
  return col(6).flex_none().child(lead)
    .child(col(6).ml(22).pl(14).border_l(1.5).border_color(theme().border)
      .children(children.map(child => familyRows(child, rowFor))));
}

function shortcuts() {
  const t = theme();
  return scroll("agent-actions")
    .w(306)
    .flex_none()
    .gap(10)
    .child(mono("QUICK START", t.accent, 12).py(10))
    .children([
      ["local", "Run locally", "Qwen4, Kimi, Wan or LTX-Video", "Ctrl ⇧ 7"],
      ["telemetry", "Watch telemetry", "Codex · 1 hour of production signals and code", "Ctrl ⇧ M"],
      ["oncall", "On call", "Health check, page watch and investigation", "Ctrl ⇧ H"],
      ["review", "Deep review", "Choose a PR and model", "Ctrl ⇧ R"],
      ["watch", "Watch #review-queue", "New Slack requests in Codex", "Ctrl ⇧ Y"],
      ["evidence", "Post-release evidence", "Read-only sweep of released issues"],
      ["statuses", "Reconcile statuses", "Review proposed Linear changes"],
    ].filter(([id]) => duelEnabled || id === "local").map(([id, label, hint, key]) =>
      card("quick-" + id, () => id === "telemetry" ? watchTelemetry() : openLauncher(id))
        .child(row().child(text(label, 14).font_medium()).child(fill()).child(mono(key || "↗", t.accent)))
        .child(text(hint, 12.5, t.muted))))
    .child(line())
    .when(duelEnabled, e => e.child(button("choose-issue", "Choose an issue to delegate  →", () => visit("work"))))
    .child(button("pick-repo", "Browse checkouts  →", () => visit("repos")));
}

export function agentBoard(view, launch) {
  const t = theme();
  const active = spaces().find(s => s.active && !s.machine && s.folder);
  const byPane = new Map(panes().map(p => [p.pane, p]));
  const sessions = agents();
  const tabs = new Map(spaces().flatMap(s => s.tabs).map(tab => [
    tab.id, { ...tab, paired: sessions.filter(a => a.tab === tab.id).length > 1 },
  ]));
  const all = sessions.filter(a => {
    const p = byPane.get(a.pane);
    return matches(view.query, a.program?.name, a.app, a.space_name, a.tab_name,
      a.pane_name, a.title, a.address, p?.cwd, p?.branch, labels[a.status]);
  });
  const shown = agentFamilies(all.filter(a => view.status === "all" || a.status === view.status), terminals());
  const rowFor = a => sessionRow(a, byPane.get(a.pane), tabs.get(a.tab), view.width >= 940);
  const wide = view.width >= 1180;
  return col(14).flex_1().min_h(0)
    .child(row().h(36).flex_none().overflow_x_scrollbar()
      .when(!!active, toolbar => toolbar
        .child(mono(active.name, t.accent, 13).truncate().max_w(190))
        .child(text(active.folder, 12.5, t.dim).flex_1().truncate())
        .children([
          ["review", "Codex · read-only"], ["plan", "Claude · plan"],
          ["resumeCodex", "Resume Codex"], ["resumeClaude", "Resume Claude"],
        ].map(([id, label]) => button(id, label, (_, cx) => launch(id, view.width, cx)))))
      .when(!active, toolbar => toolbar
        .child(button("local", "New local space", () => run("yorha.duel"), true))
        .child(text("Start locally or focus an existing session below.", 13, t.muted))))
    .child(row(22).items_stretch().flex_1().min_h(0)
      .child(col(12).flex_1().min_h(0)
        .child(row(6).flex_none().h(34).overflow_x_scrollbar()
          .children(["all", ...urgencyOrder].map(status => {
            const count = status === "all" ? all.length : all.filter(a => a.status === status).length;
            return button("filter-" + status, (labels[status] || "All") + "  " + count, (_, cx) => {
              view.status = status;
              cx.notify();
            }, status === view.status);
          })))
        .when(!!shown.length, e => e.child(scroll("sessions-" + view.status).pr(3)
          .children(shown.map(family => familyRows(family, rowFor)))))
        .when(!shown.length, e => e.child(empty(
          agents().length ? "No matching sessions" : "No active sessions",
          agents().length ? "Try All or clear the search." : "Start a local task or open a checkout.")))
        .when(duelEnabled && !wide, e => e.child(row().flex_none().h(34).overflow_x_scrollbar()
          .child(button("quick-telemetry", "Watch telemetry", watchTelemetry))
          .children([["oncall", "On call…"], ["review", "Deep review"], ["watch", "Watch queue"],
            ["evidence", "Evidence"], ["statuses", "Statuses"]]
            .map(([id, label]) => button("quick-" + id, label, () => openLauncher(id)))))))
      .when(wide, e => e.child(shortcuts())));
}
