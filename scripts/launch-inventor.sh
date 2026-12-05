#!/bin/bash
# Inventor's launcher under its old name: menu entries, ~/.local/bin/launch-inventor
# and commands written before launch.sh (2026-12-05) call it. The same as
#   bash scripts/launch.sh --product inventor [FILES...]
# (INV_APP=vault still starts Vault Explorer.)
exec bash "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/launch.sh" --product inventor "$@"
