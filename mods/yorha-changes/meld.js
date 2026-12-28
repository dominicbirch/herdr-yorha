// exec kills its program at a timeout, so Meld must outlive this script, which only waits for early failures.
// Branch comparisons open read-only copies: git difftool writes Meld's edits back into the checkout.
const OPEN_MELD = `command -v meld >/dev/null || { echo "Meld is not installed" >&2; exit 127; }
work=$(mktemp -d) || exit
log="$work.log"
trap 'rm -rf "$work" "$log"' EXIT
base=$1 head=$2
copy_changed_files() {
  GIT_INDEX_FILE="$work/index" git read-tree "$2" &&
  git diff --name-only -z --no-renames --ignore-submodules=none --diff-filter="$3" "$base" "$head" >"$work/paths" &&
  mkdir "$work/$1" &&
  GIT_ATTR_SOURCE="$2" GIT_INDEX_FILE="$work/index" git -c core.symlinks=false checkout-index -z --stdin --prefix="$work/$1/" <"$work/paths" &&
  GIT_INDEX_FILE="$work/index" git ls-files --stage -z | tr "\\0" "\\n" >"$work/entries" || return
  # Git leaves an empty folder where a submodule was.
  while IFS="$tab" read -r entry path; do
    case $entry in 160000*) ;; *) continue ;; esac
    commit=\${entry#* }
    rmdir "$work/$1/$path" 2>/dev/null && echo "Subproject commit \${commit%% *}" >"$work/$1/$path"
  done <"$work/entries"
  find "$work/$1" -type f -exec chmod a-w {} +
}
tab=$(printf '\\t')
if [ $# = 2 ]; then
  copy_changed_files base "$base" a && copy_changed_files branch "$head" d || exit 1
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

// Meld's folder view includes untracked files, which suits uncommitted changes.
export function meldArguments(root, base) {
  return ["-c", OPEN_MELD, "open-in-meld", ...(base ? [base.commit, base.head] : [root])];
}
