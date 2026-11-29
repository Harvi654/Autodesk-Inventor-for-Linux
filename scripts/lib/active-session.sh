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

# A callback URL is passed on only in the form a sign-in redirect has:
# the adskidmgr: scheme, URL characters only, bounded length. Anything a
# web page could put together beyond that (spaces, quotes, control
# characters, very long arguments) is refused before it reaches Wine.
inv_callback_url_ok() {
    local u="${1:-}"
    [ ${#u} -le 8192 ] || return 1
    [[ "$u" =~ ^adskidmgr://[A-Za-z0-9._~:/?#@!\$\&\(\)\*\+,\;=%-]*$ ]]
}
