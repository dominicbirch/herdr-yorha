// exec kills its program at a timeout, so Meld must outlive this script, which only waits for early failures.
// Branch comparisons open read-only copies: git difftool writes Meld's edits back into the checkout.
const OPEN_MELD = `command -v meld >/dev/null || { echo "Meld is not installed" >&2; exit 127; }
work=$(mktemp -d) || exit
base=$1 head=$2
copy_changed_files() {
  GIT_INDEX_FILE="$work/index" git read-tree "$2" &&
  git diff --name-only -z --no-renames --diff-filter="$3" "$base" "$head" >"$work/paths" &&
  mkdir "$work/$1" &&
  GIT_INDEX_FILE="$work/index" git -c core.symlinks=false checkout-index -z --stdin --prefix="$work/$1/" <"$work/paths" &&
  find "$work/$1" -type f -exec chmod a-w {} +
}
if [ $# = 2 ]; then
  if ! { copy_changed_files base "$base" a && copy_changed_files branch "$head" d; }; then
    rm -rf "$work"
    exit 1
  fi
  set -- "$work/base" "$work/branch"
fi
log=$(mktemp) || exit
setsid sh -c 'work=$1; shift; meld "$@"; code=$?; rm -rf "$work"; exit $code' open-meld "$work" "$@" </dev/null >"$log" 2>&1 &
sleep 1
if kill -0 $! 2>/dev/null; then code=0; else wait $!; code=$?; cat "$log" >&2; fi
rm -f "$log"
exit $code`;

// Meld's folder view includes untracked files, which suits uncommitted changes.
export function meldArguments(root, base) {
  return ["-c", OPEN_MELD, "open-in-meld", ...(base ? [base.commit, base.head] : [root])];
}
