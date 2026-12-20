#!/usr/bin/env bash
# Runs bash/zsh/fish interactively with the petaltime hook and checks what gets logged.
# Usage: tests/hooks_test.sh bash|zsh|fish
set -euo pipefail
SH=$1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export XDG_RUNTIME_DIR; XDG_RUNTIME_DIR=$(mktemp -d)
LOG=$XDG_RUNTIME_DIR/petaltime/commands.log
HOME_TMP=$(mktemp -d)

case $SH in
    bash) printf 'HISTCONTROL=ignoreboth\n. %s/linux/shell/hook.bash\n' "$ROOT" > "$HOME_TMP/rc"
          cmd=(bash --rcfile "$HOME_TMP/rc" -i) ;;
    zsh)  printf 'setopt HIST_IGNORE_SPACE NO_CLOBBER\n. %s/linux/shell/hook.zsh\n' "$ROOT" > "$HOME_TMP/.zshrc"
          export ZDOTDIR=$HOME_TMP; cmd=(zsh -i) ;;
    fish) cmd=(fish -i --no-config -C "source $ROOT/linux/shell/hook.fish") ;;
esac

{ sleep 2; echo; sleep 1; echo "sleep 1.1"; sleep 2; echo "false"; sleep 1; echo " echo secret"; sleep 1; echo "true"; sleep 1; echo "exit"; } \
    | script -qec "${cmd[*]@Q}" /dev/null >/dev/null 2>&1 || true

echo "--- $SH logged:"; cat "$LOG"
fail() { echo "FAIL: $*"; exit 1; }
grep -qP '^\d{16}\t(1[1-9]|[2-9]\d)\d{5}\t0\t[^\t]*\tsleep 1\.1$' "$LOG" || fail "sleep 1.1 not logged with ~1.1 s duration"
grep -qP '^\d{16}\t\d+\t1\t[^\t]*\tfalse$' "$LOG" || fail "false not logged with exit 1"
grep -qP '\ttrue$' "$LOG" || fail "true not logged"
grep -q secret "$LOG" && fail "a command starting with a space was logged"
echo "OK: $SH"
