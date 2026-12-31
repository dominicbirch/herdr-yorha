import { View, div } from "gpui-kit";
import { InputState } from "gpui-base";
import {
  agents,
  appHome,
  checking,
  exec,
  focused,
  nextCommand,
  notify,
  panes,
  props,
  run,
  setShared,
  settings,
  shared,
  spaces,
  terminals,
  theme,
  window,
} from "herdr";
import {
  button,
  col,
  empty,
  field,
  fill,
  formatTime,
  glyph,
  layer,
  line,
  load,
  mono,
  row,
  text,
  visit,
} from "./ui.js";
import { loadDetail, workBoard, repoList } from "./work.js";
import { StatusMenu } from "./status.js";
import { reviews } from "./reviews.js";
import { defaultFolder, duelEnabled, startFolder } from "./local.js";
import { localTab, startup, stateTabName } from "./tasks.js";
import { Launcher, localTool, openLauncher, watchTelemetry } from "./launcher.js";
import { openOutside } from "./outside.js";
import { agentBoard } from "./agents.js";
import { nameChanges, nameSnapshot } from "./names.js";

const pages = {
  work: "My work",
  reviews: "Reviews",
  agents: "Agents",
  repos: "Checkouts",
  terminal: "Terminals",
};
const titles = { work: "My work", reviews: "Review queue", agents: "Agent board", repos: "Checkouts" };
const sources = { work: "LINEAR", reviews: "GITHUB", agents: "HERDR CORE", repos: "LOCAL GIT" };
const visiblePages = Object.entries(pages).filter(([key]) => duelEnabled || !["work", "reviews"].includes(key));
const page = () => {
  const selected = shared("yorha.page");
  return visiblePages.some(([key]) => key === selected) ? selected : visiblePages[0][0];
};
const canLaunch = () => spaces().some((s) => s.active && !s.machine && s.folder);

function newSpace(machine = spaces().find((s) => s.active)?.machine) {
  visit("terminal");
  run("space.new", machine ? { machine } : { machine: "", folder: shared("yorha.defaultFolder") });
}

function newTab() {
  const space = spaces().find((s) => s.active);
  if (!space) return newSpace("");
  visit("terminal");
  run("tab.new", { space: space.id });
}

function showState() {
  const tab = localTab(spaces(), stateTabName);
  if (!tab) return localTool(stateTabName, ["state"]);
  visit("terminal");
  run("tab.select", { id: tab });
}

function showOutside(cx, inNewWindow) {
  cx.spawn(async () => {
    const notice = await openOutside({ exec, home: appHome(), spaces: spaces(), pane: focused(), inNewWindow });
    if (notice) notify(notice);
  });
}

function brand(compact) {
  const t = theme();
  const mark = row(6)
    .id("brand")
    .h(32)
    .flex_none()
    .child(glyph("mods/yorha/mark.svg", t.accent, 23))
    .when(!compact, (e) => e.child(mono("YoRHa", t.accent, 15).font_semibold()).child(mono("042", t.dim, 10)));
  if (!duelEnabled) return mark;
  return mark
    .px(6)
    .rounded(3)
    .cursor_pointer()
    .hover((s) => s.bg(t.hover))
    .on_click(showState)
    .tooltip("What 2B is working on");
}

