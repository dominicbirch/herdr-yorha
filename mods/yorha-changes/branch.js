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

export async function committedChanges(git, { commit, head }) {
  const range = [commit, head], stats = {};
  const fields = (await gitOutput(git, ["diff", "--name-status", "-z", "--no-renames", ...range])).split("\0");
  addStats(stats, await gitOutput(git, ["diff", "--numstat", "-z", "--no-renames", ...range]));
  const files = [];
  for (let i = 0; i + 1 < fields.length; i += 2) {
    const path = fields[i + 1];
    files.push({ path, status: fields[i][0], fresh: false, ...(stats[path] ?? { add: 0, del: 0 }) });
  }
  return files;
}
