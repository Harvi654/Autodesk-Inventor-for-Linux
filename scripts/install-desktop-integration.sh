#!/bin/bash
# Register the adskidmgr:// OAuth2 handler and an app-launcher entry
# (works with rofi/wofi/fuzzel/walker on Hyprland - anything reading .desktop files).
#
# Usage: bash scripts/install-desktop-integration.sh [--uninstall]
#
# Another product (INV_PRODUCT=autocad): "Autodesk AutoCAD <year>", see below.
# One entry per Inventor release ("Autodesk Inventor 2026", "... 2027"), each
# starting its own prefix, plus "Autodesk Vault <year>" when the Vault client
# is installed there. The sign-in handler and the file types are shared:
# .ipt/.iam/... open in the newest installed release, the others are offered
# under "Open with". --uninstall removes this release's entry; the shared
# parts go with the last one.

set -euo pipefail
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/lib/common.sh"

APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"
BIN="$HOME/.local/bin"
NAME="autodesk-inventor-$INV_YEAR"
MIME_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/mime"
MIME_XML="$MIME_DIR/packages/autodesk-inventor.xml"
# Inventor's file types: MIME type, pattern, description
INV_TYPES=(
    "application/x-autodesk-inventor-part|*.ipt|Autodesk Inventor part"
    "application/x-autodesk-inventor-assembly|*.iam|Autodesk Inventor assembly"
    "application/x-autodesk-inventor-drawing|*.idw|Autodesk Inventor drawing"
    "application/x-autodesk-inventor-presentation|*.ipn|Autodesk Inventor presentation"
    "application/x-autodesk-inventor-project|*.ipj|Autodesk Inventor project"
)

# entries of the other releases (autodesk-inventor-2027.desktop, ...)
other_entries() {
    local f
    for f in "$APPS"/autodesk-inventor-20[0-9][0-9].desktop; do
        [ -e "$f" ] && [ "$f" != "$APPS/$NAME.desktop" ] && echo "$f"
    done
    return 0
}

VNAME="autodesk-vault-$INV_YEAR"

# Another product (AutoCAD, ...): its own entry "Autodesk <product> <year>",
# started by launch.sh with its product and prefix, and the shared sign-in
# handler. No file types of its own yet (.dwg is only offered, as by
# Inventor's entry); Inventor's file types and Vault stay Inventor's.
if [ "$INV_PRODUCT" != inventor ]; then
    PNAME="autodesk-$INV_PRODUCT-$INV_YEAR"
    MAIN_EXE="$P_C/${INV_PRODUCT_EXE//\{year\}/$INV_YEAR}"
    if [ "${1:-}" = "--uninstall" ]; then
        rm -f "$APPS/$PNAME.desktop" "$ICONS/$PNAME.png"
        update-desktop-database "$APPS" 2>/dev/null || true
        for k in kbuildsycoca6 kbuildsycoca5; do command -v "$k" >/dev/null && { "$k" >/dev/null 2>&1 || true; break; }; done
        ok "removed $INV_PRODUCT_NAME $INV_YEAR from the app menu"
        exit 0
    fi
    if [ ! -f "$MAIN_EXE" ]; then
        warn "no $INV_PRODUCT_NAME $INV_YEAR in $INV_PREFIX - no app menu entry made"
        exit 0
    fi
    mkdir -p "$APPS" "$ICONS" "$BIN"
    removed="$(remove_wine_menu_entries)"
    [ "$removed" -eq 0 ] || ok "removed $removed Wine menu entries and file types of $INV_PREFIX"
    ln -sfn "$SCRIPTS_DIR/adskidmgr-callback.sh" "$BIN/adskidmgr-callback"
    cat > "$APPS/adskidmgr-handler.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Autodesk Identity Manager
