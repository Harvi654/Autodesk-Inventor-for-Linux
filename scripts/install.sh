#!/bin/bash
# Install Autodesk Inventor on Linux in one go, from Autodesk's own downloads.
#
#   bash scripts/install.sh DOWNLOAD [UPDATE ...]
#
#   DOWNLOAD  what Autodesk's "Browser download" gave you: the .exe file(s)
#             (all parts, e.g. ..._db_001_002.exe ..._db_002_002.exe), or the
#             folder they are in, or an already unpacked install image, or
#             a Create Installer download (Create_Installer_...exe): it is
#             run under Wine to download and build the image first
#   UPDATE    optional update downloads (e.g. Inventor_2026.4_Update.exe);
#             the updates an image made with Autodesk's Create Installer
#             carries (<folder>/Inventor_<release>_Update.exe) are installed
#             after it on their own, as Autodesk's Setup.exe does
#
# Steps (each can be rerun - finished work is skipped):
#   1. system packages (pacman / apt / dnf)                 phase0-setup.sh
#   2. winum (vanilla Wine + winum's patches, a release      get-wine.sh
#      downloaded to ~/.local/share/inventor-on-linux;
#      INV_WINE=system: the Wine in PATH is used as it is)
#   3. unpack the downloads
#   4. install Inventor, Content Center libraries,          install-from-image.py
#      DWG TrueView, Electrical Catalog Browser (as ODIS)
#   5. install the updates
#   6. Wine settings, DXVK, WebView2, fonts, isolation      finish-install.sh
#   7. app-launcher entry and the browser-login handler     install-desktop-integration.sh
#
# Options:
#   --product NAME     the product (a profile in scripts/profiles/); without it
#                      the downloads tell (Create Installer code, image), else
#                      Inventor
#   --prefix DIR       Wine prefix (default ~/.wine-inventor<year>, for another
#                      product ~/.wine-<product><year>; the year comes
#                      from the download names, or INV_YEAR=2027)
#   --no-content       leave out the Content Center libraries (about 7.5 GB)
#   --no-trueview      leave out DWG TrueView (installed with Inventor on Windows)
#   --no-electrical    leave out the Electrical Catalog Browser (likewise)
#   --with-electrical  install it (the default; kept for older command lines)
#   --skip-packages    don't install system packages (already there)
#   --skip-wine        don't install/check Wine
#   --no-desktop       no app-launcher entry (e.g. for a test prefix)
#   --no-image-updates leave out the updates the image carries
#   --media-dir DIR    where downloads are unpacked and Create Installer builds
#                      its image (default ~/.cache/inventor-on-linux/media;
#                      INV_MEDIA_DIR does the same) - a disk with room
#   --accept-autodesk-terms  agree to Autodesk's terms without the question
#                      (unattended runs); otherwise the installer asks once
#
# Autodesk software is installed under Autodesk's terms (License and Services
# Agreement, Terms of Use), as Autodesk's own installer asks on Windows:
# https://www.autodesk.com/company/terms-of-use/en/general-terms
#
# A log of everything is written to logs/install-<date>.log.

set -Eeuo pipefail
_INV_FOR_INSTALL=1   # chooses its target itself, not the installed release (common.sh)
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/lib/common.sh"

