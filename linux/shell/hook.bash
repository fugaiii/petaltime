# petaltime: log how long each interactive bash command runs.
# Writes to a RAM-backed file in $XDG_RUNTIME_DIR; the petaltime daemon saves it to disk.
# Commands starting with a space (HISTCONTROL=ignorespace) are not logged.
[[ $- == *i* ]] || return 0
(( BASH_VERSINFO[0] >= 5 )) || return 0   # needs $EPOCHREALTIME (bash 5.0+)
[[ -n ${__ST_LOADED:-} ]] && return 0
__ST_LOADED=1
__st_dir="${XDG_RUNTIME_DIR:-/tmp/petaltime-$UID}/petaltime"
(umask 077; mkdir -p "$__st_dir") 2>/dev/null
__st_log="$__st_dir/commands.log"
__st_ready=0 __st_running=0 __st_start=0 __st_first="" __st_lasthist=""

__st_preexec() {
    # DEBUG trap: runs before every simple command; only the first one after a prompt counts.
    [[ $__st_ready == 1 ]] || return 0
    [[ $BASH_COMMAND == __st_* ]] && return 0
    __st_ready=0 __st_running=1
    __st_start=${EPOCHREALTIME/[.,]/}
    __st_first=$BASH_COMMAND
}

__st_precmd() {
    local ec=$?
    if [[ $__st_running == 1 ]]; then
        __st_running=0
        local end=${EPOCHREALTIME/[.,]/} h num text
        h=$(HISTTIMEFORMAT='' builtin history 1)
        [[ $h =~ ^[[:space:]]*([0-9]+)\*?[[:space:]]+(.*)$ ]] && num=${BASH_REMATCH[1]} text=${BASH_REMATCH[2]}
        if [[ $num != "$__st_lasthist" || $text == "$__st_first"* ]]; then
            # New history entry, or a repeat that ignoredups folded into the last one.
            # Otherwise the command started with a space, so it stays private.
            __st_lasthist=$num
            text=${text//$'\n'/ ; }
            text=${text//$'\t'/ }
            # (Quiet when the folder is gone, e.g. in a tmux that outlived your login.)
            { printf '%s\t%s\t%s\t%s\t%s\n' "$__st_start" "$((end - __st_start))" "$ec" "${PWD//$'\t'/ }" "$text" >> "$__st_log"; } 2>/dev/null
        fi
    fi
    return $ec
}

__st_arm() { __st_ready=1; }

__st_lasthist=$(HISTTIMEFORMAT='' builtin history 1 | sed -E 's/^ *([0-9]+).*/\1/')
trap '__st_preexec' DEBUG
if (( BASH_VERSINFO[0] > 5 || (BASH_VERSINFO[0] == 5 && BASH_VERSINFO[1] >= 1) )); then
    PROMPT_COMMAND=(__st_precmd "${PROMPT_COMMAND[@]+"${PROMPT_COMMAND[@]}"}" __st_arm)
else  # bash 5.0 runs only a plain-string PROMPT_COMMAND
    # shellcheck disable=SC2178,SC2128
    PROMPT_COMMAND="__st_precmd; ${PROMPT_COMMAND:+$PROMPT_COMMAND; }__st_arm"
fi
