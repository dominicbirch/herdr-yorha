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
  const remoteDefault = await git(["symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"]);
  const candidates = [remoteDefault.stdout.trim(), "origin/main", "origin/master", "main", "master"].filter(Boolean);
  for (const ref of candidates) {
    const mergeBase = await git(["merge-base", ref, "HEAD"]);
    if (mergeBase.code === 0) return { ref, commit: mergeBase.stdout.trim() };
  }
  throw new Error("No main or master branch shares history with this branch");
}

export async function committedChanges(git, base) {
  const range = [base.commit, "HEAD"], stats = {};
  const fields = (await gitOutput(git, ["diff", "--name-status", "-z", "--no-renames", ...range])).split("\0");
  addStats(stats, await gitOutput(git, ["diff", "--numstat", "-z", "--no-renames", ...range]));
  const files = [];
  for (let i = 0; i + 1 < fields.length; i += 2) {
    const path = fields[i + 1];
    files.push({ path, status: fields[i][0], fresh: false, ...(stats[path] ?? { add: 0, del: 0 }) });
  }
  return files;
}
