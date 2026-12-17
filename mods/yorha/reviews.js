import { div } from "gpui-kit";
import { theme } from "herdr";
import { openLauncher } from "./launcher.js";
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
  scroll,
  openUrl,
  openCheckout,
  matches,
  empty,
} from "./ui.js";

const pretty = (s) =>
  s
    .replace(/_/g, " ")
    .toLowerCase()
    .replace(/^./, (c) => c.toUpperCase());
const key = (p) => p.repository.name + "#" + p.number;
const color = (s) => {
  const t = theme();
  if (["SUCCESS", "APPROVED", "CLEAN", "MERGED"].includes(s)) return t.done;
  if (["FAILURE", "ERROR", "CHANGES_REQUESTED", "CANCELLED", "TIMED_OUT", "DIRTY", "BLOCKED"].includes(s))
    return t.blocked;
  if (["PENDING", "IN_PROGRESS", "REVIEW_REQUIRED", "BEHIND", "QUEUED"].includes(s)) return t.working;
  return t.muted;
};

function diagram(pr) {
  const t = theme();
  const stages = [
    ["HEAD", pr.headRefOid.slice(0, 8), t.accent],
    ["CHECKS", pr.ci?.state || "NO DATA"],
    ["REVIEW", pr.reviewDecision || "NO DECISION"],
    ["MERGE", pr.isDraft ? "DRAFT" : pr.mergeStateStatus || "UNKNOWN"],
  ];
  const flow = row(0).flex_none().py(6);
  stages.forEach(([label, value, ink], idx) => {
    const c = ink || color(value);
    if (idx) flow.child(div().h(1).w(13).bg(t.input)).child(text("›", 16, t.dim));
    flow.child(
      col(6)
        .flex_1()
        .p(11)
        .bg(layer(t.surface))
        .border(1)
        .border_color(c + "75")
        .rounded(4)
        .child(mono(label))
        .child(
          text(ink ? value : pretty(value), 13, c)
            .font_medium()
            .truncate(),
        ),
    );
  });
  return flow;
}

function details(view, pr) {
  const t = theme(),
    checks = pr.ci?.contexts?.nodes || [];
  const matched = (view.data.repos || []).filter(
    (r) => r.ref === pr.headRefName && r.repo === pr.repository.name,
  );
  const state = (c) => c.conclusion || c.state || c.status || "UNKNOWN";
  const rank = (c) =>
    ["FAILURE", "ERROR", "CANCELLED", "TIMED_OUT"].includes(state(c))
      ? 0
      : ["PENDING", "IN_PROGRESS", "QUEUED"].includes(state(c))
        ? 1
        : 2;
  return scroll("detail" + pr.url)
    .gap(13)
    .px(12)
    .child(
      row()
        .child(mono(key(pr), t.accent, 13))
        .child(fill())
        .when(matched.length === 1, (e) =>
          e.child(button("open-tree", "Open checkout", () => openCheckout(matched[0]))),
        )
        .child(button("open-pr", "Open PR  ↗", () => openUrl(pr.url)))
        .when(!pr.isDraft, e => e.child(button("review-pr", "Deep review…", () => openLauncher("review", pr.url), true))),
    )
    .child(text(pr.title, 19).line_height("25px").font_semibold())
    .child(
      text(
        (pr.author?.login || "Unknown") + "    /    " + pr.headRefName + "   →   " + pr.baseRefName,
        12.5,
        t.muted,
      ),
    )
    .child(diagram(pr))
    .child(mono("LATEST REVIEWS    /    " + pr.reviews.length))
    .when(!pr.reviews.length, (e) => e.child(text("No submitted reviews.", 13, t.dim)))
    .children(
      pr.reviews.map((r) =>
        row()
          .child(text(r.author?.login || "Unknown"))
          .child(fill())
          .when(!!r.commit && r.commit.oid !== pr.headRefOid, (e) =>
            e.child(mono("Earlier commit", t.working)),
          )
          .child(tag(pretty(r.state), color(r.state))),
      ),
    )
    .child(mono("CI    /    " + checks.length + " OF " + (pr.ci?.contexts?.totalCount || 0) + " CHECKS"))
    .when(!checks.length, (e) => e.child(text("No checks reported for this head.", 13, t.dim)))
    .children(
      [...checks]
        .sort((a, b) => rank(a) - rank(b))
        .map((c, i) => {
          const url = c.detailsUrl || c.targetUrl || "";
          return row()
            .bg(layer(t.surface))
            .rounded(3)
            .px(10)
            .h(34)
            .flex_none()
            .child(
              text(c.name || c.context || "Check", 12.5)
                .truncate()
                .flex_1(),
            )
            .when(url.startsWith("https://github.com/"), (e) =>
              e
                .id("check-" + i)
                .cursor_pointer()
                .hover((s) => s.bg(t.hover))
                .on_click(() => openUrl(url))
                .child(mono("↗", t.accent, 14)),
            )
            .child(tag(pretty(state(c)), color(state(c))));
        }),
    );
}

