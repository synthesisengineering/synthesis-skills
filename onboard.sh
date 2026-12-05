#!/bin/sh
# One command for the synthesis work system on a Mac:
#
#   curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh
#   curl -fsSL .../onboard.sh | sh -s -- workspace            # a workspace on a new Mac
#   curl -fsSL .../onboard.sh | sh -s -- --org-repo URL       # an organization member
#
# It keeps a source checkout at ~/.synthesis/v5/source. An update fetches the selected
# release and checks out that commit detached (SYNTHESIS_REF defaults to stable), then runs
# skills/synthesis-onboarding/scripts/setup.py with the arguments given. setup.py asks
# its questions on the terminal even though stdin is this pipe. With --dry-run it leaves
# that checkout alone: setup.py runs from a clone in a temporary folder, removed after.
set -eu
GIT_ALLOW_PROTOCOL=https
GIT_PROTOCOL_FROM_USER=0
export GIT_ALLOW_PROTOCOL GIT_PROTOCOL_FROM_USER
REF="${SYNTHESIS_REF:-stable}"
SRC="${SYNTHESIS_SOURCE:-$HOME/.synthesis/v5/source}"
REPO="https://github.com/synthesisengineering/synthesis-skills.git"
DRY_RUN=no
for arg in "$@"; do [ "$arg" = "--dry-run" ] && DRY_RUN=yes; done
# Prerequisites before anything is fetched, so a missing one is named and fixed rather than met as an error
# partway through (2026-10-30). On a Mac, git and python3 come with Apple's Command Line Tools: open Apple's
# installer, as Homebrew's does, and carry on when it finishes.
if [ "$(uname -s)" = Darwin ] && ! xcode-select -p >/dev/null 2>&1; then
  echo "synthesis: this Mac needs Apple's Command Line Tools, which provide git and python3."
  if [ "$DRY_RUN" = yes ]; then
    echo "synthesis: a dry run installs nothing; run without --dry-run to install them." >&2
    exit 1
  fi
  echo "synthesis: click Install in the window that opens; setup carries on by itself when they finish (Ctrl-C stops)."
  xcode-select --install >/dev/null 2>&1 || true
  waited=0
  until xcode-select -p >/dev/null 2>&1; do
    if [ "$waited" -ge 3600 ]; then
      echo "synthesis: the Command Line Tools are still missing; run this command again once they are installed." >&2
      exit 1
    fi
    sleep 5
    waited=$((waited + 5))
  done
fi
for tool in git python3; do
  command -v "$tool" >/dev/null 2>&1 || { echo "synthesis: $tool is missing; install it, then run this command again." >&2; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || {
  echo "synthesis: this python3 is $(python3 -V 2>&1); synthesis needs 3.9 or newer." >&2
  exit 1
}
if [ "$DRY_RUN" = yes ]; then
  TMP=$(mktemp -d "${TMPDIR:-/tmp}/synthesis-dry-run.XXXXXX")
  trap 'rm -rf "$TMP"' EXIT
  git clone --quiet --depth 1 --branch "$REF" "$REPO" "$TMP/source"
  status=0
  python3 "$TMP/source/skills/synthesis-onboarding/scripts/setup.py" "$@" || status=$?
  exit "$status"
fi
echo "synthesis: getting the $REF source into $SRC ..."  # a first clone is about 15 MB, with nothing else printed
keep_checkout() {
  echo "synthesis: $SRC: $1" >&2
  echo "synthesis: keep this checkout for your work. Set SYNTHESIS_SOURCE to a separate empty folder and run onboarding again." >&2
  exit 1
}
if [ -e "$SRC/.git" ] || [ -L "$SRC/.git" ]; then
  [ -d "$SRC/.git" ] && [ ! -L "$SRC/.git" ] || keep_checkout "this checkout uses a separate Git directory."
  origin=$(git -C "$SRC" remote get-url origin) || keep_checkout "its origin could not be read."
  case "${origin%/}" in "$REPO"|"${REPO%.git}") ;; *) keep_checkout "its origin is a different repository or transport." ;; esac
  changes=$(git --no-optional-locks -C "$SRC" status --porcelain=v1 --untracked-files=normal) || keep_checkout "Git could not read its work."
  [ -z "$changes" ] || keep_checkout "it contains staged, unstaged or untracked work."
  branch=$(git -C "$SRC" rev-parse --abbrev-ref HEAD) || keep_checkout "Git could not identify its current branch."
  case "$branch" in stable|main|HEAD) ;; *) keep_checkout "its current branch is $branch." ;; esac
  known=$(git -C "$SRC" for-each-ref --count=1 --contains=HEAD --format='%(refname)' refs/remotes/origin) ||
    keep_checkout "Git could not check the current commit."
  [ -n "$known" ] || keep_checkout "its current commit is outside the recorded upstream history."
  git -C "$SRC" fetch --quiet origin "$REF"
  git -C "$SRC" checkout --quiet --no-overwrite-ignore --detach FETCH_HEAD ||
    keep_checkout "Git could not switch safely to the selected release."
else
  mkdir -p "$(dirname "$SRC")"
  git clone --quiet --branch "$REF" "$REPO" "$SRC"
fi
exec python3 "$SRC/skills/synthesis-onboarding/scripts/setup.py" "$@"
