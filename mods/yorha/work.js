import { theme } from "herdr";
import { localTool, openLauncher } from "./launcher.js";
import {
  row,
  col,
  text,
  mono,
  fill,
  tag,
  button,
  card,
  layer,
  lane,
  openCheckout,
  openUrl,
  matches,
  scroll,
  field,
  load,
  line,
} from "./ui.js";
const priority = ["No priority", "Urgent", "High", "Medium", "Low"];

function stage(issue) {
  const s = issue.state;
  if (/review|test|release|merged|feature flag|validation/i.test(s.name)) return 3;
  if (s.type === "started") return 2;
  if (/ready|to do/i.test(s.name)) return 1;
  return 0;
}

function indexIssues(repos) {
  const index = new Map();
  for (const r of repos) {
    for (const key of [r.ref, ...r.issues]) {
      if (!index.has(key)) index.set(key, new Set());
      index.get(key).add(r);
    }
  }
  return (issue) => [
    ...new Set([...(index.get(issue.identifier) || []), ...(index.get(issue.branchName) || [])]),
  ];
}

function issueCard(view, i, trees) {
  const t = theme();
  const marker = ["", "Urgent", "High", "Med", "Low"][i.priority];
  const due = i.dueDate;
  const overdue = due && due < new Date().toISOString().slice(0, 10);
  return card(i.identifier, (_, cx) => {
    view.issue = i.identifier;
    cx.notify();
  })
    .child(
      row()
        .child(mono(i.identifier, t.accent, 12))
        .child(fill())
        .when(trees > 0, (e) => e.child(mono("WT " + trees, t.ansi6)))
        .when(i.prs.length > 0, (e) => e.child(mono("PR " + i.prs.length, t.ansi4)))
        .when(!!marker, (e) =>
          e.child(mono(marker, i.priority === 1 ? t.blocked : i.priority === 2 ? t.working : t.dim)),
        ),
    )
    .child(text(i.title, 13.5).line_height("19px").font_medium())
    .child(
      row()
        .child(tag(i.state.name, /blocked/i.test(i.state.name) ? t.blocked : t.muted))
        .when(!!due, (e) => e.child(fill()).child(mono(due.slice(5), overdue ? t.blocked : t.dim))),
    )
    .tooltip(i.identifier + "   ·   " + priority[i.priority] + (i.project ? "   ·   " + i.project.name : ""));
}

export function workBoard(view) {
  const t = theme();
  const items = view.data.linear || [],
    repos = view.data.repos || [];
  const linked = indexIssues(repos);
  const current = items.find((i) => i.identifier === view.issue);
  if (current) return issueDetail(view, current, linked(current));
  view.issue = null;
  const now = Date.now();
  const shown = items
    .filter((i) =>
      matches(view.query, i.identifier, i.title, i.state.name, i.project?.name, priority[i.priority]),
    )
    .filter(
      (i) =>
        view.filter === "all" ||
        (view.filter === "priority"
          ? [1, 2].includes(i.priority)
          : i.cycle && Date.parse(i.cycle.startsAt) <= now && now < Date.parse(i.cycle.endsAt)),
    )
    .sort((a, b) => (a.priority || 5) - (b.priority || 5));
  const groups = [
    ["Queue", t.ansi4],
    ["Ready", t.accent],
    ["In progress", t.working],
    ["Review & QA", t.ansi6],
  ];
  return col(16)
    .flex_1()
    .min_h(0)
    .child(
      row(6)
        .flex_none()
        .h(34)
        .overflow_x_scrollbar()
        .children(
          [
            ["all", "All open"],
            ["cycle", "Current cycle"],
            ["priority", "Urgent & high"],
          ].map(([key, name]) =>
            button(
              key,
              name,
              (_, cx) => {
                view.filter = key;
                cx.notify();
              },
              view.filter === key,
            ),
          ),
        )
        .child(fill())
        .child(button("evidence", "Post-release evidence…", () => openLauncher("evidence")))
        .child(button("statuses", "Reconcile statuses…", () => openLauncher("statuses")))
        .child(mono(shown.length + " / " + items.length + "   ASSIGNED TO ME")),
    )
    .child(
      row(13)
        .flex_1()
        .min_h(0)
        .items_stretch()
        .overflow_x_scrollbar()
        .children(
          groups.map(([label, color], idx) =>
            lane(
              "work" + idx,
              label,
              color,
              shown.filter((i) => stage(i) === idx).map((i) => issueCard(view, i, linked(i).length)),
            )
              .flex_none()
              .w(Math.max(232, Math.floor((view.width - 94) / 4))),
          ),
        ),
    );
}

function issueDetail(view, i, links) {
  const t = theme();
  return scroll("issue-detail")
    .gap(18)
    .p(3)
    .child(
      row()
        .child(
          button("back", "←  All issues", (_, cx) => {
            view.issue = null;
            cx.notify();
          }),
        )
        .child(fill())
        .child(button("linear", "Open Linear  ↗", () => openUrl(i.url)))
        .child(button("outline", "Plan locally…", () => openLauncher("outline", i.identifier + " · " + i.title)))
        .child(button("delegate", "Delegate " + i.identifier + "…", () => openLauncher("delegate", i.identifier), true)),
    )
    .child(
      col(11)
        .bg(layer(t.surface))
        .p(20)
        .rounded(5)
        .child(mono(i.identifier, t.accent, 15))
        .child(text(i.title, 22).font_semibold())
        .child(
          row()
            .child(tag(i.state.name, t.ansi6))
            .child(tag(priority[i.priority]))
            .when(!!i.dueDate, (e) => e.child(tag("Due " + i.dueDate)))
            .when(!!i.project, (e) => e.child(tag(i.project.name)))
            .when(!!i.cycle, (e) => e.child(tag("Cycle " + i.cycle.number))),
        ),
    )
    .child(
      row()
        .child(mono("LOCAL CHECKOUTS    /    " + links.length))
        .child(fill())
        .child(button("new-task", "New worktree", (_, cx) => view.chooseRepo(i, cx))),
    )
    .when(!links.length, (e) =>
      e.child(text("No local branch or folder matches " + i.identifier + ".", 13, t.dim)),
    )
    .children(
      links.map((r) =>
        card("tree" + r.path, () => openCheckout(r))
          .child(text(r.repo + "   /   " + r.ref))
          .child(mono(r.path)),
      ),
    )
    .child(line())
    .child(mono("LINKED PULL REQUESTS    /    " + i.prs.length))
    .children(
      i.prs.map((url) =>
        card(url, () => openUrl(url)).child(text(url.replace("https://github.com/", "") + "    ↗")),
      ),
    )
    .when(!i.prs.length, (e) => e.child(text("No GitHub pull request attached.", 13, t.dim)));
}