_ORIG_ARGS=("$@")
PREFIX="$INV_PREFIX"
PREFIX_GIVEN=0
MEDIA_DIR="" PRODUCT_OPT="" APP_OPTS=() SKIP_PKG=0 SKIP_WINE=0 NO_DESKTOP=0 NO_IMAGE_UPDATES=0 ACCEPT_TERMS=0 ARGS=()
while [ $# -gt 0 ]; do
    case "$1" in
        --prefix)
            [ $# -ge 2 ] || die "--prefix needs a folder"
            PREFIX="$2"; PREFIX_GIVEN=1; shift ;;
        --product)
            [ $# -ge 2 ] || die "--product needs a name (scripts/profiles/: inventor, autocad, ...)"
            PRODUCT_OPT="$2"; shift ;;
        --no-content) APP_OPTS+=(--no-content) ;;
        --no-trueview) APP_OPTS+=(--no-app dwgtrueview) ;;
        --no-electrical) APP_OPTS+=(--no-app aceinvaddin) ;;
        --with-electrical) APP_OPTS+=(--include-app aceinvaddin) ;;
        --skip-packages) SKIP_PKG=1 ;;
        --skip-wine) SKIP_WINE=1 ;;
        --no-desktop) NO_DESKTOP=1 ;;
        --no-image-updates) NO_IMAGE_UPDATES=1 ;;
        --media-dir)
            [ $# -ge 2 ] || die "--media-dir needs a folder"
            MEDIA_DIR="$2"; shift ;;
        --accept-autodesk-terms) ACCEPT_TERMS=1 ;;
        # the header comment up to the log line, however long it grows
        -h|--help) sed -n '2,/^# A log of everything/p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        -*) die "unknown option: $1 (see --help)" ;;
        *) ARGS+=("$1") ;;
    esac
    shift
done
# Which product this run installs: --product, else what the downloads are
# for (scripts/lib/target.py, by the product profiles: a Create Installer by
# its code, an unpacked image by its manifest/app.*.xml, Inventor's file
# names), else INV_PRODUCT (Inventor by default). A product other than the
# one common.sh was loaded for restarts this script with INV_PRODUCT set, so
# its prefix, release and update come from its profile (common.sh).
# Only Inventor is installed for users; another product's download stops
# here, before anything is installed (an unpacked AutoCAD image used to go
# into an Inventor prefix), until its prefix setup is part of the core
# (shared-installer-plan.md, "One core, many products"). For working on it:
# INV_EXPERIMENTAL_PRODUCTS=1 installs its image and stops before the setup.
tgt_product=""
if [ ${#ARGS[@]} -gt 0 ]; then
    rc=0; tgt="$(python3 -I "$COMMON_DIR/target.py" product "${ARGS[@]}" 2>&1)" || rc=$?
    case "$rc" in
        0)  IFS=$'\t' read -r tgt_product _ <<< "$tgt" ;;
        1)  ;;
        2)  die "$tgt - install one at a time" ;;
        *)  die "could not tell the product of the downloads: $tgt" ;;
    esac
fi
if [ -n "$PRODUCT_OPT" ] && [ -n "$tgt_product" ] && [ "$PRODUCT_OPT" != "$tgt_product" ]; then
    die "--product $PRODUCT_OPT, but the download is $tgt_product's - give one product's download"
fi
want_product="${PRODUCT_OPT:-${tgt_product:-$INV_PRODUCT}}"
if [ "$want_product" != inventor ]; then
    want_vals="$(python3 -I "$COMMON_DIR/profile.py" install-shell "$want_product" 2>/dev/null || true)"
    want_name="$(printf '%s\n' "$want_vals" | sed -n "s/^INV_PRODUCT_NAME=//p" | tr -d "'")"
    want_status="$(printf '%s\n' "$want_vals" | sed -n "s/^INV_PRODUCT_STATUS=//p" | tr -d "'")"
    if [ "$want_status" != supported ] && [ "$want_status" != beta ] && [ -z "${INV_EXPERIMENTAL_PRODUCTS:-}" ]; then
        die "the download is ${want_name:-$want_product} - it gets its own prefix, and this installer's path for it is not finished yet (README, Plans); nothing was installed"
    fi
fi
if [ "$want_product" != "$INV_PRODUCT" ]; then
    [ -z "${_INV_PRODUCT_DETECTED:-}" ] || die "the product changed twice ($INV_PRODUCT, $want_product) - give --product"
    info "the downloads are for $want_product"
    exec env INV_PRODUCT="$want_product" _INV_PRODUCT_DETECTED=1 bash "$0" "${_ORIG_ARGS[@]}"
