import { image, svg } from "gpui-kit";
import { companionArt } from "./companion-art.js";
import { InputState } from "gpui-base";
import { agents, appHome, closeOverlay, exec, focused, openOverlay, props, run, spaces, theme } from "herdr";
import { localHarnesses } from "./harnesses.js";
import { agentIcon, button, col, duelFolder, field, fill, load, mono, row, tag, text, visit } from "./ui.js";
import { actions, choiceKey, choices, destination, watcherName } from "./tasks.js";
import { duelEnabled, reviewChannel } from "./local.js";
import { onCallTask, workflows } from "./oncall.js";

export function watchTelemetry() {
  if (!duelEnabled) return;
  visit("terminal");
  run(...destination(spaces(), duelFolder(), onCallTask("telemetry", "codex")));
}

export function openLauncher(action, subject = "") {
  if (!duelEnabled && !["remote", "local", "pi", "opencode"].includes(action)) return;
  if (action === "remote") {
    const pane = focused();
    if (spaces().some(s => !s.machine && s.id === pane?.space)) subject = pane.terminal || "";
  }
  openOverlay({ mod: "yorha", kind: "dialog", width: 560, props: { part: "launcher", action, subject } });
}

function localFolder() {
  const space = spaces().find(s => s.active && !s.machine);
  const pane = focused();
  if (space && pane?.space === space.id && pane.cwd) return pane.cwd;
  return space?.folder || duelFolder();
}

export function localTool(name, tool, folder = localFolder()) {
  const space = spaces().find(s => s.active && !s.machine);
  const pane = focused();
  const argv = ["/usr/bin/python3", "-I", appHome() + "/yorha-tools/yorha.py", ...tool];
  visit("terminal");
  if (tool[0] === "pane" && space && pane?.space === space.id && pane.pane && pane.terminal) {
    run("pane.split", { pane: pane.pane, direction: "right", argv });
  } else if (space) run("tab.new", { space: space.id, name, folder, argv });
  else run(...destination(spaces(), folder, { name, argv }));
}

function activeWatcher() {
  const local = new Set(spaces().filter(s => !s.machine).map(s => s.id));
  return agents().find(a => local.has(a.space) && a.tab_name === watcherName && a.app === "codex");
}

export class Launcher {
  constructor(cx) {
    const { action, subject } = props();
    this.action = action;
    this.reasoning = "default";
    this.subject = subject;
    this.folder = ["local", "outline", "remote", "pi", "opencode"].includes(action) ? localFolder() : duelFolder();
    if (action === "local") cx.spawn(async cx => {
      this.harnesses = await localHarnesses(exec, appHome());
      cx.notify();
    });
    this.handle = cx.focus_handle();
    this.handle.focus();
    if (action === "oncall") {
      this.page = InputState.new({ placeholder: "Optional Datadog page number, UUID or URL" });
      this.page.on("change", (_, cx) => { this.error = ""; cx.notify(); });
      if (subject) this.page.focus();
    }
    if (action === "review") {
      this.input = InputState.new({ value: subject, placeholder: "GitHub PR URL, repo#123 or mono number" });
      this.input.on("submit", (_, cx) => this.lookup(cx));
      this.input.on("focus", () => { this.inputFocused = true; });
      this.input.on("blur", () => { this.inputFocused = false; });
      this.input.on("change", (_, cx) => {
        this.target = null;
        this.error = "";
        cx.notify();
      });
      if (subject) this.lookup(cx);
      else this.input.focus();
    }
  }

  lookup(cx) {
    if (this.busy) return;
    const value = this.input.value().trim();
    this.error = "";
    this.target = null;
    this.busy = true;
    cx.notify();
    cx.spawn(async cx => {
      try {
        const target = await load("review-target", value);
        if (value === this.input.value().trim()) {
          this.checkedValue = value;
          this.target = target;
          this.handle.focus();
        }
      } catch (err) {
        if (value === this.input.value().trim()) this.error = err.message;
      }
      this.busy = false;
      cx.notify();
    });
  }

  start(choice, reviewedTarget) {
    if (this.started) return;
    if (this.input && (!this.target || this.target !== reviewedTarget || this.input.value().trim() !== this.checkedValue)) return;
    const watcher = this.action === "watch" && activeWatcher();
    if (!watcher && !choice.task && !choice.tool && this.action !== "oncall") return;
    this.started = true;
    closeOverlay(props().overlay);
    if (choice.tool) return localTool(choice.label, choice.tool, this.folder);
    visit("terminal");
    if (watcher) run("agent.focus", { terminal: watcher.address });
    else run(...destination(spaces(), duelFolder(), choice));
  }