export function repoList(view) {
  if (view.draft) return createForm(view);
  const t = theme();
  const options = [
    ["all", "All"],
    ["repo", "Repos"],
    ["codex", "Codex"],
    ["claude", "Claude"],
    ["tree", "Other trees"],
  ];
  const repos = (view.data.repos || [])
    .filter((r) => view.kind === "all" || r.kind === view.kind)
    .filter((r) => matches(view.query, r.repo, r.ref, r.path, r.kind));
  return col(14)
    .min_h(0)
    .flex_1()
    .child(
      row()
        .flex_none()
        .children(
          options.map(([id, label]) =>
            button(
              id,
              label,
              (_, cx) => {
                view.kind = id;
                view.pending = null;
                view.limit = 50;
                cx.notify();
              },
              view.kind === id,
            ),
          ),
        )
        .child(fill())
        .child(button("cleanup", "Clean up…", () => localTool("Worktree cleanup", ["cleanup"])).tooltip("Scan first   Ctrl + Shift + 8"))
        .when(view.limit > 50, (e) =>
          e.child(
            button("prev-trees", "← Previous", (_, cx) => {
              view.limit -= 50;
              cx.notify();
            }),
          ),
        )
        .child(
          mono(
            (repos.length ? view.limit - 49 : 0) +
              "–" +
              Math.min(view.limit, repos.length) +
              " / " +
              repos.length +
              "   CHECKOUTS",
          ),
        ),
    )
    .when(!!view.pending, (e) =>
      e.child(text("Choose New worktree beside a repo for " + view.pending.identifier, 13, t.accent)),
    )
    .child(
      scroll("repos-" + view.kind + view.limit)
        .gap(6)
        .pr(6)
        .children(
          repos.slice(view.limit - 50, view.limit).map((r) =>
            row(12)
              .p(9)
              .flex_none()
              .bg(layer(t.surface))
              .rounded(4)
              .child(mono(r.kind.toUpperCase(), t.ansi6).w(57))
              .child(
                col(4)
                  .flex_1()
                  .child(
                    text(r.repo + "   /   " + r.ref, 14)
                      .font_medium()
                      .truncate(),
                  )
                  .child(mono(r.path).truncate()),
              )
              .when(r.kind === "repo", (e) =>
                e.child(button("new" + r.path, "New worktree", (_, cx) => view.newTree(r, cx))),
              )
              .child(button("go" + r.path, "Open", () => openCheckout(r))),
          ),
        )
        .when(repos.length === 0, (e) => e.child(text("No matching checkout.", 13, t.dim)))
        .when(view.limit < repos.length, (e) =>
          e.child(
            button("more", "Next 50  →", (_, cx) => {
              view.limit += 50;
              cx.notify();
            }),
          ),
        ),
    );
}

function createForm(view) {
  const t = theme(),
    d = view.draft;
  const preview = d.preview;
  function submit(_, cx) {
    if (d.busy) return;
    d.busy = true;
    d.error = "";
    cx.notify();
    const branch = d.branch.value().trim(),
      base = d.base.value().trim();
    const args = [d.repo.path, branch, base];
    if (preview) args.push(preview.sha);
    cx.spawn(async (cx) => {
      try {
        const result = await load("worktree", ...args);
        if (preview) {
          view.draft = null;
          view.pending = null;
          view.refresh("repos", cx);
          openCheckout(result);
        } else if (branch === d.branch.value().trim() && base === d.base.value().trim()) d.preview = result;
      } catch (err) {
        d.error = err.message;
        d.preview = null;
      }
      d.busy = false;
      cx.notify();
    });
  }
  return scroll("new-tree")
    .gap(16)
    .p(16)
    .child(mono("NEW WORKTREE   /   " + d.repo.repo, t.accent, 14))
    .child(text("New branch"))
    .child(field(d.branch, 530))
    .child(text("Local base   ·   fetch first if you need a newer ref"))
    .child(field(d.base, 530))
    .when(!!preview, (e) =>
      e
        .child(mono(preview.base + "  @  " + preview.sha.slice(0, 12) + "   →   " + preview.ref, t.ansi6, 13))
        .child(text(preview.path, 13, t.muted)),
    )
    .when(!!d.error, (e) => e.child(text(d.error, 13, t.blocked)))
    .child(
      row()
        .child(
          button(
            "submit",
            d.busy ? "Working…" : preview ? "Create and open" : "Preview checkout",
            submit,
            true,
          ),
        )
        .when(!d.busy, (e) =>
          e.child(
            button("cancel", "Cancel", (_, cx) => {
              view.draft = null;
              cx.notify();
            }),
          ),
        ),
    );
}