fi
# the product's short name in messages: Inventor, AutoCAD, ...
P_NAME="${INV_PRODUCT_NAME#Autodesk }"
# once, not again after the restart for the release (below)
if [ "$INV_PRODUCT_STATUS" = beta ] && [ -z "${_INV_BETA_NOTED:-}" ]; then
    warn "$P_NAME is in beta here: it installs, starts and works in first tests, not yet compared with Windows (README)"
    export _INV_BETA_NOTED=1
fi
# The Inventor release from the download names (Inventor_Professional_2027_...,
# Inventor_2027.1_Update.exe), unless INV_YEAR was given: then the rest of the
# scripts run for that year (restart with INV_YEAR set). Without --prefix a
# release other than the one in the configured prefix gets its own prefix
# (~/.wine-inventor<year>) - never two releases in one prefix.
# An already unpacked image has no year in its file names: its manifests tell.
release_of() {   # download, image or folder -> 2027 / "" (scripts/lib/odis.py)
    python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import odis; print(odis.release_of(sys.argv[2]) or "")' \
        "$COMMON_DIR" "$1" 2>/dev/null || true
}
if [ "$INV_YEAR_GIVEN" -eq 0 ] && [ -z "${_INV_YEAR_DETECTED:-}" ] && [ ${#ARGS[@]} -gt 0 ]; then
    years="$( { for a in "${ARGS[@]}"; do
                    if [ -d "$a" ]; then find "$a" -maxdepth 1 -type f \( -iname '*.exe' -o -iname '*.7z' \) -printf '%f\n'
                    else basename "$a"; fi
                done | { grep -oiE '^(Inventor(_Professional)?|Create_Installer_INV[A-Z]*)_20[0-9]{2}' || true; } | grep -oE '20[0-9]{2}' || true
                for a in "${ARGS[@]}"; do
                    if [ -d "$a" ]; then release_of "$a"; fi
                    # a Create Installer of Inventor or one of its add-ons
                    # (Vault's name holds no "INV")
                    if [ -f "$a" ] && ci="$(python3 -I "$COMMON_DIR/create_installer.py" classify "$a" 2>/dev/null)"; then
                        IFS=$'\t' read -r _role ci_product _app ci_release _name <<< "$ci"
                        [ "$ci_product" = "$INV_PRODUCT" ] && echo "$ci_release"
                    fi
                done
              } | sed '/^$/d' | sort -u)"
    case "$(printf '%s\n' "$years" | sed '/^$/d' | wc -l)" in
        0) ;;
        1)  if [ "$years" != "$INV_YEAR" ]; then
                if [ "$PREFIX" = "$INV_PREFIX" ] && { [ -n "$(inventor_year_in_prefix "$PREFIX")" ] ||
                       [ "$(realpath -m "$PREFIX")" = "$(realpath -m "$HOME/.$INV_PREFIX_STEM$INV_YEAR")" ]; }; then
                    PREFIX="$HOME/.$INV_PREFIX_STEM$years"
                fi
                info "downloads are $P_NAME $years - installing $P_NAME $years into $PREFIX"
                exec env INV_YEAR="$years" INV_PREFIX="$PREFIX" _INV_YEAR_DETECTED=1 bash "$0" "${_ORIG_ARGS[@]}"
            fi ;;
        *) die "downloads of several $P_NAME releases ($(echo $years)) - install one at a time" ;;
    esac
