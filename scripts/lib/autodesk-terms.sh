# Autodesk's terms before anything is installed (sourced by install.sh).
#
# On Windows, Autodesk's installer (ODIS) shows Autodesk's License and
# Services Agreement before installing and goes on only after "I agree to
# the Terms of Use" is ticked; its link opens AUTODESK_TERMS_URL. This
# installer runs Autodesk's packages directly, so it asks the same here:
# once per prefix, recorded in <prefix>/.inventor-on-linux/autodesk-terms.
# The terms' text is not copied into this repository - only linked.
#
#   autodesk_terms_gate PREFIX ACCEPTED
#     ACCEPTED=1  --accept-autodesk-terms (unattended runs, the GUI's tick box)
#     ACCEPTED=0  ask on the terminal; without a terminal (INV_NONINTERACTIVE
#                 or no tty on stdin) stop and say how to accept
#   Returns 0 when the terms are accepted (now or earlier in this prefix).

AUTODESK_TERMS_URL="https://www.autodesk.com/company/terms-of-use/en/general-terms"

autodesk_terms_record() {   # PREFIX -> path of the record
    printf '%s/.inventor-on-linux/autodesk-terms\n' "$1"
}

autodesk_terms_accepted() {   # PREFIX -> 0 when accepted earlier in it
    [ -s "$(autodesk_terms_record "$1")" ]
}

autodesk_terms_text() {
    printf '\n'
    info "Autodesk software is installed under Autodesk's terms - the License and Services"
    info "Agreement and the Terms of Use, which Autodesk's own installer shows before installing:"
    info "  $AUTODESK_TERMS_URL"
    info "(choose your country on that page; product-specific Special Terms are linked there)."
}

autodesk_terms_gate() {
    local prefix="$1" accepted="${2:-0}" how answer rec
    if autodesk_terms_accepted "$prefix"; then
        info "Autodesk's terms: accepted for this prefix on $(sed -n 's/^date=//p' "$(autodesk_terms_record "$prefix")")"
        return 0
    fi
    if [ "$accepted" = 1 ]; then
        autodesk_terms_text
        how=option
        info "accepted with --accept-autodesk-terms"
    elif [ -n "${INV_NONINTERACTIVE:-}" ] || [ ! -t 0 ]; then
        autodesk_terms_text
        err "nothing is installed without agreeing to Autodesk's terms."
        err "Read them at the link above; to agree, run the same command with --accept-autodesk-terms."
        return 1
    else
        # The question goes straight to the terminal: install.sh's output
        # runs through tee and often through the user's own grep or less,
        # where a prompt without a newline stays unseen.
        local tty=/dev/stdout
        if ( : >/dev/tty ) 2>/dev/null; then tty=/dev/tty; fi
        {
            autodesk_terms_text
            printf '\n    Do you agree to these terms?\n'
            printf '    Type yes and press Enter to agree and install (anything else stops): '
        } > "$tty"
        IFS= read -r answer || answer=
        case "${answer,,}" in
            yes) how=prompt ;;
            *) err "not agreed (answer: ${answer:-empty}) - nothing was installed"; return 1 ;;
        esac
    fi
    rec="$(autodesk_terms_record "$prefix")"
    mkdir -p "${rec%/*}"
    printf 'date=%s\nurl=%s\nhow=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$AUTODESK_TERMS_URL" "$how" > "$rec.tmp"
    mv -f "$rec.tmp" "$rec"
    ok "Autodesk's terms accepted - recorded in $rec"
}
