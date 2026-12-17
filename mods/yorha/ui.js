import { div, image, svg } from "gpui-kit";
import { h_flex, v_flex, Input } from "gpui-base";
import { exec, run, spaces, theme, shared, setShared, appHome, layoutOptions, notify } from "herdr";
import { agentIcons, defaultFolder } from "./local.js";

export const row = (gap = 8) => h_flex().items_center().gap(gap);
export const col = (gap = 8) => v_flex().gap(gap).min_w(0);
export const fill = () => div().flex_1();
export const layer = (color, alphaHex = "80") =>
  layoutOptions().wallpaper ? color.slice(0, 7) + alphaHex : color;
export const text = (s, size = 13, color = theme().foreground) =>
  div().text_size(size).text_color(color).child(String(s));
export const mono = (s, color = theme().dim, size = 11) => text(s, size, color).font_family("Geist Mono");
export const line = () => div().h(1).flex_none().bg(theme().border);
export const glyph = (path, color, size = 16) => svg(path).size(size).flex_none().text_color(color);
export const agentIcon = (key, size = 18) =>
  image(agentIcons[key] || "icons/" + key + ".svg").size(size).flex_none();
export const scroll = (id) => col().id(id).flex_1().min_h(0).overflow_y_scrollbar();
export const tag = (s, color = theme().muted) =>
  text(s, 11, color)
    .px(7)
    .py(3)
    .rounded(3)
    .bg(color + "15")
    .truncate()
    .min_w(0);
export const field = (state, width) =>
  row()
    .w(width)
    .h(32)
    .px(10)
    .rounded(4)
    .bg(theme().chrome)
    .border(1)
    .border_color(theme().border)
    .child(Input.new(state).flex_1().h_full().text_size(13).text_color(theme().foreground));

export function button(id, title, click, active = false) {
  const t = theme();
  return row()
    .id(id)
    .h(30)
    .flex_none()
    .px(11)
    .rounded(4)
    .cursor_pointer()
    .text_size(12.5)
    .font_medium()
    .bg(active ? t.solid : t.raised)
    .text_color(active ? t.solid_foreground : t.foreground)
    .hover((s) => s.bg(active ? t.solid : t.input))
    .on_click(click)
    .child(title);
}

export function card(id, click, active = false) {
  const t = theme();
  return col(8)
    .id(id)
    .flex_none()
    .p(13)
    .rounded(5)
    .border(1)
    .border_color(active ? t.accent : t.border)
    .bg(active ? t.selected : layer(t.surface))
    .cursor_pointer()
    .hover((s) => s.bg(t.hover).border_color(t.input))
    .on_click(click);
}

export function lane(key, label, color, cards) {
  const t = theme();
  return col(12)
    .flex_1()
    .min_h(0)
    .child(div().h(2).bg(color).flex_none())
    .child(
      row()
        .flex_none()
        .child(text(label, 14).font_semibold())
        .child(fill())
        .child(mono(cards.length, color, 13)),
    )
    .child(
      scroll("lane-" + key)
        .pr(4)
        .children(cards)
        .when(!cards.length, (el) => el.child(text("Nothing here", 12, t.dim).py(14))),
    );
}

export function empty(title, hint) {
  return col(8)
    .p(24)
    .items_center()
    .justify_center()
    .flex_1()
    .child(text(title, 17).font_medium())
    .child(text(hint, 13, theme().dim));
}

export function visit(page) {
  setShared("yorha.page", page);
  run("layout.select", { stack: "stage", child: page === "terminal" ? "terminal" : "board" });
}

export function openUrl(url) {
  if (!/^https:\/\/(linear\.app|github\.com)\//.test(url)) return;
  exec("/usr/bin/xdg-open", [url])
    .then((r) => {
      if (r.code) notify({ title: "Could not open link", body: url });
    })
    .catch(() => notify({ title: "Could not open link", body: url }));
}

export function openCheckout(item) {
  const match = spaces().find((s) => !s.machine && s.folder === item.path);
  visit("terminal");
  if (match) run("space.select", { id: match.id });
  else
    run("space.new", {
      name: item.kind === "repo" ? item.repo : item.repo + " / " + item.ref,
      folder: item.path,
      machine: "",
    });
}

export const duelFolder = () => shared("yorha.defaultFolder") || defaultFolder;

export async function load(...args) {
  const r = await exec("/usr/bin/python3", ["-I", appHome() + "/mods/yorha/source.py", duelFolder(), ...args], {
    timeout: 110000,
  });
  if (r.code !== 0 || !r.stdout.trim())
    throw new Error("Local helper failed. Check your environment and retry.");
  const result = JSON.parse(r.stdout);
  if (result.error) throw new Error(result.error);
  return result;
}

export function formatTime(ms) {
  const d = new Date(ms);
  const pad = (n) => String(n).padStart(2, "0");
  return pad(d.getHours()) + ":" + pad(d.getMinutes());
}

export const matches = (filter, ...values) => {
  const flat = values.join(" ").toLowerCase();
  return filter
    .toLowerCase()
    .trim()
    .split(/\s+/)
    .every((q) => flat.includes(q));
};