  onCall(t) {
    const launch = (action, provider, cx) => {
      try {
        this.start(onCallTask(action, provider, this.page.value(), appHome()));
      } catch (err) {
        this.error = err.message;
        cx.notify();
      }
    };
    return col(14).id("on-call").track_focus(this.handle).w_full().p(20).bg(t.popover)
      .on_key_down(e => { if (e.key === "escape") closeOverlay(props().overlay); })
      .child(row().child(text("On call", 21).font_semibold()).child(fill())
        .child(button("cancel", "Esc  ·  Cancel", () => closeOverlay(props().overlay))))
      .child(text("Datadog EU  /  Read-only investigations. You handle acknowledgement.", 13, t.muted))
      .children(workflows.map(([key, title, hint]) =>
        row(7).h(56).px(10).rounded(5).bg(t.surface)
          .child(col(4).flex_1().child(text(title, 14).font_medium()).child(text(hint, 12, t.muted)))
          .children(["codex", "claude"].map(app =>
            button(key + "-" + app, app === "codex" ? "Codex" : "Claude", (_, cx) => launch(key, app, cx))))))
      .child(field(this.page, 510))
      .when(!!this.error, el => el.child(text(this.error, 12, t.blocked)))
      .child(text("Page watch checks every minute. Keep this machine awake. Ctrl+C stops it.", 12, t.dim));
  }

  render() {
    const t = theme(), pr = this.target;
    if (this.action === "oncall") return this.onCall(t);
    const [title, summary] = actions[this.action];
    const canThink = ["local", "pi", "opencode", "outline"].includes(this.action);
    const toggleReasoning = cx => {
      this.reasoning = { default: "high", high: "low", low: "off", off: "default" }[this.reasoning];
      cx.notify();
    };
    const watcher = this.action === "watch" && activeWatcher();
    const rows = watcher
      ? [{ label: "Focus watcher", detail: watcher.space_name, argv: ["codex"] }]
      : this.input && !pr ? [] : choices(this.action, pr || this.subject, reviewChannel, this.harnesses, this.reasoning);
    const cancel = () => closeOverlay(props().overlay);
    return col(rows.length > 6 ? 9 : 13)
      .id("session-launcher")
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        if (e.modifiers.control || e.modifiers.platform || e.modifiers.alt || e.modifiers.shift) return;
        if (e.key === "escape") cancel();
        else if (canThink && e.key === "r") toggleReasoning(cx);
        else {
          const choice = e.key && !this.inputFocused && rows.find((item, i) => choiceKey(item, i) === e.key);
          if (!choice) return;
          this.start(choice, pr);
        }
        cx.stop_propagation();
      })
      .w_full()
      .p(20)
      .bg(t.popover)
      .child(row().child(mono("LOCAL SESSION", t.accent)).child(fill())
        .when(canThink, r => r.child(button("thinking", "R  ·  Qwen reasoning  " + this.reasoning, (_, cx) => toggleReasoning(cx))))
        .child(button("cancel", "Esc  ·  Cancel", cancel)))
      .child(text(title + (this.action === "delegate" ? "   /   " + this.subject : ""), 20).font_semibold())
      .child(text(watcher ? "A Codex watcher is already open." : summary, 13, t.muted).line_height("19px"))
      .when(!!this.input, e => e.child(row()
        .child(field(this.input, 385))
        .child(button("load-pr", this.busy ? "Checking…" : "Check PR", (_, cx) => this.lookup(cx)))))
      .when(!!this.error, e => e.child(text(this.error, 13, t.blocked)))
      .when(!!pr, e => e.child(mono(pr.url.slice("https://github.com/".length), t.muted).truncate()).child(row()
        .child(tag(pr.mode.toUpperCase(), pr.mode === "approve" ? t.done : t.ansi6))
        .child(text("@" + pr.viewer + " reviewing @" + pr.author, 12.5, t.muted).truncate().flex_1())
        .when(!!pr.hint, r => r.child(mono("Branch hint · " + pr.hint, t.accent)))))
      .children(rows.map((choice, i) =>
        row(12)
          .id("choice-" + i)
          .flex_none()
          .h(rows.length > 6 ? 39 : 46)
          .px(13)
          .rounded(5)
          .cursor_pointer()
          .bg(t.surface)
          .hover(s => s.bg(t.selected))
          .on_click(() => this.start(choice, pr))
          .child(mono(choiceKey(choice, i).toUpperCase(), t.dim, 12))
          .child(choice.tool?.[0] === "companion"
            ? (companionArt.tint ? svg(companionArt.icon).text_color(t.accent) : image(companionArt.icon)).size(18).flex_none()
            : choice.tool ? mono("◆", t.accent) : agentIcon(choice.argv[0]))
          .child(text(choice.label, 14).font_medium())
          .child(fill())
          .child(text(choice.detail, 12, t.muted).truncate())
          .child(mono("↗", t.accent, 14))))
      .child(mono(this.folder, t.dim).truncate());
  }
}