Exec=$BIN/adskidmgr-callback %u
MimeType=x-scheme-handler/adskidmgr;
NoDisplay=true
EOF
    xdg-mime default adskidmgr-handler.desktop x-scheme-handler/adskidmgr 2>/dev/null || true
    ok "adskidmgr:// -> $(xdg-mime query default x-scheme-handler/adskidmgr)"
    ln -sfn "$SCRIPTS_DIR/launch.sh" "$BIN/winum-launch"
    python3 -I "$COMMON_DIR/exe-icon.py" "$MAIN_EXE" "$ICONS/$PNAME.png" >/dev/null 2>&1 \
        && ok "icon extracted from $(basename "$MAIN_EXE")" || warn "icon extraction failed"
    gtk-update-icon-cache -q -f -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true
    exe_lower="$(basename "$MAIN_EXE" | tr '[:upper:]' '[:lower:]')"
    cat > "$APPS/$PNAME.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=$INV_PRODUCT_NAME $INV_YEAR
GenericName=CAD Application
Comment=$INV_PRODUCT_NAME $INV_YEAR (Wine)
Exec=env INV_PREFIX=$(realpath -m "$INV_PREFIX") $BIN/winum-launch --product $INV_PRODUCT --year $INV_YEAR %F
MimeType=image/vnd.dwg;application/acad;image/x-dwg;image/vnd.dxf;
Icon=$PNAME
Terminal=false
Categories=Graphics;Engineering;
StartupWMClass=$exe_lower
Keywords=CAD;Autodesk;${INV_PRODUCT_NAME#Autodesk };
EOF
    update-desktop-database "$APPS" 2>/dev/null || true
    for k in kbuildsycoca6 kbuildsycoca5; do command -v "$k" >/dev/null && { "$k" >/dev/null 2>&1 || true; break; }; done
    ok "launcher entry: $APPS/$PNAME.desktop"
    exit 0
fi

# No entry for a release that is not installed (with no release given, a
# machine with only 2027 once got one for 2026 after an update)
if [ "${1:-}" != "--uninstall" ] && [ ! -f "$P_INV/Bin/Inventor.exe" ]; then
    warn "no Inventor $INV_YEAR in $INV_PREFIX - no app menu entry made (export INV_YEAR=... and INV_PREFIX=... for another one)"
    exit 0
fi

if [ "${1:-}" = "--uninstall" ]; then
    rm -f "$APPS/$NAME.desktop" "$ICONS/$NAME.png" "$ICONS/$NAME"-*.png "$APPS/$VNAME.desktop" "$ICONS/$VNAME.png"
    if [ -z "$(other_entries)" ]; then
        rm -f "$APPS/adskidmgr-handler.desktop" "$BIN/adskidmgr-callback" "$BIN/launch-inventor" "$MIME_XML"
        ok "removed (Inventor $INV_YEAR, and the shared sign-in handler and file types)"
    else
        # the file types now open in the newest release that is left
        newest="$(other_entries | sort | tail -1)"
        for t in "${INV_TYPES[@]}"; do xdg-mime default "$(basename "$newest")" "${t%%|*}" 2>/dev/null || true; done
        ok "removed Inventor $INV_YEAR (file types now open in $(basename "$newest" .desktop))"
    fi
    update-desktop-database "$APPS" 2>/dev/null || true
    update-mime-database "$MIME_DIR" 2>/dev/null || true
    for k in kbuildsycoca6 kbuildsycoca5; do command -v "$k" >/dev/null && { "$k" >/dev/null 2>&1 || true; break; }; done
    exit 0
fi

mkdir -p "$APPS" "$ICONS" "$BIN"
chmod +x "$SCRIPTS_DIR"/*.sh

# Entries Wine's menu builder made for this prefix (Autodesk's Start-menu
# shortcuts, file associations, the adskidmgr:// protocol - they start the
# programs without the launcher) and Wine's own registrations of
# .ipt/.iam/.idw/.ipn/.ipj; other Wine programs are left alone
# (remove_wine_menu_entries, lib/common.sh; migration 0011 does the same).
removed="$(remove_wine_menu_entries)"
[ "$removed" -eq 0 ] || ok "removed $removed Wine menu entries and file types of $INV_PREFIX"

# OAuth2 callback handler
ln -sfn "$SCRIPTS_DIR/adskidmgr-callback.sh" "$BIN/adskidmgr-callback"
cat > "$APPS/adskidmgr-handler.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Autodesk Identity Manager
Exec=$BIN/adskidmgr-callback %u
MimeType=x-scheme-handler/adskidmgr;
NoDisplay=true
EOF
xdg-mime default adskidmgr-handler.desktop x-scheme-handler/adskidmgr 2>/dev/null || true
ok "adskidmgr:// -> $(xdg-mime query default x-scheme-handler/adskidmgr)"

# Launcher + icon
ln -sfn "$SCRIPTS_DIR/launch-inventor.sh" "$BIN/launch-inventor"
# the program's own icon from Inventor.exe (Bin/idv.ico is Inventor View's)
ICO="$P_INV/Bin/idv.ico"
IM="$(command -v magick || command -v convert || true)"
if python3 -I "$COMMON_DIR/exe-icon.py" "$P_INV/Bin/Inventor.exe" "$ICONS/$NAME.png" >/dev/null 2>&1; then
    ok "icon extracted from Inventor.exe"
elif [ -n "$IM" ] && [ -f "$ICO" ]; then
    "$IM" "${ICO}[0]" -thumbnail 256x256 -flatten "$ICONS/$NAME.png" 2>/dev/null && ok "icon extracted" \
        || warn "icon extraction failed"
fi
gtk-update-icon-cache -q -f -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true
# Always with its prefix: without it the launcher would start the prefix from
# config.env - with several releases installed, maybe another one.
EXEC="env INV_PREFIX=$(realpath -m "$INV_PREFIX") $BIN/launch-inventor"
# File types: the files are OLE compound documents, so without this file
# managers call them "document" and offer an office suite. Sub-class of
# application/x-ole-storage: the file name decides, not the content sniffing.
mkdir -p "$MIME_DIR/packages"
# each type's own icon, as Inventor registered it (DefaultIcon); the program
# icon where none is found
declare -A TYPE_ICON=()
while read -r ext res _; do
    [ "$res" = ok ] && TYPE_ICON[$ext]="$NAME-$ext"
done < <(python3 -I "$COMMON_DIR/file-type-icons.py" "$WINEPREFIX" "$ICONS" "$NAME" ipt iam idw ipn ipj dwg 2>/dev/null || true)
gtk-update-icon-cache -q -f -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true
OWN_ICONS="${!TYPE_ICON[*]}"
{
    echo '<?xml version="1.0" encoding="UTF-8"?>'
    echo '<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">'
    for t in "${INV_TYPES[@]}"; do
        IFS='|' read -r mt pat desc <<<"$t"
        base=application/x-ole-storage; [ "$pat" = "*.ipj" ] && base=application/xml   # projects are XML
        ext="${pat#*.}"; icon="${TYPE_ICON[$ext]:-$NAME}"
        echo "  <mime-type type=\"$mt\"><comment>$desc</comment><sub-class-of type=\"$base\"/><icon name=\"$icon\"/><glob pattern=\"$pat\" weight=\"80\"/></mime-type>"
    done
    # .dwg keeps the system's type; only its icon becomes Inventor's DWG icon
    [ -n "${TYPE_ICON[dwg]:-}" ] && echo "  <mime-type type=\"image/vnd.dwg\"><icon name=\"${TYPE_ICON[dwg]}\"/></mime-type>"
    echo '</mime-info>'
} > "$MIME_XML"
update-mime-database "$MIME_DIR" 2>/dev/null || warn "update-mime-database not found - file types not registered"
MIMES="$(for t in "${INV_TYPES[@]}"; do printf '%s;' "${t%%|*}"; done)"
# .dwg (AutoCAD, also Inventor drawings): offered, but not made the default
MIMES+="image/vnd.dwg;application/acad;image/x-dwg;"
cat > "$APPS/$NAME.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Autodesk Inventor $INV_YEAR
GenericName=CAD Application
Comment=Autodesk Inventor Professional $INV_YEAR (Wine)
Exec=$EXEC %F
MimeType=$MIMES
Icon=$NAME
Terminal=false
Categories=Graphics;Engineering;3DGraphics;
StartupWMClass=inventor.exe
Keywords=CAD;3D;Modeling;Engineering;Inventor;Autodesk;
EOF
# Vault Explorer, when the Vault client is installed in this prefix
# (from its Create Installer, scripts/install.sh): same launcher with INV_APP=vault
VAULT_EXE="$(ls -d "$P_C/Program Files/Autodesk/Vault Client "*/Explorer/Connectivity.Vault.exe 2>/dev/null | tail -1 || true)"
if [ -n "$VAULT_EXE" ]; then
    python3 -I "$COMMON_DIR/exe-icon.py" "$VAULT_EXE" "$ICONS/$VNAME.png" >/dev/null 2>&1 \
        || warn "Vault icon extraction failed"
    gtk-update-icon-cache -q -f -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true
    cat > "$APPS/$VNAME.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Autodesk Vault $INV_YEAR
