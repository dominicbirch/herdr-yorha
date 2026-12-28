// exec kills its program at a timeout, so Meld must outlive this script, which only waits for early failures.
// Branch comparisons open read-only copies: git difftool writes Meld's edits back into the checkout.
const OPEN_MELD = `command -v meld >/dev/null || { echo "Meld is not installed" >&2; exit 127; }
work=$(mktemp -d) || exit
log="$work.log"
trap 'rm -rf "$work" "$log"' EXIT
trap 'echo "Preparing the comparison took too long" >&2; exit 1' TERM
base=$1 head=$2
copy_changed_files() {
  GIT_INDEX_FILE="$work/index" git read-tree "$2" &&
  git diff --name-only -z --no-renames --ignore-submodules=none --diff-filter="$3" "$base" "$head" >"$work/paths" &&
  mkdir "$work/$1" &&
  GIT_ATTR_SOURCE="$2" GIT_INDEX_FILE="$work/index" git -c core.symlinks=false checkout-index -z --stdin --prefix="$work/$1/" <"$work/paths"
}
# Git leaves an empty folder where a submodule was. Raw entries are ":<old mode> <new mode> <old commit> <new commit> <status>", then the path.
mark_submodules() {
  local entry path old_mode new_mode old_commit new_commit
  git diff --raw -z --no-abbrev --no-renames --ignore-submodules=none "$base" "$head" >"$work/entries" || return
  while IFS= read -r -d '' entry && IFS= read -r -d '' path; do
    read -r old_mode new_mode old_commit new_commit _ <<<"\${entry#:}"
    if [ "$old_mode" = 160000 ]; then mark_submodule "$work/base/$path" "$old_commit" || return; fi
    if [ "$new_mode" = 160000 ]; then mark_submodule "$work/branch/$path" "$new_commit" || return; fi
  done <"$work/entries"
}
mark_submodule() { rmdir "$1" && echo "Subproject commit $2" >"$1"; }
if [ $# = 2 ]; then
  copy_changed_files base "$base" a && copy_changed_files branch "$head" d && mark_submodules || exit 1
  find "$work/base" "$work/branch" -type f -exec chmod a-w {} + || exit 1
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

// exec's own timeout would kill the script before it could remove its copies, so this one must end first.
export const EXEC_TIMEOUT_MS = 120000;
const PREPARATION_SECONDS = 100;

// Meld's folder view includes untracked files, which suits uncommitted changes.
export function meldCommand(root, base, seconds = PREPARATION_SECONDS) {
  return ["timeout", [`${seconds}`, "bash", "-c", OPEN_MELD, "open-in-meld", ...(base ? [base.commit, base.head] : [root])]];
}
