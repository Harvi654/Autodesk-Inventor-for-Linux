#!/bin/bash
# xdg-mime handler for adskidmgr:// - the browser calls this after Autodesk SSO login.
# Passes the OAuth2 code to the RUNNING Identity Manager by starting a short-lived
# client instance. Never kill wineserver here: that would end the Inventor session.

SCRIPTS_LIB="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/lib"
. "$SCRIPTS_LIB/active-session.sh"

# The browser starts this without any of our environment: use the prefix and
# the Wine that launch-inventor.sh recorded for the running session (e.g. a
# test prefix, or a test runtime with INV_WINE=system).
ACTIVE="$(inv_active_session_file)"
SESSION_WINE=""
if [ -s "$ACTIVE" ]; then
    { read -r _prefix; read -r SESSION_WINE; } < "$ACTIVE"
    if [ -z "${INV_PREFIX:-}" ] && [ -n "$_prefix" ]; then
        INV_PREFIX="$_prefix"
        export INV_PREFIX
    fi
fi
source "$SCRIPTS_LIB/common.sh"
if [ -n "$SESSION_WINE" ] && [ -x "$SESSION_WINE/wine" ] && [ -x "$SESSION_WINE/wineserver" ]; then
    PATH="$SESSION_WINE:$PATH"
    export PATH WINE="$SESSION_WINE/wine" WINESERVER="$SESSION_WINE/wineserver" WINELOADER="$SESSION_WINE/wine"
fi

if ! inv_callback_url_ok "${1:-}"; then
    echo "$(date '+%F %T') callback refused: $(inv_callback_url_problem "${1:-}") (${#1} characters)" >>"$LOGDIR/adskidmgr-callback.log"
    exit 1
fi
_shown="${1%%[?#]*}"
echo "$(date '+%F %T') callback (prefix $WINEPREFIX, $(command -v wine)): ${_shown:0:40}..." >>"$LOGDIR/adskidmgr-callback.log"

# Make sure the AdOAuth2Code event file exists for every running server instance
shopt -s nullglob
for f in "$IDSDK_IPC_ROOT"/*/IDSDKQuit-v2-*; do
    dir="$(dirname "$f")"
    pid="${f##*IDSDKQuit-v2-}"
    [[ "$pid" =~ ^[0-9]+$ ]] || continue
    [ -f "$dir/AdOAuth2Code-$pid" ] || head -c 24 /dev/zero | { printf '\x01'; tail -c 23; } > "$dir/AdOAuth2Code-$pid"
done

wine 'C:\Program Files\Autodesk\AdskIdentityManager\Current\AdskIdentityManager.exe' "$1" \
    >>"$LOGDIR/adskidmgr-callback.log" 2>&1 &