GenericName=Data Management
Comment=Autodesk Vault Explorer $INV_YEAR (Wine, Inventor $INV_YEAR prefix)
Exec=${EXEC/#env /env INV_APP=vault }
Icon=$VNAME
Terminal=false
Categories=Graphics;Engineering;
StartupWMClass=connectivity.vault.exe
Keywords=CAD;PDM;Vault;Autodesk;
EOF
    ok "launcher entry: $APPS/$VNAME.desktop"
else
    rm -f "$APPS/$VNAME.desktop" "$ICONS/$VNAME.png"
fi
update-desktop-database "$APPS" 2>/dev/null || true
# the file types open in the newest release; an older one is only offered
NEWEST="$( { other_entries; echo "$APPS/$NAME.desktop"; } | sort | tail -1)"
if [ "$NEWEST" = "$APPS/$NAME.desktop" ]; then
    for t in "${INV_TYPES[@]}"; do xdg-mime default "$NAME.desktop" "${t%%|*}" 2>/dev/null || true; done
fi
# KDE (Dolphin) reads its own cache of file types and apps
for k in kbuildsycoca6 kbuildsycoca5; do command -v "$k" >/dev/null && { "$k" >/dev/null 2>&1 || true; break; }; done
ok "launcher entry: $APPS/$NAME.desktop"
ok "file types: .ipt .iam .idw .ipn .ipj open in $(xdg-mime query default application/x-autodesk-inventor-part 2>/dev/null), own icons: ${OWN_ICONS:-none found}"
info "(a file manager that is open shows the new icons after a restart: close Dolphin, or nautilus -q)"
# A file manager from Flatpak runs in a sandbox that does not see the file
# types and icons registered above (opening files works through the portal).
# Its permissions are the user's to grant, so this only says how (checked in
# a VM with Dolphin from Flathub, 2026-12-05).
if command -v flatpak >/dev/null; then
    for fm in org.kde.dolphin org.gnome.Nautilus; do
        if flatpak info "$fm" >/dev/null 2>&1; then
            info "$fm is a Flatpak and does not see these icons; to let it (read-only):"
            info "  flatpak override --user --filesystem=xdg-data/mime:ro --filesystem=xdg-data/icons:ro $fm"
        fi
    done
fi

BROWSER_DEFAULT="$(xdg-settings get default-web-browser 2>/dev/null || true)"
info "Default browser (used for the Autodesk login): ${BROWSER_DEFAULT:-<not set - run: xdg-settings set default-web-browser firefox.desktop>}"