function launch(action, width, cx) {
  if (!canLaunch()) {
    visit("repos");
    return;
  }
  const space = spaces().find((s) => s.active);
  const folder = focused()?.cwd || space.folder;
  const pair = action === "pair";
  const [name, command] = {
    codex: ["Codex", ["codex"]],
    claude: ["Claude", ["claude"]],
    pair: ["Codex", ["codex"]],
    pairChat: ["Pair chat", [appHome() + "/yorha-tools/pair_chat.py"]],
    review: ["Review", ["codex", "--sandbox", "read-only"]],
    plan: ["Plan", ["claude", "--permission-mode", "plan"]],
    resumeCodex: ["Codex", ["codex", "resume"]],
    resumeClaude: ["Claude", ["claude", "--resume"]],
  }[action];
  const open = (label, argv, focus = true) =>
    run("tab.new", { space: space.id, folder, name: label, argv, focus });
  const original = new Set(space.tabs.map((t) => t.id));
  visit("terminal");
  open(pair && width >= 1540 ? "Pair" : name, command);
  if (!pair) return;
  if (width < 1540) {
    open("Claude", ["claude"], false);
    return;
  }
  let tries = 0;
  function split(cx) {
    const current = focused();
    const tab = spaces()
      .find((s) => s.id === space.id)
      ?.tabs.find((t) => t.id === current?.tab);
    if (
      current?.space === space.id &&
      current.pane &&
      !original.has(current.tab) &&
      current.cwd === folder &&
      tab?.name === "Pair" &&
      tab.panes === 1
    ) {
      run("pane.split", { pane: current.pane, direction: "right", argv: ["claude"] });
    } else if (++tries < 8) cx.timer.after(150, split);
    else open("Claude", ["claude"], false);
  }
  cx.timer.after(150, split);
}

function nav(view) {
  const t = theme(),
    active = page(),
    compact = view.width < 1080,
    blocked = agents().filter((a) => a.status === "blocked").length;
  const strip = row(6)
    .size_full()
    .bg(t.chrome)
    .px(16)
    .overflow_x_scrollbar()
    .child(brand(compact))
    .when(!compact, (e) => e.child(div().w(16)));
  visiblePages.forEach(([key, label]) => {
    const i = Object.keys(pages).indexOf(key);
    strip.child(
      row(7)
        .id("nav-" + key)
        .h(32)
        .flex_none()
        .px(compact ? 8 : 12)
        .rounded(3)
        .cursor_pointer()
        .bg(active === key ? t.solid : t.chrome)
        .hover((s) => s.bg(active === key ? t.solid : t.hover))
        .on_click(() => visit(key))
        .tooltip("Ctrl + Shift + " + (i + 1))
        .when(!compact, (e) => e.child(mono("0" + (i + 1), active === key ? t.solid_foreground : t.dim, 10)))
        .child(
          text(
            label + (key === "agents" && blocked ? " · " + blocked : ""),
            13,
            active === key ? t.solid_foreground : t.foreground,
          ).font_medium(),
        ),
    );
  });
  strip.child(fill());
  if (duelEnabled) strip.child(button("oncall", "On call…", () => openLauncher("oncall")).tooltip("Health and pages   Ctrl + Shift + H"));
  strip.child(button("browser", "Browser", () => localTool("Browser", ["pane"])).tooltip("Browser and visuals   Ctrl + Shift + 6"));
  strip.child(button("outside", "↗", (_, cx) => showOutside(cx, true)).tooltip("Open the browser's page in a new window outside Herdr"));
  strip.child(button("local", "Local…", () => openLauncher("local")).tooltip("Delegate locally   Ctrl + Shift + 7"));
  strip.child(button("remote", "Remote…", () => openLauncher("remote")).tooltip("Phone access   Ctrl + Shift + 9"));
  if (canLaunch()) {
    for (const [id, label] of [
      ["codex", "Codex"],
      ["claude", "Claude"],
      ["pair", "Pair"],
      ["pairChat", "Pair chat"],
    ]) {
      strip.child(
        button("start-" + id, label, (_, cx) => launch(id, view.width, cx)).tooltip(
          "Open in " + spaces().find((s) => s.active).folder,
        ),
      );
    }
  } else {
    strip.child(button("duel", duelEnabled ? "+ Duel" : "+ Projects", () => newSpace("")).tooltip("New local space in " + shared("yorha.defaultFolder")));
    strip.child(button("choose", "Open checkout", () => visit("repos")));
  }
  return strip.child(
    button("palette", "☰", () => run("mod.open", { name: "yorha-palette" })).tooltip("Command palette   Ctrl + Shift + P"),
  );
}