export function reviews(view) {
  const t = theme(),
    page = view.data[view.scope];
  const prs = (page?.nodes || []).filter((p) =>
    matches(view.query, key(p), p.title, p.author?.login, p.headRefName, p.reviewDecision, p.ci?.state),
  );
  const history = view.cursors[view.scope],
    start = (history.length - 1) * 20;
  const selected = prs.find((p) => p.url === view.pr) || prs[0];
  return col(16)
    .flex_1()
    .min_h(0)
    .child(
      row()
        .flex_none()
        .h(34)
        .overflow_x_scrollbar()
        .children(
          [
            ["requests", "Requested"],
            ["mine", "My PRs"],
            ["reviewed", "Reviewed"],
          ].map(([scope, label]) =>
            button(
              scope,
              label,
              (_, cx) => {
                view.scope = scope;
                view.pr = null;
                view.refresh(scope, cx);
                cx.notify();
              },
              scope === view.scope,
            ),
          ),
        )
        .child(fill())
        .child(button("watch", "Watch #review-queue…", () => openLauncher("watch")).tooltip("Codex   ·   Ctrl + Shift + Y"))
        .child(button("by-url", "Review by link…", () => openLauncher("review")).tooltip("Ctrl + Shift + R"))
        .child(
          mono(
            "DUELTECH    /    " +
              (page?.nodes.length ? start + 1 : 0) +
              "–" +
              (start + (page?.nodes.length || 0)) +
              " OF " +
              (page?.issueCount || 0),
          ),
        )
        .when(history.length > 1, (e) =>
          e.child(
            button("prev", "←", (_, cx) => {
              view.refresh(view.scope, cx, history.slice(0, -1));
              cx.notify();
            }),
          ),
        )
        .when(!!page?.pageInfo.hasNextPage, (e) =>
          e.child(
            button("next", "Next  →", (_, cx) => {
              view.refresh(view.scope, cx, [...history, page.pageInfo.endCursor]);
              cx.notify();
            }),
          ),
        ),
    )
    .when(!selected, (e) =>
      e.child(
        empty(
          view.busy[view.scope] ? "Reading GitHub…" : "No matching PRs",
          "Open pull requests for this view appear here.",
        ),
      ),
    )
    .when(!!selected, (e) =>
      e.child(
        row(16)
          .items_stretch()
          .flex_1()
          .min_h(0)
          .overflow_x_scrollbar()
          .child(
            scroll("queue-" + view.scope + start)
              .w(view.width < 1070 ? 260 : 342)
              .flex_none()
              .pr(5)
              .children(
                prs.map((p) =>
                  card(
                    p.url,
                    (_, cx) => {
                      view.pr = p.url;
                      cx.notify();
                    },
                    selected === p,
                  )
                    .child(
                      row()
                        .child(mono(key(p), t.accent, 12))
                        .child(fill())
                        .child(mono(p.headRefOid.slice(0, 7))),
                    )
                    .child(text(p.title, 13.5).line_height("19px"))
                    .child(
                      row()
                        .child(tag(pretty(p.ci?.state || "NO CI"), color(p.ci?.state)))
                        .child(
                          tag(
                            pretty(p.isDraft ? "DRAFT" : p.reviewDecision || "NO DECISION"),
                            color(p.reviewDecision),
                          ),
                        ),
                    ),
                ),
              ),
          )
          .child(details(view, selected).min_w(545)),
      ),
    );
}
