# Release tags (v*) that verify against a trusted signers file.
#
# newest_verified_tag REPO SIGNERS: the newest v* tag in REPO whose SSH
# signature verifies against SIGNERS ("" when none does). A newer tag that
# does not verify is named on stderr and skipped. Needs ssh-keygen
# (openssh), which git uses to check SSH signatures.

newest_verified_tag() {
    local repo="$1" signers="$2" t
    command -v ssh-keygen >/dev/null || {
        printf 'ERROR: ssh-keygen is missing - install openssh (it checks the release signatures)\n' >&2
        return 1
    }
    for t in $(git -C "$repo" tag -l 'v*' --sort=-v:refname); do
        if git -C "$repo" -c gpg.ssh.allowedSignersFile="$signers" verify-tag "$t" >/dev/null 2>&1; then
            echo "$t"
            return 0
        fi
        printf 'WARN: release tag %s is not signed by a known key - skipped\n' "$t" >&2
    done
    return 0
}