export default class YoRHa extends View {
  init(_props, cx) {
    if (duelEnabled && props()?.part === "status") {
      this.statusMenu = new StatusMenu(cx);
      return;
    }
    if (props()?.part === "launcher") {
      this.launcher = new Launcher(cx);
      return;
    }
    this.nav = props()?.part === "nav";
    this.width = 1280;
    this.busy = {};
    this.data = {};
    this.updated = {};
    this.errors = {};
    this.cursors = { requests: [""], mine: [""], reviewed: [""] };
    this.scope = "requests";
    this.filter = "all";
    this.status = "all";
    this.kind = "all";
    this.limit = 50;
    this.query = "";
    this.search = InputState.new({ placeholder: "Filter this view…" });
    this.search.on("change", (_, cx) => {
      this.limit = 50;
      this.query = this.search.value();
      cx.notify();
    });
    if (checking()) return;
    if (this.nav) {
      if (!shared("yorha.defaultFolder") || !duelEnabled || shared("yorha.personal")) {
        setShared("yorha.defaultFolder", defaultFolder);
      }
      setShared("yorha.personal", !duelEnabled);
      if (startFolder) cx.timer.after(250, () => {
        const command = startup(spaces(), startFolder);
        if (command) run(...command);
      });
      cx.spawn(async (cx) => {
        for (;;) {
          const key = await nextCommand();
          if (key === "newspace") newSpace();
          else if (key === "duel") newSpace("");
          else if (key === "newtab") newTab();
          else if (key === "browser") localTool("Browser", ["pane"]);
          else if (key === "outside") showOutside(cx, false);
          else if (key === "newwindow") showOutside(cx, true);
          else if (["local", "remote", "pi", "opencode"].includes(key)) openLauncher(key);
          else if (duelEnabled && key === "state") showState();
          else if (duelEnabled && key === "companion") localTool("2B", ["companion", "--pet"]);
          else if (key === "cleanup") localTool("Worktree cleanup", ["cleanup"]);
          else if (duelEnabled && key === "telemetry") watchTelemetry();
          else if (duelEnabled && ["oncall", "incident"].includes(key)) openLauncher("oncall", key === "incident" ? "focus" : "");
          else if (duelEnabled && ["review", "watch", "evidence", "statuses"].includes(key)) openLauncher(key);
          else if (visiblePages.some(([id]) => id === key)) visit(key);
          cx.notify();
        }
      });
    } else {
      cx.timer.every(180000, (cx) => {
        if (window()?.visible && page() === "work") this.sync(cx);
      });
      cx.timer.every(60000, cx => {
        if (window()?.visible && page() === "agents") cx.notify();
      });
    }
  }

  refresh(key, cx, history = [""]) {
    if (checking() || this.busy[key]) return;
    if (key === "linear" && this.pickingStatus) return;
    this.busy[key] = true;
    if (key === "linear" && this.issue) loadDetail(this, cx);
    this.errors[key] = "";
    cx.spawn(async (cx) => {
      try {
        this.data[key] = await (this.cursors[key] ? load("reviews", key, history.at(-1)) : load(key));
        if (this.cursors[key]) this.cursors[key] = history;
        this.updated[key] = Date.now();
      } catch (err) {
        this.errors[key] = err.message;
      }
      this.busy[key] = false;
      cx.notify();
    });
  }

  source() {
    return { work: "linear", repos: "repos", reviews: this.scope }[page()];
  }

  sync(cx) {
    const key = this.source();
    if (key) this.refresh(key, cx);
    if (["work", "reviews"].includes(page())) this.refresh("repos", cx);
    cx.notify();
  }

  chooseRepo(issue, cx) {
    this.pending = issue;
    this.kind = "repo";
    this.issue = null;
    this.draft = null;
    visit("repos");
    cx.notify();
  }

