# petaltime: log how long each interactive zsh command runs.
# Writes to a RAM-backed file in $XDG_RUNTIME_DIR; the petaltime daemon saves it to disk.
# Commands starting with a space are not logged.
[[ -o interactive ]] || return 0
(( ${+__ST_LOADED} )) && return 0
typeset -g __ST_LOADED=1
zmodload zsh/datetime 2>/dev/null || return 0
typeset -g __st_log="${XDG_RUNTIME_DIR:-/tmp/petaltime-$UID}/petaltime/commands.log"
mkdir -p -m 700 "${__st_log:h}" 2>/dev/null
typeset -g __st_start="" __st_cmd=""

__st_preexec() {
    [[ $1 == ' '* ]] && { __st_start=""; return }
    __st_cmd=$1
    __st_start=${EPOCHREALTIME/[.,]/}
    __st_start=${__st_start[1,16]}
}

__st_precmd() {
    local ec=$?
    if [[ -n $__st_start ]]; then
        local end=${EPOCHREALTIME/[.,]/}
        end=${end[1,16]}
        local text=${__st_cmd//$'\n'/ ; }
        text=${text//$'\t'/ }
        # (>>|: also makes the file when you use `setopt noclobber`. Quiet when the folder is gone.)
        { print -r -- "$__st_start"$'\t'"$(( end - __st_start ))"$'\t'"$ec"$'\t'"${PWD//$'\t'/ }"$'\t'"$text" >>| "$__st_log" } 2>/dev/null
        __st_start=""
    fi
    return $ec
}

autoload -Uz add-zsh-hook
add-zsh-hook preexec __st_preexec
add-zsh-hook precmd __st_precmd