fi
# One release per prefix - whatever was given or detected. A prefix from
# config.env that holds another release is never used for a different one
# (then the default ~/.wine-inventor<year>); a --prefix that holds another
# release stops the installation.
others_in_prefix() {   # PREFIX -> releases of this product in it other than INV_YEAR ("Inventor 2026")
    local pre="${INV_PRODUCT_EXE%%\{year\}*}" post="${INV_PRODUCT_EXE#*\{year\}}" f y
    for f in "$1/drive_c/$pre"20[0-9][0-9]"$post"; do
        [ -f "$f" ] || continue
        y="${f#"$1/drive_c/$pre"}"; y="${y:0:4}"
        [ "$y" != "$INV_YEAR" ] && echo "$P_NAME $y"
    done
    return 0
}
if [ -n "$(others_in_prefix "$PREFIX")" ]; then
    if [ "$PREFIX_GIVEN" -eq 1 ]; then
        die "$PREFIX already holds $(others_in_prefix "$PREFIX" | paste -sd, -) - choose another --prefix for $P_NAME $INV_YEAR"
    fi
    info "$PREFIX holds $(others_in_prefix "$PREFIX" | paste -sd, -) - $P_NAME $INV_YEAR goes into $HOME/.$INV_PREFIX_STEM$INV_YEAR"
    PREFIX="$HOME/.$INV_PREFIX_STEM$INV_YEAR"
    [ -z "$(others_in_prefix "$PREFIX")" ] \
        || die "$PREFIX already holds $(others_in_prefix "$PREFIX" | paste -sd, -) - use --prefix with an empty folder"
fi
PREFIX="$(realpath -m "$PREFIX")"
export INV_PREFIX="$PREFIX" WINEPREFIX="$PREFIX"

mkdir -p "$LOGDIR"
LOG="$LOGDIR/install-$(date +%Y%m%d-%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1
trap 'err "installation stopped at line $LINENO: $BASH_COMMAND"; err "log: $LOG - fix the problem and run the same command again, finished steps are skipped"' ERR

_STEPS=8
# The graphical installer (scripts/install-gui.sh) follows the phases by these
# lines; the human-readable line follows as usual.
if [ -n "${INV_GUI:-}" ]; then
    step() { _STEP=$((_STEP + 1)); printf '@@phase %d %d %s\n' "$_STEP" "$_STEPS" "$*"; printf '%s[%d/%d]%s %s\n' "$_B" "$_STEP" "$_STEPS" "$_N" "$*"; }
fi
# Unpacked downloads and the images Create Installer builds (about twice the
# image's size while it runs): --media-dir / INV_MEDIA_DIR puts them on a disk
# with room instead of the home folder.
CACHE="$(realpath -m "${MEDIA_DIR:-${INV_MEDIA_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/inventor-on-linux/media}}")"

. "$COMMON_DIR/media.sh"   # kind_of, find_image, unpack, image_updates_to_add
. "$COMMON_DIR/autodesk-terms.sh"   # autodesk_terms_gate

step "Checking..."
[ "$EUID" -ne 0 ] || die "run this as your normal user, not with sudo - it asks for the password itself"
case "$INV_DISTRO" in
    arch) ;;
    debian|fedora)
        ;;
    *) die "unsupported distribution (supported: Arch, Debian/Ubuntu, Fedora)" ;;
esac
info "distribution: $INV_DISTRO ($(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-?}"))"
# winum needs a newer C library than Debian 12 has (#93): stop here, before
# the system packages, instead of failing later at Wine
IFS=$'\t' read -r libc_level libc_text < <(inv_requirements glibc 2>/dev/null || true)
case "${libc_level:-unknown}" in
    ok) info "$libc_text" ;;
    bad) die "$libc_text" ;;
    *) warn "${libc_text:-C library: not checked}" ;;
