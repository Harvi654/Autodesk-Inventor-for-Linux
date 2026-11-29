#!/bin/bash
# Update this project: to the newest release (vX.Y.Z tag) when it was set up
# by get.sh, or "git pull" when you work on a branch (e.g. main).
#
# Only a tag signed by a key in scripts/lib/allowed_signers is used, and
# that list is read from the checkout being updated, before the fetch: a
# tag pushed with a stolen account but without the signing key is skipped.
#
#   bash scripts/update-project.sh

set -euo pipefail
cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.."
. scripts/lib/release-tags.sh
signers="$(mktemp)"
trap 'rm -f "$signers"' EXIT
cp scripts/lib/allowed_signers "$signers"

# the scripts chmod +x each other - not a change worth blocking an update for
git config core.fileMode false
git fetch --quiet --tags origin
if git symbolic-ref -q HEAD >/dev/null; then
    echo "    on branch $(git symbolic-ref --short HEAD): git pull"
    git pull --ff-only
else
    latest="$(newest_verified_tag . "$signers")"
    current="$(git describe --tags --match 'v*' --exact-match 2>/dev/null || git rev-parse --short HEAD)"
    if [ -z "$latest" ]; then
        echo "    no signed release found - staying at $current" >&2
        exit 1
    elif [ "$latest" = "$current" ]; then
        echo "    up to date ($current)"
    elif git merge-base --is-ancestor "$latest" HEAD 2>/dev/null; then
        echo "    staying at $current (the newest signed release, $latest, is older)"
    else
        git -c advice.detachedHead=false checkout --quiet "$latest"
        echo "    updated $current -> $latest"
    fi
fi
