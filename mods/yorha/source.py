import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request


PROFILE = Path(__file__).resolve().parents[2] / "yorha-tools/profile.json"
DUEL_ENABLED = PROFILE.is_file() and json.loads(PROFILE.read_text())["duel"] is True


LINEAR_QUERY = """
query MyWork($after: String) {
  viewer {
    assignedIssues(first: 100, after: $after, orderBy: updatedAt,
      filter: {state: {type: {nin: ["completed","canceled","duplicate"]}}}) {
      pageInfo {hasNextPage endCursor}
      nodes {
        id identifier title url priority dueDate branchName updatedAt
        state {id name type color} team {id key} project {name}
        cycle {number startsAt endsAt}
        attachments(first: 20) {nodes {url}}
      }
    }
  }
}
"""


DETAIL_QUERY = """
query IssueDetail($id: String!, $comments: String, $labels: String) {
  viewer {id}
  issue(id: $id) {
    id archivedAt assignee {id} description
    labels(first: 100, after: $labels) {
      nodes {id name color}
      pageInfo {hasNextPage endCursor}
    }
    comments(first: 25, after: $comments, orderBy: createdAt) {
      nodes {
        id body createdAt user {displayName} botActor {name}
        parent {id user {displayName}}
      }
      pageInfo {hasNextPage endCursor}
    }
  }
}
"""

WORKFLOW_QUERY = """
query IssueWorkflow($id: String!, $after: String) {
  viewer {id}
  issue(id: $id) {
    id archivedAt assignee {id} state {id}
    team {
      id
      states(first: 100, after: $after) {
        pageInfo {hasNextPage endCursor}
        nodes {id name type position color}
      }
    }
  }
}
"""

CHANGE_STATUS = """
mutation ChangeStatus($id: String!, $state: String!) {
  issueUpdate(id: $id, input: {stateId: $state}) {
    success issue {id state {id name type color}}
  }
}
"""