esac
[ ${#ARGS[@]} -gt 0 ] || die "tell me where Autodesk's download is: bash scripts/install.sh ~/Downloads/Inventor_Professional_2026_..._001_002.exe"
for a in "${ARGS[@]}"; do [ -e "$a" ] || die "not found: $a"; done
if [ -d "$PREFIX/drive_c" ] && [ ! -f "$PREFIX/.odis-install-state.json" ]; then
    die "$PREFIX already exists and was not made by this installer - move it away (e.g. mv $PREFIX $PREFIX.old) or use --prefix"
fi
# one program per prefix: a prefix that holds AutoCAD, Revit, ... (its record
# or its main program, scripts/lib/target.py) does not take this product
why="$(python3 -I "$COMMON_DIR/target.py" check "$PREFIX" "$INV_PRODUCT" "$INV_YEAR" 2>&1)" || die "$why"
# memory and disk space: warnings only (scripts/lib/requirements.env)
IFS=$'\t' read -r mem_level mem_text < <(inv_requirements mem || echo "ok	memory: unknown")
if [ "$mem_level" = ok ]; then info "$mem_text"; else warn "$mem_text"; fi
# the downloads still to be unpacked into $CACHE (an unpacked image or a
# download unpacked by an earlier run needs nothing there)
media_needed() {
    local a f name img
    for a in "${ARGS[@]}"; do
        if [ -d "$a" ]; then
            img="$(find_image "$a")"
            if [ -n "$img" ]; then
                if [ "$NO_IMAGE_UPDATES" -eq 1 ]; then continue; fi
                while IFS= read -r f; do
                    [ -f "$CACHE/$(download_group "$f")/.unpacked" ] || return 0
                done < <(image_updates "$img")
                continue
            fi
            while IFS= read -r f; do
                name="$(download_group "$f")"
                [ -f "$CACHE/$name/.unpacked" ] || return 0
            done < <(find "$a" -maxdepth 1 -type f \( -iname '*.exe' -o -iname '*.7z' \))
        else
            name="$(download_group "$a")"
            [ -f "$CACHE/$name/.unpacked" ] || [ -f "$CACHE/$name/.complete" ] || return 0
        fi
    done
    return 1
}
disk_opts=(--prefix "$PREFIX" --cache "$CACHE" --wine-dir "$INV_WINE_HOME" --downloads "$DOWNLOAD_DIR")
# a Create Installer needs room for its download cache and its image at once
for a in "${ARGS[@]}"; do
    if { [ -f "$a" ] && [[ "$(basename "$a")" == [Cc]reate_[Ii]nstaller_*.[Ee][Xx][Ee] ]]; } ||
       { [ -d "$a" ] && [ -n "$(find "$a" -maxdepth 1 -type f -iname 'Create_Installer_*.exe' -print -quit)" ]; }; then
        disk_opts+=(--create-installer)
        break
    fi
done
case " ${APP_OPTS[*]-} " in *" --no-content "*) disk_opts+=(--no-content) ;; esac
media_needed || disk_opts+=(--no-media)
if [ "$SKIP_WINE" -eq 1 ] || [ "$INV_WINE" = system ] || [ -d "$INV_WINE_HOME/$INV_WINE_NAME" ]; then
    disk_opts+=(--no-wine)
fi
[ -f "$PREFIX/drive_c/${INV_PRODUCT_EXE//\{year\}/$INV_YEAR}" ] && disk_opts+=(--repair)
while IFS=$'\t' read -r disk_state disk_text; do
    if [ "$disk_state" = ok ]; then info "$disk_text"
    else warn "$disk_text - not enough free space, the installation may stop partway (--no-content saves about $REQ_CONTENT_GB GB)"; fi
done < <(inv_requirements disk "${disk_opts[@]}" || true)
info "prefix:  $PREFIX"
info "media:   $CACHE"
info "log:     $LOG"
# Autodesk's terms before anything is installed, as ODIS does (once per prefix)
autodesk_terms_gate "$PREFIX" "$ACCEPT_TERMS" || exit 1
# sudo only for the system packages (phase0-setup.sh); no later step uses
# it. The graphical installer asks for the password when they are installed.
if [ -z "${INV_GUI:-}" ] && [ "$SKIP_PKG" -eq 0 ]; then
    sudo -v || die "sudo is needed for the system packages (--skip-packages if they are installed)"
fi
ok "ok"

step "System packages..."
if [ "$SKIP_PKG" -eq 1 ]; then info "skipped (--skip-packages)"
else bash "$SCRIPTS_DIR/phase0-setup.sh"; fi
# Inventor draws through Vulkan (DXVK, vkd3d-proton): without a device its
# windows stay white. A warning, not a stop - the installation itself works.
IFS=$'\t' read -r vk_level vk_text < <(inv_requirements vulkan 2>/dev/null || true)
case "${vk_level:-unknown}" in
    ok) ok "$vk_text" ;;
    unknown) info "${vk_text:-Vulkan: not checked}" ;;
    *) warn "$vk_text" ;;
