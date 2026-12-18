import { appHome, checking, exec, machines, nextCommand, notify, panes, run, spaces } from "herdr";

function dragSource(command) {
  const match = /^drag-(tab|pane)-(.+)$/.exec(command);
  if (!match) return null;
  const [, kind, id] = match;
  const all = panes();
  const pane = kind === "pane" ? all.find(p => p.pane === id && p.terminal) : null;
  const tab = kind === "tab" ? id : pane?.tab;
  const space = spaces().find(s => s.active && s.tabs.some(t => t.id === tab));
  if (!space) return null;
  return {
    machine: space.machine ?? null, source: space.id, tab, pane: pane?.pane ?? null,
    panes: all.filter(p => p.tab === tab).map(p => p.pane),
  };
}

async function move(drag, destination, cx) {
  if (!machines().some(m => m.name === drag.machine && m.layout === "ready")) {
    notify({ title: "Wait for the space to reconnect", level: "warning" });
    return;
  }
  try {
    const request = JSON.stringify({ ...drag, destination });
    const result = await exec("/usr/bin/python3", ["-I", appHome() + "/yorha-tools/move.py", request]);
    if (result.code !== 0) {
      notify({ title: "Check the move", body: result.stderr.trim(), level: "warning" });
      return;
    }
    const { tab, warning } = JSON.parse(result.stdout);
    if (warning) notify({ title: "Check terminal labels", body: warning, level: "warning" });
    for (let i = 0; i < 40; i++) {
      const current = spaces();
      if (current.some(s => s.id === destination && s.tabs.some(t => t.id === tab))) {
        if (current.some(s => s.active && (s.id === drag.source || s.id === destination)) ||
            !current.some(s => s.id === drag.source)) run("tab.select", { id: tab });
        return;
      }
      await cx.sleep(50);
    }
    notify({ title: "Waiting for Herdr to refresh the destination", level: "warning" });
  } catch {
    notify({ title: "Check both spaces", body: "Could not verify the move with Herdr Core.", level: "warning" });
  }
}

export class SpaceDrop {
  constructor(cx) {
    if (checking()) return;
    cx.spawn(async cx => {
      for (;;) this.pending = dragSource(await nextCommand());
    });
  }

  get heading() {
    if (!this.drag) return "Spaces";
    return this.drag.pane ? "Move terminal to…" : "Move tab to…";
  }

  track(event, cx) {
    if (event.pressed_button !== "left") this.cancel(cx);
    else if (this.pending) {
      this.drag = this.pending;
      this.pending = null;
      cx.notify();
    }
  }

  cancel(cx) {
    this.pending = null;
    if (this.drag) {
      this.drag = null;
      cx.notify();
    }
  }

  release(cx) {
    const drag = this.drag ?? this.pending;
    if (!drag) return;
    // Let the row handle this release regardless of window observer order.
    cx.spawn(async cx => {
      await cx.sleep(16);
      if ((this.drag ?? this.pending) === drag) this.cancel(cx);
    });
  }

  target(row, space, theme) {
    row = row.on_mouse_down("left", (_event, cx) => this.cancel(cx))
      .on_mouse_up("left", (_event, cx) => {
        const drag = this.drag ?? this.pending;
        if (!drag) return;
        this.cancel(cx);
        if (drag.source === space.id || drag.machine !== (space.machine ?? null)) return;
        cx.spawn(cx => move(drag, space.id, cx));
      });
    const drag = this.drag;
    if (!drag || drag.source === space.id) return row;
    if (drag.machine !== (space.machine ?? null)) return row.opacity(0.4);
    return row.cursor_grabbing().border_1().border_color(theme.accent + "66")
      .hover(s => s.bg(theme.selected).border_color(theme.accent));
  }
}