def linear_request(query, **variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request("https://api.linear.app/graphql", data=body, headers={
        "Content-Type": "application/json", "Authorization": os.environ["LINEAR_API_KEY"]
    })
    with urllib.request.urlopen(req, timeout=12) as response:
        payload = json.load(response)
    if payload.get("errors"):
        raise ValueError("Linear could not complete this request. Check your access.")
    return payload["data"]


def my_work():
    issues = []
    after = None
    while True:
        page = linear_request(LINEAR_QUERY, after=after)["viewer"]["assignedIssues"]
        for issue in page["nodes"]:
            issue["prs"] = [item["url"] for item in issue.pop("attachments")["nodes"]
                            if re.fullmatch(r"https://github.com/[\w.-]+/[\w.-]+/pull/\d+", item["url"])]
            issues.append(issue)
        if not page["pageInfo"]["hasNextPage"]:
            return issues
        after = page["pageInfo"]["endCursor"]


def assigned_issue(data, issue_id):
    issue = data["issue"]
    if (not issue or issue["id"] != issue_id or issue["archivedAt"] or
            (issue["assignee"] or {}).get("id") != data["viewer"]["id"]):
        raise ValueError("Issue no longer available in My work. Refresh your assignments.")
    return issue


def issue_detail(issue_id, comments=None):
    labels = []
    after = None
    while True:
        data = linear_request(DETAIL_QUERY, id=issue_id, comments=comments, labels=after)
        issue = assigned_issue(data, issue_id)
        labels.extend(issue["labels"]["nodes"])
        info = issue["labels"]["pageInfo"]
        if not info["hasNextPage"]:
            break
        after = info["endCursor"]
    page = issue["comments"]
    return {"description": issue["description"], "labels": labels, "comments": page["nodes"],
            "older": page["pageInfo"]["endCursor"] if page["pageInfo"]["hasNextPage"] else None}


def issue_states(issue_id, team_id, current):
    order = ("triage", "backlog", "unstarted", "started", "completed", "canceled")
    states = []
    after = None
    while True:
        data = linear_request(WORKFLOW_QUERY, id=issue_id, after=after)
        issue = assigned_issue(data, issue_id)
        if issue["team"]["id"] != team_id or issue["state"]["id"] != current:
            raise ValueError("This issue changed in Linear. Refresh My work and choose again.")
        page = issue["team"]["states"]
        states.extend(s for s in page["nodes"] if s["type"] in order)
        if not page["pageInfo"]["hasNextPage"]:
            return sorted(states, key=lambda s: (order.index(s["type"]), s["position"]))
        after = page["pageInfo"]["endCursor"]


def change_status(issue_id, team_id, current, target):
    states = issue_states(issue_id, team_id, current)
    if target == current or not any(s["id"] == target for s in states):
        raise ValueError("Choose a different status from this team’s workflow.")
    unconfirmed = "Could not confirm the update. Check Linear and your write access before retrying."
    try:
        result = linear_request(CHANGE_STATUS, id=issue_id, state=target)["issueUpdate"]
        if result["success"] and result["issue"]["id"] == issue_id and result["issue"]["state"]["id"] == target:
            return result["issue"]["state"]
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise ValueError(unconfirmed) from error
    raise ValueError(unconfirmed)


REVIEW_QUERY = """
query Reviews($filter:String!, $after:String) {
  search(type:ISSUE, query:$filter, first:20, after:$after) {
    issueCount pageInfo {endCursor hasNextPage}
    nodes { ... on PullRequest {
      title number url repository {name} author {login} headRefName headRefOid baseRefName
      isDraft reviewDecision mergeStateStatus updatedAt
      commits(last:1) { nodes {commit {
        statusCheckRollup { state contexts(first:60) {totalCount nodes {
          ... on CheckRun { name status conclusion detailsUrl }
          ... on StatusContext { context state targetUrl }
        }}}
      }}}
      latestReviews(first:20) {nodes {state author {login} commit {oid}}}
    }}
  }
}
"""


def reviews(scope, after=""):
    searches = {"requests": "review-requested:@me", "mine": "author:@me",
                "reviewed": "reviewed-by:@me -author:@me"}
    query = "org:dueltech is:open is:pr sort:updated-desc " + searches[scope]
    args = ["/usr/bin/gh", "api", "graphql", "-f", "query=" + REVIEW_QUERY, "-f", "filter=" + query]
    if after:
        args += ["-f", "after=" + after]
    proc = subprocess.run(args, capture_output=True, timeout=30)
    if proc.returncode:
        raise ValueError("GitHub could not load the review queue. Check gh auth status and retry.")
    page = json.loads(proc.stdout)["data"]["search"]
    for pr in page["nodes"]:
        commits = pr.pop("commits")["nodes"]
        pr["ci"] = commits[0]["commit"]["statusCheckRollup"] if commits else None
        pr["reviews"] = pr.pop("latestReviews")["nodes"]
    return page


TARGET_QUERY = """
query ReviewTarget($owner:String!, $repo:String!, $number:Int!) {
  viewer {login}
  repository(owner:$owner, name:$repo) {
    pullRequest(number:$number) {url state isDraft viewerDidAuthor author {login} headRefName}
  }
}
"""


def frontier_models(models):
    latest = {}
    for item in models:
        slug = item.get("slug", "")
        match = re.fullmatch(r"gpt-(\d+(?:\.\d+)?)-(astra|sol)", slug)
        if match and item.get("visibility") == "list":
            version, family = match.groups()
            rank = tuple(map(int, version.split(".")))
            latest[family] = max(latest.get(family, ((), "")), (rank, slug))
    return [latest[f][1] for f in ("astra", "sol") if f in latest]


def codex_models():
    cache = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "models_cache.json"
    try:
        models = frontier_models(json.loads(cache.read_text())["models"])
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        models = []
    return models or ["gpt-6.3-astra"]


def review_target(subject):
    subject = subject.strip()
    link = re.fullmatch(
        r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/pull/([1-9]\d*)"
        r"(?:/(?:files|commits|checks|changes))?/?(?:[?#]\S*)?", subject)
    short = re.fullmatch(r"(?:([A-Za-z0-9-]+)/)?([A-Za-z0-9_.-]+)#([1-9]\d*)", subject)
    if link or short:
        org, repo, number = (link or short).groups()
    elif re.fullmatch(r"#?[1-9]\d*", subject):
        org, repo, number = None, "mono", subject.lstrip("#")
    else:
        raise ValueError("Enter a GitHub PR link, repo#123 or a mono PR number.")
    owner = org or "dueltech"
    if repo in {".", ".."} or len(number) > 10 or not number.isascii():
        raise ValueError("Invalid GitHub pull request.")
    args = ["/usr/bin/gh", "api", "--hostname", "github.com", "graphql", "-f", "query=" + TARGET_QUERY,
            "-f", "owner=" + owner, "-f", "repo=" + repo, "-F", "number=" + number]
    proc = subprocess.run(args, capture_output=True, timeout=20)
    if proc.returncode:
        raise ValueError("Cannot read this pull request. Check the link and gh access.")
    data = json.loads(proc.stdout)["data"]
    pr = (data.get("repository") or {}).get("pullRequest")
    expected = f"https://github.com/{owner}/{repo}/pull/{number}"
    if not pr or pr["url"].lower() != expected.lower():
        raise ValueError("Pull request missing or moved. Use its current GitHub link.")
    if pr["state"] != "OPEN" or pr["isDraft"] is not False:
        raise ValueError("Deep review requires an open, non-draft PR.")
    viewer = data["viewer"]["login"]
    author = (pr.get("author") or {}).get("login")
    mine = pr.get("viewerDidAuthor")
    if not viewer or not author or mine is not (author.lower() == viewer.lower()):
        raise ValueError("Cannot verify the author and signed-in GitHub account.")
    hint = re.match(r"^(codex|claude)[/_-]", pr["headRefName"], re.I)
    return dict(url=pr["url"], author=author, viewer=viewer, mode="comment" if mine else "approve",
                hint=hint[1].title() if hint else "", models=codex_models())


def checkout_paths():
    repos = [DUEL, *DUEL.glob("*")]
    if DUEL_ENABLED:
        repos.extend(DUEL.parent.glob("*"))
    for repo in repos:
        common = repo / ".git"
        if not common.is_dir() or repo.is_symlink():
            continue
        yield repo, repo.name, common, "repo"
        for link in (common / "worktrees").glob("*/gitdir"):
            try:
                marker = Path(link.read_text().strip())
                if marker.is_absolute() and marker.name == ".git" and marker.is_file():
                    yield marker.parent, repo.name, link.parent, "tree"
            except (OSError, UnicodeError):
                continue
    for marker in TASKS.glob("*/*/.git"):
        try:
            if marker.is_file():
                meta = marker.read_text().strip().removeprefix("gitdir: ")
                yield marker.parent, marker.parent.name, marker.parent / meta, "tree"
        except (OSError, UnicodeError):
            continue


def checkouts():
    result = {}
    if not DUEL.is_dir():
        raise ValueError("Code drive unavailable. Check the mount.")
    for path, repo, meta, kind in checkout_paths():
        if path in result:
            continue
        try:
            head = meta / "HEAD"
            if not head.is_file():
                continue
            ref = head.read_text().strip()
            branch = ref.removeprefix("ref: refs/heads/") if ref.startswith("ref: ") else ref[:9]
            if path.is_relative_to(TASKS):
                kind = "codex"
            elif ".claude" in path.parts:
                kind = "claude"
            issues = set(re.findall(r"(?<![A-Z0-9])[A-Z]+-\d+(?![A-Z0-9])", f"{path} {branch}".upper()))
            result[path] = dict(path=str(path), repo=repo, ref=branch, kind=kind,
                                issues=sorted(issues), time=head.stat().st_mtime)
        except (OSError, UnicodeError):
            continue
    return sorted(result.values(), key=lambda item: -item["time"])


def worktree(repo, branch, base="", expected=""):
    root = Path(repo)
    if not any(path == root and kind == "repo" for path, _, _, kind in checkout_paths()):
        raise ValueError("Select an available main checkout.")
    if not TASKS.is_dir():
        raise ValueError("The worktree directory is unavailable.")

    def git(*args):
        return subprocess.run(["/usr/bin/git", "-C", root, *args], capture_output=True, text=True, timeout=100)

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", branch) or git("check-ref-format", "--branch", branch).returncode:
        raise ValueError("Enter a valid new Git branch.")
    if not git("show-ref", "--verify", "--quiet", "refs/heads/" + branch).returncode:
        raise ValueError("Branch already exists. Find its checkout or choose another branch.")
    base = base or git("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD").stdout.strip() or "HEAD"
    commit = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}")
    if commit.returncode:
        raise ValueError("Base not available locally. Fetch or choose another ref.")
    sha = commit.stdout.strip()
    dest = TASKS / branch.replace("/", "-") / root.name
    if dest.exists() or dest.is_symlink() or dest.parent.is_symlink():
        raise ValueError("Destination already exists or is a symlink. Choose another branch.")
    if expected:
        if expected != sha:
            raise ValueError("Base moved. Preview the new commit before creating.")
        if git("worktree", "add", "--no-track", "-b", branch, dest, sha).returncode:
            raise ValueError("Git refused creation. Inspect git worktree list before retrying.")
    return dict(repo=root.name, path=str(dest), ref=branch, base=base, sha=sha)


