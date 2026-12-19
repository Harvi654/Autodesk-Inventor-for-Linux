#!/bin/bash
# Collect what is needed to look into a problem into one text file, with
# e-mail addresses, sign-in tokens and your user name removed.
#
#   bash scripts/report.sh            newest Inventor log
#   bash scripts/report.sh --install  newest installation log instead
#
# Writes ~/inventor-report-<date>.txt. Read it before you send it anywhere.

set -uo pipefail
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/lib/common.sh"

KIND=inventor
[ "${1:-}" = --install ] && KIND=install
OUT="$HOME/inventor-report-$(date +%Y%m%d-%H%M%S).txt"
LINES="${INV_REPORT_LINES:-250}"

section() { printf '\n===== %s =====\n' "$*"; }
run() { "$@" 2>&1 || true; }

# "line (x N)" instead of N identical lines in a row
fold_repeats() {
    awk 'function out() { if (n > 1) printf "%s   (x %d)\n", prev, n; else if (n) print prev }
         $0 == prev { n++; next } { out(); prev = $0; n = 1 } END { out() }'
}

collect() {
    section "inventor-on-linux"
    run git -C "$PROJECT_DIR" log -1 --format='%h %cd %s' --date=short
    git -C "$PROJECT_DIR" status --porcelain --untracked-files=no 2>/dev/null | sed 's/^/changed: /'

    section "System"
    echo "distribution: $(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-?}")"
    echo "kernel:       $(uname -r)"
    echo "desktop:      ${XDG_CURRENT_DESKTOP:-?} (${XDG_SESSION_TYPE:-?})"
    command -v hyprctl >/dev/null && echo "hyprland:     $(hyprctl version 2>/dev/null | head -1)"
    command -v Xwayland >/dev/null && echo "xwayland:     $(pacman -Q xorg-xwayland 2>/dev/null)"
    if command -v hyprctl >/dev/null; then
        if grep -qs "hyprland-inventor" "${XDG_CONFIG_HOME:-$HOME/.config}"/hypr/*; then
            echo "window rules: in the Hyprland config"
        else
            echo "window rules: NOT found in ~/.config/hypr (see README, "Hyprland window rules")"
        fi
    fi
    if [ -e /dev/ntsync ]; then echo "ntsync:       yes"; else echo "ntsync:       no (/dev/ntsync missing)"; fi
    echo "cpu:          $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ //')"
    echo "memory:       $(free -g | awk '/^Mem:/{print $2 " GB"}')"
    echo "free disk:    $(df -h --output=avail "$HOME" | tail -1 | tr -d ' ') in home"

    section "GPU"
    command -v lspci >/dev/null && lspci | grep -Ei 'vga|3d|display'
    if command -v vulkaninfo >/dev/null; then
        vulkaninfo --summary 2>/dev/null | grep -E 'deviceName|driverName|driverInfo|apiVersion' | sed 's/^\s*//'
    else
        echo "(vulkaninfo not installed: sudo pacman -S vulkan-tools)"
    fi
    pacman -Q 2>/dev/null | grep -E '^(nvidia|lib32-nvidia|vulkan-radeon|vulkan-intel|mesa|lib32-mesa) ' || true
    [ -n "$INV_GPU" ] && echo "INV_GPU=$INV_GPU"

    section "Wine"
    echo "wine: $(wine --version 2>/dev/null) - $INV_WINE_ACTIVE${INV_WINE_DIR:+ ($(basename "$INV_WINE_DIR"))}${INV_WINE_OUTDATED:+, outdated=$INV_WINE_OUTDATED} (INV_WINE=$INV_WINE)"
    echo "system wine: $(/usr/bin/wine --version 2>/dev/null) ($(pacman -Qo /usr/bin/wine 2>/dev/null | awk '{print $(NF-1), $NF}'))"
    local wv root
    wv="$(wine_version)"
    root="$(dirname "$(dirname "$(readlink -f "$(command -v wine)")")")"
    if [ -n "$(wine_winum_name)" ]; then
        echo "fixes: in $(wine_winum_name) (pinned: $INV_WINE_NAME)"
        sed -n '/^patches/,/^$/p' "$root/BUILDINFO" 2>/dev/null
    elif [ -f "$root/BUILDINFO" ]; then
        echo "fixes: in this project's former build $(sed -n 's/^name: *//p' "$root/BUILDINFO" | head -1) (pinned now: $INV_WINE_NAME)"
    else
        echo "fixes: none - Wine $wv is not winum"
    fi

    section "Prefix"
    echo "prefix: $WINEPREFIX ($(du -sh "$WINEPREFIX" 2>/dev/null | cut -f1))"
    echo "Inventor.exe: $(inv_file_version "$P_INV/Bin/Inventor.exe")"
    [ -d "$P_ADDINS_OFF" ] && echo "add-ins off: $(find "$P_ADDINS_OFF" -maxdepth 1 -iname '*.addin' -printf '%f ' 2>/dev/null)"
    for f in "$PROJECT_DIR/config.env" "${XDG_CONFIG_HOME:-$HOME/.config}/inventor-on-linux/config.env"; do
        [ -f "$f" ] && { echo "config ($f):"; grep -vE '^\s*(#|$)' "$f" | sed 's/^/  /'; }
    done

    local log
    log="$(ls -t "$LOGDIR/$KIND-"*.log 2>/dev/null | head -1)"
    section "Log: ${log:-none} (last $LINES lines)"
    [ -n "$log" ] && grep -avE '^info:  +([A-Za-z0-9_]+ *: [0-9]+|VK_[A-Za-z0-9_]+:)$' "$log" | fold_repeats | tail -n "$LINES"
    if [ "$KIND" = inventor ] && [ -n "$log" ]; then
        section "Log: errors and crashes (whole file)"
        grep -nE 'X Error|Unhandled exception|page fault|wine: |backtrace|FailFast|err:seh|Assertion|fatal' "$log" | tail -40
    fi
    # the prefix migrations the launcher runs before the program (a failed
    # step stops the start with "Updating the ... prefix failed")
    # The launcher writes a block at every start; blocks that only say "up to
    # date" are left out, so a failed step is not pushed out by later starts.
    if [ -f "$LOGDIR/setup-wine.log" ]; then
        section "Log: $LOGDIR/setup-wine.log (prefix setup and migrations, last 60 lines)"
        awk '
            function flush() { if (blk != "" && !(lines == 1 && utd)) printf "%s", blk; blk = ""; lines = 0; utd = 0 }
            /^=== .* prefix migrations / { flush(); blk = $0 "\n"; inblk = 1; next }
            !inblk { print; next }
            { blk = blk $0 "\n"; lines++; if ($0 ~ /is up to date - nothing to do/) utd = 1 }
            END { flush() }
        ' "$LOGDIR/setup-wine.log" | tail -n 60
    fi
}

# e-mails, bearer/OAuth tokens, long hex/base64 strings, URL query strings,
# user name and home folder
clean() {
    sed -E \
        -e "s#$HOME#~#g" \
        -e "s/\\b$USER\\b/<user>/g" \
        -e 's/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/<email>/g' \
        -e 's/(Bearer|Basic) +[^ ",]+/\1 <removed>/Ig' \
        -e 's/((access|refresh|id|auth)_?token|client_secret|password)([":= ]+)[^ ",&]+/\1\3<removed>/Ig' \
        -e 's#(https?://[^ ?"]*)\?[^ "]*#\1?<query removed>#g' \
        -e 's/[A-Za-z0-9_-]{24,}\.[A-Za-z0-9_-]{24,}(\.[A-Za-z0-9_-]+)?/<token>/g' \
    | perl -pe 's/(?=[A-Za-z0-9+=_-]*[0-9])(?=[A-Za-z0-9+=_-]*[A-Za-z])[A-Za-z0-9+=_-]{40,}/<long string>/g'
}

collect | clean > "$OUT"
ok "report: $OUT ($(wc -l < "$OUT") lines)"
info "Please read it before sending - it should contain nothing private."