esac

step "Wine (winum)..."
if [ "$SKIP_WINE" -eq 1 ]; then info "skipped (--skip-wine)"
elif [ "$INV_WINE" = system ]; then
    if [ -n "$(wine_winum_name)" ]; then ok "INV_WINE=system: $(wine_winum_name) in PATH"
    else warn "INV_WINE=system: $(wine --version 2>/dev/null) is not winum - this project's Wine fixes are only in winum (bash $SCRIPTS_DIR/get-wine.sh)"; fi
else
    bash "$SCRIPTS_DIR/get-wine.sh"
    select_wine
    [ "$INV_WINE_ACTIVE" = bundled ] || die "winum is not usable - see above"
    ok "$(wine --version) from $INV_WINE_DIR"
fi

step "Looking at the downloads..."
PRODUCT="" UPDATES=() EXES=() CREATE_INSTALLERS=() ADDONS=()
is_create_installer() { python3 -I "$COMMON_DIR/create_installer.py" is "$1"; }
add_image() {
    local image="$1"
    if [ "$(kind_of "$image")" = product ]; then
        image="$(realpath "$image")"
        if [ -n "$PRODUCT" ] && [ "$PRODUCT" != "$image" ]; then
            die "two $P_NAME $INV_YEAR install images given: $PRODUCT, $image - give one"
        fi
        PRODUCT="$image"
    else
        UPDATES+=("$image")
    fi
}
for a in "${ARGS[@]}"; do
    a="$(realpath "$a")"
    if [ -d "$a" ]; then
        img="$(find_image "$a")"
        if [ -n "$img" ]; then
            add_image "$img"
            continue
        fi
        # a folder with downloads in it
        while IFS= read -r f; do
            if is_create_installer "$f"; then CREATE_INSTALLERS+=("$f"); else EXES+=("$f"); fi
        done < <(find "$a" -maxdepth 1 -type f \( -iname '*.exe' -o -iname '*.7z' \) | sort)
    elif is_create_installer "$a"; then
        CREATE_INSTALLERS+=("$a")
    else
        EXES+=("$a")
    fi
done
# A Create Installer download is not the image itself: Autodesk's tool
# downloads and builds it, under Wine in a prefix of its own
# (scripts/lib/create_installer.py); a run that was stopped goes on from
# what it downloaded.
# Which product a Create Installer is for comes from the code in its name and
# the product profiles (scripts/profiles/): Inventor itself, or an add-on
# that goes into Inventor's prefix of the same release (Vault, ...).
for f in "${CREATE_INSTALLERS[@]}"; do
    ci="$(python3 -I "$COMMON_DIR/create_installer.py" classify "$f")" ||
        die "$(basename "$f") is a Create Installer this installer does not know (the code after Create_Installer_) - only the products in scripts/profiles/ and their add-ons are installed here"
    IFS=$'\t' read -r ci_role ci_product ci_app ci_release ci_name <<< "$ci"
    [ "$ci_product" = "$INV_PRODUCT" ] ||
        die "$(basename "$f") is $ci_name's Create Installer - it gets its own prefix, not through this installer (yet)"
    if [ "$ci_role" = add_on ]; then ci_what="add-on of $P_NAME $ci_release"; else ci_what="$P_NAME $ci_release"; fi
    info "Create Installer: $(basename "$f") ($ci_name, $ci_what)"
    img="$(python3 -I "$COMMON_DIR/create_installer.py" make "$f" "$CACHE/$(download_group "$f")" "$ci_app")" ||
        die "no install image from $(basename "$f") - see above; run the same command again to go on"
    if [ "$ci_role" = add_on ]; then
        ADDONS+=("$img"$'\t'"$ci_app"$'\t'"$ci_name")
    else
        add_image "$img"
    fi
done
# group multi-part downloads (..._001_002, ..._002_002) and unpack each group
declare -A DLGROUPS=()
for f in "${EXES[@]}"; do
    g="$(download_group "$f")"
    DLGROUPS["$g"]+="$f"$'\n'