def linear_credentials(args):
    if args and args[-1] == "--fish":
        args.pop()
        if not os.getenv("LINEAR_API_KEY"):
            raise ValueError("Linear credentials unavailable. Check the Fish environment.")
    elif not os.getenv("LINEAR_API_KEY"):
        os.execv("/usr/bin/fish", [
            "fish", "-c", 'exec /usr/bin/python3 -I $argv --fish', __file__, *sys.argv[1:],
        ])


if __name__ == "__main__":
    try:
        folder, action, *args = sys.argv[1:]
        DUEL = Path(folder)
        TASKS = (DUEL.parent if DUEL_ENABLED else DUEL) / ".codex/worktrees"
        actions = {"repos": checkouts, "worktree": worktree}
        if DUEL_ENABLED:
            actions.update({"reviews": reviews, "review-target": review_target})
            linear = {"linear": my_work, "linear-detail": issue_detail,
                      "linear-states": issue_states, "linear-status": change_status}
            if action in linear:
                linear_credentials(args)
                actions[action] = linear[action]
        if action not in actions:
            raise ValueError("Action unavailable for this profile.")
        print(json.dumps(actions[action](*args)))
    except urllib.error.HTTPError as error:
        print(json.dumps({"error": f"Linear returned HTTP {error.code}. Check your access and retry."}))
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, json.JSONDecodeError):
        print(json.dumps({"error": "Source unavailable. Check connectivity and credentials, then retry."}))
    except ValueError as error:
        print(json.dumps({"error": str(error)}))
