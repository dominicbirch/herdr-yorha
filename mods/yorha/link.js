import { appHome, run } from "herdr";

export function handleLink({ link, source }) {
  if (source.machine || !source.pane) return "pass";
  const page = link.kind === "url" ? link.url : link.path;
  if (!page || /[\x00-\x1f]/.test(page)) return "pass";
  if (link.kind === "file" && !/^\/.+\.html?$/i.test(page)) return "pass";
  if (link.kind === "url" && !/^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?(\/|$)/i.test(page))
    return "pass";
  run("pane.split", {
    direction: "right", pane: source.pane,
    argv: ["/usr/bin/python3", "-I", appHome() + "/yorha-tools/yorha.py", "pane", page],
  });
  return "handled";
}
