# The running Inventor session, for the adskidmgr:// sign-in callback.
#
# launch-inventor.sh writes the file, adskidmgr-callback.sh (started by the
# browser, without our environment) reads it. Line 1: the prefix; line 2:
# the folder of the wine binary the session runs on, so the callback talks
# to the same wineserver (a test runtime with INV_WINE=system included).
#
# The file lives in XDG_RUNTIME_DIR (per user, mode 0700). Without it, in
# the user's cache folder - never in /tmp, where another local user could
# create the file first and point the callback at another prefix.

inv_active_session_file() {
    if [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -d "$XDG_RUNTIME_DIR" ] && [ -O "$XDG_RUNTIME_DIR" ]; then
        echo "$XDG_RUNTIME_DIR/inventor-on-linux.prefix"
    else
        echo "${XDG_CACHE_HOME:-$HOME/.cache}/inventor-on-linux/active-session"
    fi
}

inv_write_active_session() {   # PREFIX WINE_BIN_DIR
    local f
    f="$(inv_active_session_file)"
    mkdir -p "$(dirname "$f")"
    printf '%s\n%s\n' "$1" "$2" > "$f"
}

# A callback URL is passed on only when it is an adskidmgr: URL (scheme in
# any case) without control characters, at most 8192 long. It
# goes to Wine as one argument, never through a shell, so other characters
# do no harm; the first, stricter version (URL characters only) refused
# real sign-in callbacks (issue #53, 2026-12-01).
inv_callback_url_ok() {
    local u="${1:-}"
    [ -n "$u" ] && [ ${#u} -le 8192 ] || return 1
    [[ "${u,,}" == adskidmgr:* ]] || return 1
    ! [[ "$u" =~ [[:cntrl:]] ]]
}

# For the log of a refused callback: what was wrong, never the URL itself
# (it carries the sign-in code).
inv_callback_url_problem() {
    local u="${1:-}" bad
    [ -n "$u" ] || { echo "empty"; return; }
    [ ${#u} -le 8192 ] || { echo "longer than 8192 characters"; return; }
    [[ "${u,,}" == adskidmgr:* ]] || { echo "scheme '${u%%:*}' is not adskidmgr" | cut -c1-80; return; }
    bad="$(printf '%s' "$u" | LC_ALL=C tr -dc '[:cntrl:]' | LC_ALL=C od -An -c | tr -s ' ' | head -c 80)"
    echo "control characters:${bad}"
}
