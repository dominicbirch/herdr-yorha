import { div } from "gpui-kit";
import { TextView } from "gpui-base";
import { theme } from "herdr";
import { localTool, openLauncher } from "./launcher.js";
import { statusBadge } from "./status.js";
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
    view.detail = { id: i.id };
    loadDetail(view, cx);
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
        .child(statusBadge(view, i))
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
  if (current && current.id === view.detail?.id) return issueDetail(view, current, linked(current));
  view.issue = null;
  view.detail = null;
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

export function loadDetail(view, cx, older = false) {
  const detail = view.detail;
  if (!detail || detail.loading) return;
  detail.loading = true;
  detail.retryOlder = older;
  detail.error = "";
  cx.notify();
  cx.spawn(async cx => {
    try {
      const page = await load("linear-detail", detail.id, ...(older ? [detail.older] : []));
      if (view.detail !== detail) return;
      if (older) {
        const seen = new Set(detail.comments.map(c => c.id));
        page.comments = detail.comments.concat(page.comments.filter(c => !seen.has(c.id)));
      }
      Object.assign(detail, page);
    } catch (err) {
      detail.error = err.message;
    }
    detail.loading = false;
    cx.notify();
  });
}

function markdown(id, body) {
  // Keep embedded images as links so opening an issue makes no third-party requests.
  return TextView.markdown(id, body.replace(/!\[/g, "[")).raw_html(false).selectable(true)
    .scrollable(false).on_link_click(url => openUrl(url));
}

function discussion(view, wide) {
  const t = theme();
  const detail = view.detail;
  const comments = detail.comments || [];
  return col(12).when(wide, el => el.flex_1()).min_w(0)
    .when(!!detail.error, el => el.child(row().child(text(detail.error, 13, t.blocked).flex_1())
      .child(button("retry", "Retry", (_, cx) => loadDetail(view, cx, detail.retryOlder)))))
    .when(!!detail.comments, el => el
      .child(mono("DESCRIPTION"))
      .child(col().flex_none().p(14).rounded(5).bg(layer(t.surface)).text_size(14)
        .child(detail.description ? markdown("description-" + detail.id, detail.description)
          : text("No description.", 13, t.dim)))
      .child(mono("COMMENTS    /    " + comments.length + (detail.older ? "+" : "") + "    ·    NEWEST FIRST"))
      .when(!comments.length, e => e.child(text("No comments yet.", 13, t.dim)))
      .children(comments.map(comment => {
        const author = comment.user?.displayName || comment.botActor?.name || "Linear";
        const time = new Date(comment.createdAt).toISOString().slice(0, 16).replace("T", " ") + " UTC";
        return col(10).flex_none().p(14).rounded(5).bg(layer(t.surface)).text_size(13.5)
          .child(row().flex_wrap()
            .child(text(author, 13, t.accent).font_medium())
            .when(!!comment.parent, r => r.child(text("↳ Reply to " + (comment.parent.user?.displayName || "thread"), 12, t.muted)))
            .child(fill()).child(mono(time)))
          .child(markdown("comment-" + comment.id, comment.body || "—"));
      }))
      .when(detail.older && !detail.loading && !detail.error, e =>
        e.child(button("older", "Load older comments", (_, cx) => loadDetail(view, cx, true)))))
    .when(detail.loading, el => el.child(text("Loading from Linear…", 13, t.dim)));
}

function issueSummary(view, i) {
  const t = theme();
  return col(11).flex_none().bg(layer(t.surface)).p(20).rounded(5)
    .child(mono(i.identifier, t.accent, 15))
    .child(text(i.title, 22).font_semibold())
    .child(row().flex_wrap()
      .child(statusBadge(view, i))
      .child(tag(priority[i.priority]))
      .when(!!i.dueDate, e => e.child(tag("Due " + i.dueDate)))
      .when(!!i.project, e => e.child(tag(i.project.name)))
      .when(!!i.cycle, e => e.child(tag("Cycle " + i.cycle.number))))
    .when(view.detail.labels?.length, el => el.child(row(6).flex_wrap()
      .children(view.detail.labels.map(label =>
        row(6).bg(t.raised).px(8).py(4).rounded(10)
          .child(div().size(8).rounded(4).bg(label.color))
          .child(text(label.name, 12, t.muted))))));
}

function issueDetail(view, i, links) {
  const wide = view.width >= 950;
  return col(12).flex_1().min_h(0)
    .child(row().flex_none().h(34).overflow_x_scrollbar()
      .child(button("back", "←  All issues", (_, cx) => {
        view.issue = null;
        view.detail = null;
        cx.notify();
      }))
      .child(fill())
      .child(button("linear", "Open Linear  ↗", () => openUrl(i.url)))
      .child(button("outline", "Plan locally…", () => openLauncher("outline", i.identifier + " · " + i.title)))
      .child(button("delegate", "Delegate " + i.identifier + "…", () => openLauncher("delegate", i.identifier), true)))
    .child(scroll("issue-" + i.id).gap(18).p(3).pr(8)
      .child(issueSummary(view, i))
      .child((wide ? row(20).items_start() : col(16)).flex_none()
        .child(discussion(view, wide))
        .child(issueLinks(view, i, links).when(wide, el => el.w(310)))));
}

function issueLinks(view, i, links) {
  const t = theme();
  return col(12).flex_none()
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
