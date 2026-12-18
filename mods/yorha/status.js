import { div } from "gpui-kit";
import { ScrollHandle } from "gpui-base";
import { closeOverlay, notify, openOverlay, props, theme } from "herdr";
import { col, fill, line, load, mono, row, text } from "./ui.js";

// Herdr cancels pending host calls on popup close. Keep the save on the board's task.
const selections = new Map();

async function pick(issue, cx) {
  const overlay = openOverlay({
    mod: "yorha", kind: "popup", width: 286, height: 452,
    props: { part: "status", identifier: issue.identifier, id: issue.id, team: issue.team.id, current: issue.state.id },
  });
  const choice = {};
  selections.set(overlay, choice);
  while (selections.has(overlay)) await cx.sleep(50);
  return choice.target;
}

function dot(state) {
  return div().size(9).rounded(5).flex_none().bg(state.color);
}

async function changeStatus(view, issue, cx) {
  view.pickingStatus = true;
  try {
    const target = await pick(issue, cx);
    if (!target || target === issue.state.id) return;
    view.savingIssue = issue.id;
    cx.notify();
    const state = await load("linear-status", issue.id, issue.team.id, issue.state.id, target);
    issue.state = state;
    if (["completed", "canceled", "duplicate"].includes(state.type)) {
      view.data.linear = view.data.linear.filter(i => i.id !== issue.id);
      if (view.issue === issue.identifier) view.issue = null;
    }
    notify({ title: issue.identifier + " → " + state.name, level: "success" });
  } catch (err) {
    notify({ title: "Check " + issue.identifier, body: err.message, level: "warning" });
    cx.timer.after(1, c => view.refresh("linear", c));
  } finally {
    view.pickingStatus = false;
    view.savingIssue = null;
    cx.notify();
  }
}

export function statusBadge(view, issue) {
  const t = theme();
  const saving = view.savingIssue === issue.id;
  const busy = view.busy.linear || view.pickingStatus;
  return row(6).id("status-" + issue.id).min_w(0).px(7).py(4).rounded(4)
    .bg(t.raised).when(!busy, el => el.hover(s => s.bg(t.input)).cursor_pointer())
    .accessibility_label("Change status of " + issue.identifier + " from " + issue.state.name)
    .tooltip(busy ? "Waiting for Linear…" : "Change status in Linear")
    .child(dot(issue.state))
    .child(text(saving ? "Saving…" : issue.state.name, 11.5).truncate().min_w(0))
    .child(text("▾", 11, t.muted).flex_none())
    .on_click((_, cx) => {
      cx.stop_propagation();
      if (!view.busy.linear && !view.pickingStatus) cx.spawn(c => changeStatus(view, issue, c));
    });
}

export class StatusMenu {
  constructor(cx) {
    this.issue = props();
    this.focus = cx.focus_handle();
    this.focus.focus();
    this.scroll = ScrollHandle.new();
    this.states = [];
    this.at = -1;
    cx.spawn(async cx => {
      const { id, team, current } = this.issue;
      try {
        this.states = await load("linear-states", id, team, current);
        this.at = this.states.findIndex(s => s.id === current);
        if (!this.states.length) this.error = "No available statuses for this issue.";
        if (this.at >= 0) this.scroll.scroll_to_item(this.at);
      } catch (err) {
        this.error = err.message;
      }
      cx.notify();
    });
  }

  close() {
    const { overlay } = this.issue;
    selections.delete(overlay);
    this.scroll.release();
  }

  choose(state) {
    const choice = selections.get(this.issue.overlay);
    if (choice) choice.target = state.id;
    closeOverlay(this.issue.overlay);
  }

  render() {
    const t = theme();
    const { identifier, current, overlay } = this.issue;
    return col(6).id("status-menu").size_full().track_focus(this.focus).p(8).bg(t.popover)
      .on_key_down((e, cx) => {
        if (e.key === "escape") return closeOverlay(overlay);
        if (!this.states.length) return;
        if (e.key === "enter" && this.at >= 0) return this.choose(this.states[this.at]);
        const step = e.key === "down" ? 1 : e.key === "up" ? -1 : 0;
        if (!step) return;
        this.at = (this.at + step + this.states.length) % this.states.length;
        this.scroll.scroll_to_item(this.at);
        cx.notify();
      })
      .child(row().px(7).h(25).flex_none()
        .child(mono(identifier, t.accent, 12)).child(fill()).child(mono("CHANGE STATUS")))
      .child(line())
      .when(!this.states.length, el => el.child(text(this.error || "Loading statuses…", 13,
        this.error ? t.blocked : t.dim).p(8)))
      .child(col(1).id("workflow").flex_1().min_h(0).overflow_y_scrollbar().track_scroll(this.scroll)
        .children(this.states.map((state, i) =>
          row(9).id(state.id).h(27).flex_none().px(8).rounded(4).cursor_pointer()
            .when(this.at === i, el => el.bg(t.selected))
            .hover(s => s.bg(t.hover))
            .on_click(() => this.choose(state))
            .child(dot(state))
            .child(text(state.name, 13).flex_1().truncate())
            .when(state.id === current, el => el.child(text("✓", 14, t.accent))))));
  }
}
