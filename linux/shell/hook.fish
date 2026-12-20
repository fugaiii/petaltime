# petaltime: log how long each interactive fish command runs.
# Writes to a RAM-backed file in $XDG_RUNTIME_DIR; the petaltime daemon saves it to disk.
# Commands starting with a space are not logged.
status is-interactive; or exit 0
set -q __st_loaded; and exit 0
set -g __st_loaded 1
set -l __st_base (set -q XDG_RUNTIME_DIR; and echo $XDG_RUNTIME_DIR; or echo /tmp/petaltime-(id -u))
set -g __st_log $__st_base/petaltime/commands.log
mkdir -p -m 700 (dirname $__st_log) 2>/dev/null

function __st_postexec --on-event fish_postexec
    set -l ec $status
    set -l cmd $argv[1]
    string match -q -- ' *' $cmd; and return
    test -z "$cmd"; and return
    set -l dur_ms $CMD_DURATION
    set -l end (date +%s%6N)
    set -l start (math "$end - $dur_ms * 1000")
    set -l text (string join ' ; ' -- (string split \n -- $cmd))
    set text (string replace -a \t ' ' -- $text)
    test -d (dirname $__st_log); or return      # (gone, e.g. in a tmux that outlived your login)
    printf '%s\t%s\t%s\t%s\t%s\n' $start (math "$dur_ms * 1000") $ec (string replace -a \t ' ' -- $PWD) $text >> $__st_log
end