done
for g in "${!DLGROUPS[@]}"; do
    mapfile -t parts < <(printf '%s' "${DLGROUPS[$g]}" | sed '/^$/d' | sort)
    img="$(unpack "${parts[@]}")"
    if [ -z "$img" ]; then
        warn "skipped (not a download or update of $P_NAME): $(printf '%s ' "${parts[@]##*/}")"
        continue
    fi
    add_image "$img"
done
# The updates the image carries (Create Installer) go first: they are
# part of the image, and an update given here is usually the newer one.
# One given here already (the same download, or its unpacked folder) is not
# installed twice.
if [ -n "$PRODUCT" ] && [ "$NO_IMAGE_UPDATES" -eq 0 ]; then
    mapfile -t IMAGE_UPDATES < <(image_updates_to_add "$PRODUCT")
    UPDATES=("${IMAGE_UPDATES[@]}" "${UPDATES[@]}")
fi
# An add-on alone goes into a prefix that already holds Inventor of its
# release. Checked before "no download found", which an add-on alone would
# otherwise hit (maintainer, 2026-12-05: Vault's Create Installer stopped
# there, with INV_PREFIX still exported from a test run naming an empty
# prefix); the message names the prefixes that do hold Inventor <year>.
if [ -z "$PRODUCT" ] && [ ${#ADDONS[@]} -gt 0 ] && [ ! -f "$PREFIX/.odis-install-state.json" ]; then
    with_inventor="$(inventor_installs | awk -F'\t' -v y="$INV_YEAR" '$1 == y {print "      " $2}')"
    if [ -n "$with_inventor" ]; then
        die "add-ons go into Inventor $INV_YEAR's prefix, and there is no Inventor in $PREFIX - give the prefix that holds it with --prefix (check INV_PREFIX in your environment: echo \$INV_PREFIX):
$with_inventor"
    fi
    die "add-ons go into Inventor $INV_YEAR's prefix, and there is no Inventor in $PREFIX yet - install Inventor first (its Create Installer, alone or together with the add-on)"
fi
if [ -z "$PRODUCT" ] && [ ${#EXES[@]} -eq 0 ] && [ ${#UPDATES[@]} -eq 0 ] && [ ! -f "$PREFIX/.odis-install-state.json" ]; then
    die "no Autodesk download found in: ${ARGS[*]} (expected the ..._db_..._002.7z / .exe files - see README, step 1)"
fi
if [ -z "$PRODUCT" ] && [ ! -f "$PREFIX/.odis-install-state.json" ]; then
    die "none of the downloads is the $P_NAME installer itself (only updates?)"
fi
[ -n "$PRODUCT" ] && ok "$P_NAME: $PRODUCT"
for u in "${UPDATES[@]}"; do ok "update:   $u"; done
for a in "${ADDONS[@]}"; do ok "add-on:   ${a##*$'\t'} (${a%%$'\t'*})"; done
# The image's own release must be the one this run installs (one release per
# prefix). Found only now, e.g. for renamed downloads: start again for it while
# nothing is installed yet; otherwise stop before anything goes into the prefix.
if [ -n "$PRODUCT" ]; then
    rel="$(release_of "$PRODUCT")"
    if [ -n "$rel" ] && [ "$rel" != "$INV_YEAR" ]; then
        if [ "$INV_YEAR_GIVEN" -eq 0 ] && [ -z "${_INV_YEAR_DETECTED:-}" ] && [ ! -f "$PREFIX/.odis-install-state.json" ]; then
            if [ "$PREFIX_GIVEN" -eq 0 ] && [ "$PREFIX" = "$(realpath -m "$HOME/.$INV_PREFIX_STEM$INV_YEAR")" ]; then
                PREFIX="$HOME/.$INV_PREFIX_STEM$rel"
            fi
            info "the download is $P_NAME $rel - installing $P_NAME $rel into $PREFIX"
            exec env INV_YEAR="$rel" INV_PREFIX="$PREFIX" _INV_YEAR_DETECTED=1 bash "$0" "${_ORIG_ARGS[@]}"
        fi
        die "the download is $P_NAME $rel, but this run installs $P_NAME $INV_YEAR into $PREFIX - start again with INV_YEAR=$rel (it gets its own prefix, ~/.$INV_PREFIX_STEM$rel)"
    fi
fi

step "Installing $P_NAME (Autodesk's installers, under Wine - 15-40 minutes)..."
# the prefix records what it is for, before anything goes into it
python3 -I "$COMMON_DIR/target.py" record "$PREFIX" "$INV_PRODUCT" "$INV_YEAR"
if [ -n "$PRODUCT" ]; then
    python3 "$SCRIPTS_DIR/install-from-image.py" "$PRODUCT" --prefix "$PREFIX" ${INV_LANG:+--lang "$INV_LANG"} "${APP_OPTS[@]}"
else
    info "already installed"
fi

step "Updates and add-ons..."
if [ ${#UPDATES[@]} -eq 0 ] && [ ${#ADDONS[@]} -eq 0 ]; then info "none given"; fi
for u in "${UPDATES[@]}"; do
    python3 "$SCRIPTS_DIR/install-from-image.py" "$u" --prefix "$PREFIX" ${INV_LANG:+--lang "$INV_LANG"}
done
# add-ons of the same release into Inventor's prefix (AGENTS.md, companion
# products), each from its own image, only its own application
for a in "${ADDONS[@]}"; do
    IFS=$'\t' read -r a_img a_app a_name <<< "$a"
    info "$a_name"
    python3 "$SCRIPTS_DIR/install-from-image.py" "$a_img" --prefix "$PREFIX" --app "$a_app" ${INV_LANG:+--lang "$INV_LANG"}
done

step "Setting up the prefix (DXVK, WebView2, fonts, isolation)..."
installed="$(inventor_year_in_prefix "$PREFIX")"
if [ -n "$installed" ] && [ "$installed" != "$INV_YEAR" ]; then
    die "$PREFIX holds $P_NAME $installed, but this run is for $P_NAME $INV_YEAR - start again with INV_YEAR=$installed, or remove $PREFIX and install again"
fi
INV_FINISH_MAIN=1 bash "$SCRIPTS_DIR/finish-install.sh"
# Another product: the prefix is set up by its migrations
# (0015-base-setup-common, ...); its menu entry has no file types yet
if [ "$INV_PRODUCT" != inventor ]; then
    step "App launcher and browser login..."
    if [ "$NO_DESKTOP" -eq 1 ]; then info "skipped (--no-desktop)"
    else bash "$SCRIPTS_DIR/install-desktop-integration.sh"; fi
    ok "$P_NAME $INV_YEAR is installed."
    [ "$NO_DESKTOP" -eq 1 ] && info "Start it with:" || info "Start it from your app launcher (\"$INV_PRODUCT_NAME $INV_YEAR\") or with:"
    [ "$INV_PRODUCT_STATUS" != experimental ] || info "    export INV_EXPERIMENTAL_PRODUCTS=1"
    info "    export INV_PREFIX=$PREFIX"
    info "    bash $SCRIPTS_DIR/launch.sh --product $INV_PRODUCT --year $INV_YEAR"
    info "The first start asks you to sign in with your Autodesk account in the browser."
    exit 0
fi

step "App launcher and browser login..."
if [ "$NO_DESKTOP" -eq 1 ]; then info "skipped (--no-desktop)"
else bash "$SCRIPTS_DIR/install-desktop-integration.sh"; fi

ok "Inventor is installed."
[ "$NO_DESKTOP" -eq 1 ] && info "Start it with:" || info "Start it from your app launcher (\"Autodesk Inventor $INV_YEAR\") or with:"
info "    export INV_PREFIX=$PREFIX"
info "    bash $SCRIPTS_DIR/launch-inventor.sh"
info "The first start asks you to sign in with your Autodesk account in the browser."
