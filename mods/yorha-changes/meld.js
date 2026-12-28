// Attributes and line-ending settings convert files on checkout, which can hide a committed change.
// Copying from an empty repository that borrows this one's objects avoids its .git/info/attributes too.
// Raw entries are ":<old mode> <new mode> <old commit> <new commit> <status>", then the path.
const PREPARE_COPIES = `work=$1 base=$2 head=$3
mapfile -t inherited < <(git rev-parse --local-env-vars) && unset "\${inherited[@]}" # Or GIT_INDEX_FILE could name the checkout's index.
git --attr-source="$head" diff --numstat --text --no-renames --ignore-submodules=none "$base" "$head" -- >/dev/null && # Fetches what a partial clone lacks.
no_attributes=$(git hash-object -t tree /dev/null) &&
objects=$(git rev-parse --path-format=absolute --git-path objects) &&
git init -q --template= --object-format="$(git rev-parse --show-object-format)" "$work/raw" &&
mkdir -p "$work/raw/.git/objects/info" && printf '%s\\n' "$objects" >"$work/raw/.git/objects/info/alternates" || exit
copy_changed_files() {
  git -C "$work/raw" read-tree "$2" &&
  git diff --name-only -z --no-renames --ignore-submodules=none --diff-filter="$3" "$base" "$head" -- >"$work/paths" &&
  mkdir "$work/$1" &&
  git -C "$work/raw" --attr-source="$no_attributes" -c core.attributesFile=/dev/null -c core.autocrlf=false -c core.symlinks=false \\
    checkout-index -z --stdin --prefix="$work/$1/" <"$work/paths"
}
mark_submodules() {
  local entry path old_mode new_mode old_commit new_commit
  git diff --raw -z --no-abbrev --no-renames --ignore-submodules=none "$base" "$head" -- >"$work/entries" || return
  while IFS= read -r -d '' entry && IFS= read -r -d '' path; do
    read -r old_mode new_mode old_commit new_commit _ <<<"\${entry#:}"
    if [ "$old_mode" = 160000 ]; then mark_submodule "$work/base/$path" "$old_commit" || return; fi
    if [ "$new_mode" = 160000 ]; then mark_submodule "$work/branch/$path" "$new_commit" || return; fi
  done <"$work/entries"
}
mark_submodule() { rmdir "$1" && echo "Subproject commit $2" >"$1"; } # Git leaves an empty folder for it.
copy_changed_files base "$base" a && copy_changed_files branch "$head" d && mark_submodules &&
find "$work/base" "$work/branch" -type f -exec chmod a-w {} +`;

// exec kills its program at a timeout, so Meld must outlive this script, which only waits for early failures.
// Branch comparisons open read-only copies: git difftool writes Meld's edits back into the checkout.
const OPEN_MELD = `command -v meld >/dev/null || { echo "Meld is not installed" >&2; exit 127; }
prepare=$1 seconds=$2
shift 2
work=$(mktemp -d) && work=$(realpath "$work") || exit
trap 'rm -rf "$work"' EXIT
log=$(mktemp) || exit
trap 'rm -rf "$work" "$log"' EXIT
if [ $# = 2 ]; then
  timeout "$seconds" bash -c "$prepare" prepare-copies "$work" "$@"
  code=$?
  if [ $code = 124 ]; then echo "Preparing the comparison took too long" >&2; fi
  if [ $code != 0 ]; then exit $code; fi
  set -- "$work/base" "$work/branch"
fi
setsid sh -c 'work=$1; shift; meld "$@"; code=$?; rm -rf "$work"; exit $code' open-meld "$work" "$@" </dev/null >"$log" 2>&1 &
sleep 1
if kill -0 $! 2>/dev/null; then
  trap 'rm -f "$log"' EXIT # Meld's own shell removes the copies when it closes.
  exit 0
fi
wait $!
code=$?
cat "$log" >&2
exit $code`;

// exec's own timeout would kill the script before it could remove its copies, so preparation must end first.
export const EXEC_TIMEOUT_MS = 120000;
const PREPARATION_SECONDS = 100;

// Without a base, Meld opens the checkout and compares it with its last commit.
export function meldCommand(root, base, seconds = PREPARATION_SECONDS) {
  return ["bash", ["-c", OPEN_MELD, "open-in-meld", PREPARE_COPIES, `${seconds}`, ...(base ? [base.commit, base.head] : [root])]];
}