  newTree(repo, cx) {
    const branch = InputState.new({
      value: this.pending?.branchName || "",
      placeholder: "feature/PLAT-123-name",
    });
    const base = InputState.new({ placeholder: "Remote default branch locally, else HEAD" });
    const draft = { repo, branch, base };
    for (const input of [branch, base])
      input.on("change", (_, cx) => {
        draft.preview = null;
        draft.error = null;
        cx.notify();
      });
    this.draft = draft;
    cx.notify();
  }

  board(cx) {
    const current = page(),
      t = theme();
    if (current === "terminal") {
      this.lastPage = current;
      return div();
    }
    if (current !== this.lastPage && !checking()) {
      this.lastPage = current;
      this.query = "";
      this.search.set_value("");
      this.issue = null;
      if (!this.draft?.busy) this.draft = null;
      this.limit = 50;
      if (current !== "repos") {
        this.pending = null;
        this.kind = "all";
      }
      cx.timer.after(1, (c) => this.sync(c));
    }
    const key = this.source(),
      when = this.updated[key];
    const loading = this.busy[key];
    const error = this.errors[key] || (["work", "reviews"].includes(current) && this.errors.repos);
    const body = col(14)
      .size_full()
      .bg(layer(t.canvas, "d5"))
      .px(this.width < 950 ? 14 : 27)
      .py(20);
    body.child(
      row(14)
        .flex_none()
        .h(39)
        .child(text(titles[current], 25).font_semibold())
        .child(mono(sources[current], t.dim, 11))
        .child(fill())
        .when(!(current === "work" && this.issue) && !(current === "repos" && this.draft), (e) =>
          e.child(field(this.search, this.width < 920 ? 185 : 255)),
        )
        .when(!!key, (e) =>
          e.child(button("refresh", loading ? "Loading…" : "↻   Refresh", (_, cx) => this.sync(cx))),
        ),
    );
    if (error) body.child(text((when ? "Showing previous data. " : "") + error, 13, t.blocked));
    if (loading && !when && current !== "reviews") body.child(empty("Loading " + sources[current] + "…", ""));
    else if (current === "agents") body.child(agentBoard(this, launch));
    else body.child({ work: workBoard, reviews, repos: repoList }[current](this));
    return body.child(line()).child(
      row()
        .flex_none()
        .child(
          mono(
            current === "work"
              ? "LINEAR    /    SYNC EVERY 3 MIN WHILE VISIBLE"
              : current === "reviews"
                ? "GITHUB    /    SNAPSHOT ON OPEN OR REFRESH"
                : current === "repos"
                  ? "LOCAL    /    PREVIEW BEFORE CREATION"
                  : "LIVE    /    HERDR CORE",
          ),
        )
        .child(fill())
        .child(mono(when ? "UPDATED   " + formatTime(when) : "YoRHa   /   042")),
    );
  }

  syncNames() {
    const current = nameSnapshot(spaces(), panes(), agents(), terminals());
    const changes = nameChanges(this.names, current);
    this.names = current;
    for (const change of changes) {
      if (change.command) {
        run(change.command, change.args);
        continue;
      }
      this.renames = (this.renames || Promise.resolve()).then(async () => {
        const result = await exec("/usr/bin/python3", ["-I", appHome() + "/yorha-tools/names.py", JSON.stringify(change)]);
        if (result.code) throw new Error(result.stderr.trim());
      }).catch(() => notify({
        title: "Renamed in Herdr only",
        body: "Could not verify the saved session for " + change.terminal + ". Use /rename in that session.",
        level: "warning",
      }));
    }
  }

  async close() {
    this.statusMenu?.close();
  }

  render(cx) {
    if (this.statusMenu) return this.statusMenu.render();
    if (this.launcher) return this.launcher.render();
    if (this.nav && !checking()) this.syncNames();
    return (this.nav ? nav(this) : this.board(cx)).on_size_change((size, cx) => {
      const width = Math.floor(size.width / (settings().zoom || 1));
      if (width && width !== this.width) {
        this.width = width;
        cx.notify();
      }
    });
  }
}
