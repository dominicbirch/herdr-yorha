async function gitOutput(git, args) {
  const result = await git(args);
  if (result.code !== 0) throw new Error((result.stderr || result.stdout).trim());
  return result.stdout;
}

export function addStats(stats, numstat) {
  for (const entry of numstat.split("\0")) {
    const [a, d, ...parts] = entry.split("\t");
    if (!parts.length) continue;
    const path = parts.join("\t"), old = stats[path] ?? { add: 0, del: 0 };
    stats[path] = { add: old.add + (Number(a) || 0), del: old.del + (Number(d) || 0), binary: a === "-" };
  }
}

export async function findBranchBase(git) {
  const head = (await gitOutput(git, ["rev-parse", "--verify", "HEAD"])).trim();
  const remoteDefault = (await git(["symbolic-ref", "--quiet", "refs/remotes/origin/HEAD"])).stdout.trim();
  // Full names, because a tag called main would win over the branch.
  const candidates = [remoteDefault, "refs/remotes/origin/main", "refs/remotes/origin/master", "refs/heads/main", "refs/heads/master"];
  for (const ref of candidates.filter(Boolean)) {
    const mergeBase = await git(["merge-base", ref, head]);
    if (mergeBase.code === 0) return { ref: ref.replace(/^refs\/(remotes|heads)\//, ""), commit: mergeBase.stdout.trim(), head };
  }
  throw new Error("No main or master branch shares history with this branch");
}

// Without a pinned source, Git applies the checkout's uncommitted .gitattributes to committed files.
const committedDiff = ({ commit, head }) => [`--attr-source=${head}`, "diff", "--ignore-submodules=none", "--submodule=short", commit, head];

async function requirePinnedAttributes(git) {
  const [, major, minor] = /(\d+)\.(\d+)/.exec(await gitOutput(git, ["--version"])).map(Number);
  if (major < 2 || (major === 2 && minor < 41)) throw new Error("Comparing a branch needs Git 2.41 or later");
}

export async function committedChanges(git, base) {
  await requirePinnedAttributes(git);
  const diff = committedDiff(base), stats = Object.create(null);
  const fields = (await gitOutput(git, [...diff, "--name-status", "-z", "--no-renames", "--"])).split("\0");
  addStats(stats, await gitOutput(git, [...diff, "--numstat", "-z", "--no-renames", "--"]));
  const files = [];
  for (let i = 0; i + 1 < fields.length; i += 2) {
    const path = fields[i + 1];
    files.push({ path, status: fields[i][0], fresh: false, ...(stats[path] ?? { add: 0, del: 0 }) });
  }
  return files;
}

export function sameComparison(one, other) {
  return Boolean(one && other) && one.ref === other.ref && one.commit === other.commit && one.head === other.head;
}

export function fileDiffArguments(path, base, hasHead) {
  const diff = base ? committedDiff(base) : ["diff", ...(hasHead ? ["HEAD"] : [])];
  // Ignoring diff.orderFile keeps a file ahead of anything in a folder that replaced it.
  return ["--literal-pathspecs", ...diff, "--no-renames", "-O/dev/null", "--no-ext-diff", "--no-textconv", "--no-color", "--", path];
}

// A deleted file's path also matches everything in a folder that replaced it.
export function firstFileDiff(diff) {
  const lines = diff.replace(/\n$/, "").split("\n");
  if (!lines[0].startsWith("diff --git ")) return lines;
  const next = lines.findIndex(line => line.startsWith("diff --git ") && line !== lines[0]);
  const file = next < 0 ? lines : lines.slice(0, next);
  // A file that changed type has a second patch, whose header would read as changed lines.
  const second = file.indexOf(file[0], 1);
  if (second < 0) return file;
  const hunk = file.findIndex((line, index) => index > second && line.startsWith("@@"));
  return [...file.slice(0, second), ...(hunk < 0 ? [] : file.slice(hunk))];
}
