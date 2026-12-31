#!/bin/sh
PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [ "$1" = --focus ]; then
    unset TMUX TMUX_PANE
    # A restarted server can reuse pane IDs.
    if [ "$(tmux display-message -p -t "$2" '#{pid}-#{pane_pid}')" = "$3" ]; then
        session=$(tmux display-message -p -t "$2" '#{session_id}')
        # Prefer a client already showing this session, then the most recent one.
        tty=$(tmux list-clients -F '#{client_activity} #{client_tty} #{session_id}' |
            sort -rn | awk -v id="$session" 'NR==1 {fallback=$2} $3==id {print $2; exit} END {if (NR && $3!=id) print fallback}')
        if [ -n "$tty" ]; then
            tmux switch-client -c "$tty" -t "$session" \; select-window -t "$2" \; select-pane -t "$2"
        fi
    fi
    /usr/bin/osascript - "$tty" <<'APPLESCRIPT' || /usr/bin/open -a iTerm
on run argv
    set targetTTY to item 1 of argv
    tell application "iTerm2"
        activate
        repeat with w in windows
            repeat with t in tabs of w
                repeat with s in sessions of t
                    if tty of s is targetTTY then
                        select w
                        select t
                        select s
                        return
                    end if
                end repeat
            end repeat
        end repeat
    end tell
end run
APPLESCRIPT
    exit
fi
