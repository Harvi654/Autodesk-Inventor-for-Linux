# shellcheck shell=bash
# shellcheck disable=SC2034  # variables are used by the scripts that source this file
# Shared settings and auto-detection for all Inventor-on-Linux scripts.
#
# Source it from a script in scripts/:
#     source "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"
#
# Every value can be overridden from the environment or from a config file
# (first found wins, later ones override earlier ones):
#     $PROJECT_DIR/config.env                     (gitignored, per-checkout)
#     ${XDG_CONFIG_HOME:-~/.config}/inventor-on-linux/config.env
#
# Useful overrides:
#     WIN_ROOT=/mnt/windows        Mounted Windows partition with Inventor installed
#     WIN_USER=<name>              Windows profile to copy settings from
#     INV_YEAR=2026                Inventor release
#     INV_PREFIX=~/.wine-inventor2026
#     ASC_VER / LIC_VER            Force a component version instead of detecting it

# --- locations ---------------------------------------------------------------
COMMON_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPTS_DIR="$(dirname "$COMMON_DIR")"
PROJECT_DIR="$(dirname "$SCRIPTS_DIR")"

# INV_* variables already in the environment win over config.env (so that
# "INV_PREFIX=... bash scripts/x.sh" and install.sh --prefix reach the scripts
# it starts).
_env_inv="$(compgen -e | grep '^INV_' || true)"
INV_PREFIX_FROM_ENV=0; [ -z "${INV_PREFIX:-}" ] || INV_PREFIX_FROM_ENV=1
_inv_year_from_env=0; [ -z "${INV_YEAR:-}" ] || _inv_year_from_env=1
_env_save=""
[ -z "$_env_inv" ] || _env_save="$(declare -px $_env_inv)"
for _cfg in "$PROJECT_DIR/config.env" "${XDG_CONFIG_HOME:-$HOME/.config}/inventor-on-linux/config.env"; do
    # shellcheck disable=SC1090
    [ -f "$_cfg" ] && source "$_cfg"
done
[ -z "$_env_save" ] || eval "$_env_save"
unset _cfg _env_inv _env_save

# The product this run is for (scripts/profiles/<product>.json): Inventor by
# default; install.sh sets it from the download, the AutoCAD and Revit
# scripts set it themselves. What differs per product for choosing a release
# and a prefix: the prefix's name (~/.<stem><year>), the main program that
# tells an installed release (with {year}), the update an image carries, the
# image's application, and how far it is supported (supported, beta,
# experimental). Inventor's values are written here, so its path needs
# no profile lookup (tests/test_profile_install.py compares them with
# scripts/profiles/inventor.json); other products' come from profile.py.
INV_PRODUCT="${INV_PRODUCT:-inventor}"
if [ "$INV_PRODUCT" = inventor ]; then
    INV_PRODUCT_NAME="Autodesk Inventor"
    INV_PRODUCT_STATUS=supported
    INV_PREFIX_STEM=wine-inventor
    INV_PRODUCT_EXE="Program Files/Autodesk/Inventor {year}/Bin/Inventor.exe"
    INV_UPDATE_GLOB="Inventor_*_Update.exe"
    INV_IMAGE_APP=inventor
else
    _p="$(python3 -I "$COMMON_DIR/profile.py" install-shell "$INV_PRODUCT")" ||
        { echo "    ERROR no usable product profile for INV_PRODUCT=$INV_PRODUCT (scripts/profiles/)" >&2; exit 1; }
    eval "$_p"
    unset _p
    # config.env is Inventor's: its prefix and release are not this product's
    # (only the environment's count)
    [ "$INV_PREFIX_FROM_ENV" -eq 1 ] || unset INV_PREFIX
    [ "$_inv_year_from_env" -eq 1 ] || unset INV_YEAR
fi
unset _inv_year_from_env

# Inventor release: given (environment, config.env), else the one installed in
# INV_PREFIX (newest if several), else 2026. Only when INV_PREFIX comes from
# config.env and that prefix holds no Inventor at all is the release this
# installer finds installed taken instead (inventor_installs, the newest if
# several). INV_YEAR_GIVEN=1 when it was given; INV_PREFIX_SOURCE says where
# INV_PREFIX came from (environment, config.env, found, default).
INV_YEAR_GIVEN=0; [ -z "${INV_YEAR:-}" ] || INV_YEAR_GIVEN=1
# PREFIX -> 2027 / "": the newest release of this run's product in it, by
# its main program (INV_PRODUCT_EXE). The name stays from when this was
# Inventor only; every caller means "this product".
inventor_year_in_prefix() {
    local pre="${INV_PRODUCT_EXE%%\{year\}*}" post="${INV_PRODUCT_EXE#*\{year\}}" f y=""
    for f in "$1/drive_c/$pre"20[0-9][0-9]"$post"; do
        [ -f "$f" ] || continue
        f="${f#"$1/drive_c/$pre"}"
        y="${f:0:4}"
    done
    echo "$y"
}
# the prefix from config.env, before it is adjusted below (inventor_installs)
INV_CONFIG_PREFIX="${INV_PREFIX:-}"
if [ "$INV_PREFIX_FROM_ENV" -eq 1 ]; then INV_PREFIX_SOURCE=environment
elif [ -n "${INV_PREFIX:-}" ]; then INV_PREFIX_SOURCE=config.env
else INV_PREFIX_SOURCE=default; fi
# Installed Inventor releases: "YEAR<TAB>PREFIX" lines, oldest release first.
# Looks at the prefix from config.env and ~/.wine-inventor<year>, plus prefixes
# this installer made (~/.wine-*/.odis-install-state.json); backups and copies
# (*.backup*, *.bak, *.old) are left out.
inventor_installs() {
    local p y seen=" "
    for p in "$INV_CONFIG_PREFIX" "$HOME/.$INV_PREFIX_STEM"20[0-9][0-9] "$HOME"/.wine-*/.odis-install-state.json; do
        p="${p%/.odis-install-state.json}"
        [ -n "$p" ] && [ -d "$p/drive_c" ] || continue
        case "${p##*/}" in *.backup*|*.bak|*.old|*-old) continue ;; esac
        p="$(realpath -m "$p")"
        case "$seen" in *" $p "*) continue ;; esac
        seen+="$p "
        y="$(inventor_year_in_prefix "$p")"
        [ -z "$y" ] || printf '%s\t%s\n' "$y" "$p"
    done | sort -n -k1,1 -s
}
if [ -z "${INV_YEAR:-}" ] && [ -n "${INV_PREFIX:-}" ]; then
    INV_YEAR="$(inventor_year_in_prefix "$INV_PREFIX")"
fi
# No INV_YEAR, and the prefix that would be used holds no Inventor - the one
# config.env names (an emptied test prefix), or, with no prefix given at
# all, the default ~/.wine-inventor2026 (a machine with only 2027): take
# what is installed (the newest if several) rather than 2026 in a prefix
# without Inventor. A config.env prefix with Inventor is always kept (2026
# in it stays 2026), so is ~/.wine-inventor2026 with Inventor and a prefix
# from the environment (it may be a new installation's target). The
# installer and uninstaller choose their target themselves
# (_INV_FOR_INSTALL=1 before sourcing this file).
_inv_fallback=0
if [ -z "${INV_YEAR:-}" ] && [ -z "${_INV_FOR_INSTALL:-}" ]; then
    case "$INV_PREFIX_SOURCE" in
        config.env) _inv_fallback=1 ;;
        default) [ -n "$(inventor_year_in_prefix "$HOME/.${INV_PREFIX_STEM}2026")" ] || _inv_fallback=1 ;;
    esac
fi
if [ "$_inv_fallback" = 1 ]; then
    _inst="$(inventor_installs | tail -1)"
    if [ -n "$_inst" ]; then
        INV_YEAR="${_inst%%$'\t'*}" INV_PREFIX="${_inst#*$'\t'}" INV_PREFIX_SOURCE=found
    fi
    unset _inst
fi
unset _inv_fallback
INV_YEAR="${INV_YEAR:-2026}"
# INV_YEAR=2027 given, INV_PREFIX only from config.env and that prefix holds
# another release: that release's prefix is not this one's - use the default
# ~/.wine-inventor<year> (one release per prefix).
if [ "$INV_YEAR_GIVEN" -eq 1 ] && [ "$INV_PREFIX_FROM_ENV" -eq 0 ] && [ -n "${INV_PREFIX:-}" ]; then
    _y="$(inventor_year_in_prefix "$INV_PREFIX")"
    [ -z "$_y" ] || [ "$_y" = "$INV_YEAR" ] || { INV_PREFIX="$HOME/.$INV_PREFIX_STEM$INV_YEAR"; INV_PREFIX_SOURCE=default; }
    unset _y
fi
[ -n "${INV_PREFIX:-}" ] || INV_PREFIX_SOURCE=default
# Inventor's registry major version: 2026 -> 30, 2025 -> 29, ...
INV_REGMAJOR="${INV_REGMAJOR:-$((INV_YEAR - 1996))}"
WIN_ROOT="${WIN_ROOT:-/mnt/windows}"
INV_PREFIX="${INV_PREFIX:-$HOME/.$INV_PREFIX_STEM$INV_YEAR}"
LOGDIR="${INV_LOGDIR:-$PROJECT_DIR/logs}"
REG_FILE="${REG_FILE:-$PROJECT_DIR/registry/autodesk-full.reg}"
DOWNLOAD_DIR="${DOWNLOAD_DIR:-$PROJECT_DIR/downloads}"
# Disk space and memory the interactive front ends check for (install.sh,
# check-system.sh, the graphical installer): numbers in requirements.env,
# the checks in requirements.py (per filesystem; MemTotal, INV_MEMINFO for
# tests). Not used by install-from-image.py or finish-install.sh.
# shellcheck source=requirements.env
source "$COMMON_DIR/requirements.env"
inv_requirements() { python3 -I "$COMMON_DIR/requirements.py" "$@"; }

# --- distribution ------------------------------------------------------------
# arch | debian (Debian, Ubuntu, Mint, Pop!_OS ...) | fedora | unknown
detect_distro() {
    local id="" like=""
    if [ -f /etc/os-release ]; then
        id="$(. /etc/os-release; echo "${ID:-}")"; like="$(. /etc/os-release; echo "${ID_LIKE:-}")"
    fi
    case " $id $like " in
        *" arch "*) echo arch ;;
        *" debian "*|*" ubuntu "*) echo debian ;;
        *" fedora "*|*" rhel "*) echo fedora ;;
        *) command -v pacman >/dev/null && echo arch || echo unknown ;;
    esac
}
INV_DISTRO="${INV_DISTRO:-$(detect_distro)}"

# --- which Wine --------------------------------------------------------------
# winum (https://github.com/Harvi654/winum): vanilla Wine with the fixes for
# Inventor and other engineering software, built and published there. The
# release named in wine/version.env is downloaded by get-wine.sh and checked
# against wine/SHA256SUMS. Until winum-11.20-1 this project built its own
# Wine; that build is in docs/archive/own-wine-build/.
#   INV_WINE=auto     winum when it is installed, else the system's Wine (default)
#   INV_WINE=bundled  winum only
#   INV_WINE=system   the Wine in PATH (a winum in PATH is recognised by its
#                     BUILDINFO; the system's own Wine has none of the fixes)
INV_WINE="${INV_WINE:-auto}"
INV_WINE_HOME="${INV_WINE_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/inventor-on-linux}"
INV_WINE_VER="$(sed -n 's/^WINUM_VERSION=//p' "$PROJECT_DIR/wine/version.env" 2>/dev/null)"
INV_WINE_BUILD="$(sed -n 's/^WINUM_BUILD=//p' "$PROJECT_DIR/wine/version.env" 2>/dev/null)"
INV_WINE_TAG="winum-$INV_WINE_VER-$INV_WINE_BUILD"
INV_WINE_NAME="$INV_WINE_TAG-x86_64"
# checksums of the winum releases this project has pinned
INV_WINE_SHA256="$(awk -v f="$INV_WINE_NAME.tar.xz" '$2 == f || $2 == "*" f {print $1}' "$PROJECT_DIR/wine/SHA256SUMS" 2>/dev/null)"
# Puts winum first in PATH when it is installed (and wanted).
# Sets INV_WINE_ACTIVE (bundled|system), INV_WINE_DIR, and INV_WINE_OUTDATED=1
# when only an older build than wine/version.env names is installed (an older
# winum, or this project's former wine-inventor-* build).
select_wine() {
    INV_WINE_ACTIVE=system INV_WINE_OUTDATED=0 INV_WINE_DIR=""
    [ "$INV_WINE" = system ] && return 0
    local d="$INV_WINE_HOME/$INV_WINE_NAME" newest
    if [ ! -x "$d/bin/wine" ]; then
        newest="$( { ls -d "$INV_WINE_HOME"/winum-*-x86_64 2>/dev/null | sort -V
                    ls -d "$INV_WINE_HOME"/wine-inventor-*-x86_64 2>/dev/null | sort -V; } \
                  | while read -r c; do [ -x "$c/bin/wine" ] && echo "$c"; done | head -1 || true)"
        if [ -n "$newest" ]; then d="$newest"; INV_WINE_OUTDATED=1; else return 0; fi
    fi
    INV_WINE_ACTIVE=bundled INV_WINE_DIR="$d"
    case ":$PATH:" in *":$d/bin:"*) ;; *) PATH="$d/bin:$PATH" ;; esac
    export PATH WINE="$d/bin/wine" WINESERVER="$d/bin/wineserver" WINELOADER="$d/bin/wine"
}
select_wine

# Isolation: 1 = prefix sees only C: (its own drive_c) and D: (INV_DATA_DIR).
# No Z: -> /, no Desktop/Documents/... symlinks into $HOME. 0 = Wine defaults.
INV_SANDBOX="${INV_SANDBOX:-1}"
# Your files for Inventor (projects, exports). Mapped as D:. Empty = no D:.
INV_DATA_DIR="${INV_DATA_DIR-$HOME/Inventor}"
# Font folders exposed to Wine, one drive letter each (t: u: v: w: x:).
# Required with isolation: a font outside every drive gets the path
# "\\?\unix\..." and WPF (Inventor's ribbon) crashes on it with
# UriFormatException. Fonts only - nothing else of the system is exposed.
# Wine's own fonts (Tahoma, Marlett, ...) are found through Wine's DATA folder,
# whose Windows path Wine computes once per process - so the drive must point
# at the data folder itself (/usr/share/wine), not at its fonts/ subfolder.
_wine_bin="$(command -v wine 2>/dev/null || true)"
if [ -z "${WINE_DATA_DIR:-}" ] && [ -n "$_wine_bin" ]; then
    WINE_DATA_DIR="$(readlink -f "$(dirname "$(readlink -f "$_wine_bin")")/../share/wine" 2>/dev/null || true)"
fi
[ -d "${WINE_DATA_DIR:-}" ] || WINE_DATA_DIR=/usr/share/wine
unset _wine_bin
if [ -z "${INV_FONT_DIRS+x}" ]; then
    INV_FONT_DIRS=(/usr/share/fonts /usr/local/share/fonts "$HOME/.local/share/fonts" "$HOME/.fonts" "$WINE_DATA_DIR")
fi
INV_FONT_LETTERS=(t u v w x)

# DXVK: pinned release from the official GitHub project, verified by SHA-256.
# Same version and hash as winetricks' "dxvk2071" verb and the original setup.
# INV_DXVK=system uses setup_dxvk from an installed package instead.
# INV_DXVK=none installs nothing: DXVK and its overrides come from elsewhere
# (the Nix package adds them as a layer at launch).
INV_DXVK="${INV_DXVK:-pinned}"
DXVK_VER="${DXVK_VER:-2.7.1}"
DXVK_SHA256="${DXVK_SHA256:-d85ce7c79f57ecd765aaa1b9e7007cb875e6fde9f6d331df799bce73d513ce87}"
DXVK_DLLS=(dxgi d3d8 d3d9 d3d10core d3d11)
# vkd3d-proton: Direct3D 12 on Vulkan (works with DXVK's dxgi). Inventor 2027
# tests for Direct3D 12 and warns when Wine's own d3d12 (vkd3d) is not enough.
# winum's build of upstream 3.0.1 with its ray tracing payload fix
# (github.com/Harvi654/winum, gpu/vkd3d-proton/README.md), the same archive
# the NixOS package uses; SHA-256 of the release file, and of the four DLLs
# in it (migration 0009 compares a prefix with them; VKD3D_DLL_SHA256_VER
# names the release they belong to, so a VKD3D_VER set by the user without
# its DLL hashes makes 0009 leave the prefix alone). Same layout as
# upstream's (vkd3d-proton-<ver>/x64, x86). INV_VKD3D=off keeps Wine's
# builtin d3d12. INV_VKD3D=none installs nothing and sets no override
# (vkd3d-proton comes from elsewhere, as with INV_DXVK=none: the NixOS
# package adds the same archive as a layer at launch).
INV_VKD3D="${INV_VKD3D:-pinned}"
VKD3D_VER="${VKD3D_VER:-3.0.1-winum-1}"
VKD3D_SHA256="${VKD3D_SHA256:-7d20a226388830a268943c6d0845e0e51f0569fd540df0e2f0153e31a838c8b7}"
VKD3D_URL="${VKD3D_URL:-https://github.com/Harvi654/winum/releases/download/vkd3d-proton-$VKD3D_VER/vkd3d-proton-$VKD3D_VER.tar.zst}"
VKD3D_DLL_SHA256="${VKD3D_DLL_SHA256:-x64/d3d12.dll=ca19255e0985320498403876a58a84501b9cae6df486c9db51f3ea5ec85b56fd x64/d3d12core.dll=abd0ab2a1d92fd09205672c3e4105b722f160084141d6ee39eb04a1fe565f39e x86/d3d12.dll=0f513ff7961e85470ce0330e0a22b4c2bd87e89a768fad5da8e8234504f273f9 x86/d3d12core.dll=4ec01f6de1b098a1efe20068d30705b9a4a79fafef168c2f25dc84dba70209e5}"
VKD3D_DLL_SHA256_VER="${VKD3D_DLL_SHA256_VER:-3.0.1-winum-1}"
VKD3D_DLLS=(d3d12 d3d12core)
# With several GPUs: part of the Vulkan device name DXVK should use
# (see "deviceName" in check-system.sh), e.g. INV_GPU="RX 6500"
INV_GPU="${INV_GPU:-}"
# Add-ins finish-install.sh / rebuild-prefix.sh turn off
# (notes/disabled-addins.md): only the Assistant, whose panel (WebView2) is
# drawn wrongly under Wine (maintainer's decision, 2026-11-16; revisit with
# the WebView work). Feedback, PerfFeedback, InteractiveTutorial and
# translatorfusion are on since 2026-11-16, as on Windows (tested with
# addins.sh enable-safe, migration 0010).
INV_DEFAULT_DISABLED_ADDINS=(Autodesk.AssistantAddin.Inventor.addin)
# On with Microsoft's .NET Framework 4.8 in the prefix (install-from-image.py
# installs the image's own), off without it: on wine-mono, 3D PDF's Publish
# crashes Anark's corewrapper.exe, and SharedViews is loaded through
# wine-mono, which cannot load its references and ends Inventor (mono
# assertion -> Environment.Exit). SharedViews with .NET 4.8: share and
# Autodesk Viewer work (2026-11-16). InteractiveTutorial: on wine-mono it
# crashed Inventor right after the splash at every start (2026-11-18,
# migration 0012); with .NET 4.8 the tutorial works.
INV_DOTNET48_ADDINS=(Anark.Core.addin Autodesk.Publisher.Inventor.addin Autodesk.SharedViews.Inventor.addin
                     Autodesk.InteractiveTutorial.Inventor.addin)
# Off by default until 2026-11-16, on since then (migration 0010 turns them
# on in older prefixes; addins.sh reset turns them on too). SharedViews and
# InteractiveTutorial only with .NET Framework 4.8 (INV_DOTNET48_ADDINS;
# 0012 turns the tutorial off again where 0010 turned it on without).
INV_ADDINS_ON_SINCE_2026_11_16=(
    Autodesk.Feedback.Inventor.addin Autodesk.PerfFeedbackAddin.Inventor.addin
    Autodesk.InteractiveTutorial.Inventor.addin autodesk.translatorfusion.inventor.addin
    Autodesk.SharedViews.Inventor.addin
)
# Run Inventor inside a Wine virtual desktop of this size (e.g. 1920x1080).
# Empty = normal windows managed by Hyprland.
INV_VDESKTOP="${INV_VDESKTOP:-}"
# Chromium switches for WebView2 (Inventor's home page, licensing dialog, ...).
# Written to the HKLM WebView2 policy by webview2_reg (rebuild-prefix.sh, webview2-fix.sh).
INV_WEBVIEW2_ARGS="${INV_WEBVIEW2_ARGS:---no-sandbox --enable-unsafe-swiftshader --use-angle=swiftshader}"
# Inventor.exe's own WebView2 (Home page): software output without the GPU
# process - with it the page lagged one frame behind the mouse (hover highlight
# on the wrong Recent row) even with the winex11 flush fix. The licensing and
# sign-in windows keep INV_WEBVIEW2_ARGS.
INV_WEBVIEW2_ARGS_INVENTOR="${INV_WEBVIEW2_ARGS_INVENTOR:-$INV_WEBVIEW2_ARGS --disable-gpu}"

export WINEPREFIX="$INV_PREFIX"
# win64 by default; the NixOS flake builds wow64 prefixes. Anything else
# (e.g. a WINEARCH=win32 left in the environment by other tools) would make
# a prefix Inventor can't run in, so it is ignored.
case "${WINEARCH:-}" in win64|wow64) ;; *) WINEARCH=win64 ;; esac
export WINEARCH
# No Wine menu entries and file associations: Autodesk's installers create
# Start-menu shortcuts and register .ipt/.iam/.dwg/... - Wine's winemenubuilder
# would copy them to ~/.local/share/applications as entries that start the
# programs without this project's launcher. The launcher entry comes from
# install-desktop-integration.sh instead.
# Since migration 0011 the prefix itself has it off too (DllOverrides
# "winemenubuilder.exe"="", menubuilder_off), so a plain `wine ...` in a
# terminal does not run it either; this setting covers the time before.
case ";${WINEDLLOVERRIDES:-};" in
    *";winemenubuilder.exe="*) ;;
    *) export WINEDLLOVERRIDES="${WINEDLLOVERRIDES:+$WINEDLLOVERRIDES;}winemenubuilder.exe=d" ;;
esac

# 0 when the prefix's DllOverrides has "winemenubuilder.exe" = "" - what
# Wine's loader reads as disabled (an empty load order; the name keeps its
# .exe), the same as WINEDLLOVERRIDES=winemenubuilder.exe=d.
menubuilder_off() {
    local out
    out="$(WINEDEBUG=-all wine_capture reg query 'HKCU\Software\Wine\DllOverrides' /v winemenubuilder.exe)" || return 1
    printf '%s\n' "$out" | tr -d '\r' | awk '
        tolower($1) == "winemenubuilder.exe" && $2 ~ /^REG_/ { found = 1; if (NF > 2) set = 1 }
        END { exit !(found && !set) }'
}

# The entries Wine's menu builder made for this prefix in the user's menu
# (Exec=env "WINEPREFIX=<prefix>" wine ...: Autodesk's Start-menu shortcuts,
# file associations such as wine-extension-ipt.desktop, the adskidmgr://
# protocol) - they start programs without the launcher - and Wine's own
# MIME packages for Inventor's file types. Other prefixes' entries stay.
# Prints how many files went; used by install-desktop-integration.sh and
# migration 0011.
remove_wine_menu_entries() {
    local apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    local mime="${XDG_DATA_HOME:-$HOME/.local/share}/mime" n=0 f e
    while IFS= read -r -d '' f; do
        rm -f "$f"; n=$((n + 1))
    done < <(grep -rlZF -e "WINEPREFIX=$INV_PREFIX\"" -e "WINEPREFIX=\"$INV_PREFIX\"" "$apps" 2>/dev/null || true)
    find "$apps/wine" -type d -empty -delete 2>/dev/null || true
    for e in ipt iam idw ipn ipj; do
        for f in "$mime/packages/x-wine-extension-$e.xml" \
                 "${XDG_DATA_HOME:-$HOME/.local/share}"/icons/hicolor/*/apps/application-x-wine-extension-$e.png; do
            [ -e "$f" ] && { rm -f "$f"; n=$((n + 1)); }
        done
    done
    if [ "$n" -gt 0 ]; then
        # (stdout too: the caller reads the count from it)
        command -v update-desktop-database >/dev/null && { update-desktop-database "$apps" >/dev/null 2>&1 || true; }
        command -v update-mime-database >/dev/null && { update-mime-database "$mime" >/dev/null 2>&1 || true; }
    fi
    echo "$n"
}

# Windows-side source paths
WIN_INV="$WIN_ROOT/Program Files/Autodesk/Inventor $INV_YEAR"
WIN_ASC_BASE="$WIN_ROOT/Program Files/Common Files/Autodesk Shared/Components/$INV_YEAR"
WIN_LIC_BASE="$WIN_ROOT/Program Files (x86)/Common Files/Autodesk Shared/AdskLicensing"
WIN_IDMGR_BASE="$WIN_ROOT/Program Files/Autodesk/AdskIdentityManager"
WIN_PUBDOCS="$WIN_ROOT/Users/Public/Documents/Autodesk/Inventor $INV_YEAR"
WIN_PROGDATA="$WIN_ROOT/ProgramData/Autodesk"

# Prefix-side paths
P_C="$WINEPREFIX/drive_c"
P_INV="$P_C/Program Files/Autodesk/Inventor $INV_YEAR"
P_ASC_BASE="$P_C/Program Files/Common Files/Autodesk Shared/Components/$INV_YEAR"
P_LIC_BASE="$P_C/Program Files (x86)/Common Files/Autodesk Shared/AdskLicensing"
P_IDMGR_BASE="$P_C/Program Files/Autodesk/AdskIdentityManager"
P_USER="$P_C/users/$USER"
P_PUBDOCS="$P_C/users/Public/Documents/Autodesk/Inventor $INV_YEAR"
P_ADDINS="$P_INV/Bin/Addins"
# Disabled add-ins live OUTSIDE Bin\Addins: Inventor 2026 also scans its
# subfolders, so the old Bin\Addins\disabled\ did not disable anything.
P_ADDINS_OFF="$P_INV/Addins.disabled"
# Inventor also loads add-ins from ProgramData\Autodesk\Inventor <year>\Addins,
# in subfolders; 2027.2 moved the Assistant there (Assistant\<version>\, #36).
# One turned off there moves to Addins.disabled\programdata\ with the same
# relative path, so that it can go back to exactly where it was.
P_PD_ADDINS="$P_C/ProgramData/Autodesk/Inventor $INV_YEAR/Addins"
P_PD_ADDINS_OFF="$P_ADDINS_OFF/programdata"

# --- output helpers ----------------------------------------------------------
if [ -t 1 ]; then
    _B=$'\e[1m'; _G=$'\e[32m'; _Y=$'\e[33m'; _R=$'\e[31m'; _N=$'\e[0m'
else
    _B=''; _G=''; _Y=''; _R=''; _N=''
fi
_STEP=0
_STEPS="${_STEPS:-0}"

step() { _STEP=$((_STEP + 1)); printf '%s[%d/%d]%s %s\n' "$_B" "$_STEP" "$_STEPS" "$_N" "$*"; }
info() { printf '    %s\n' "$*"; }
ok()   { printf '    %sOK%s %s\n' "$_G" "$_N" "$*"; }
warn() { printf '    %sWARN%s %s\n' "$_Y" "$_N" "$*" >&2; }
err()  { printf '    %sERROR%s %s\n' "$_R" "$_N" "$*" >&2; }
die()  { err "$*"; exit 1; }

# sudo through a graphical password prompt when SUDO_ASKPASS is set (the
# graphical installer, scripts/install-gui.sh); otherwise the terminal asks.
sudo() { if [ -n "${SUDO_ASKPASS:-}" ]; then command sudo -A "$@"; else command sudo "$@"; fi; }

# Run a command; on failure only warn (for optional steps under set -e).
try() { "$@" || warn "failed (continuing): $*"; }

# Quiet wine wrappers. Wine's own chatter goes to the log, not the terminal.
wine_q() { wine "$@" >>"$LOGDIR/setup-wine.log" 2>&1; }
# Output (stdout and stderr) of a short wine command, for $(...): through a
# temporary file, not the pipe of the command substitution. A wine call into
# a stopped prefix starts the wineserver and the prefix's services (FlexNet
# licensing in a 2026 prefix, Edge update), which inherit stdout and never
# exit - $(...) would wait for them forever. Exit code of wine.
wine_capture() {
    local t rc=0
    t="$(mktemp)"
    wine "$@" </dev/null >"$t" 2>&1 || rc=$?
    cat "$t"; rm -f "$t"
    return "$rc"
}
wine_reg_add() { wine_q reg add "$@" /f; }

# Stop this prefix's wineserver. Never fails (no server running is fine).
wine_stop() { wineserver -k >/dev/null 2>&1 || true; wineserver -w >/dev/null 2>&1 || true; }

# --- detection ---------------------------------------------------------------

# Highest dotted-version subdirectory of $1 (e.g. 15.4.2.4), or empty.
latest_version_dir() {
    [ -d "$1" ] || return 0
    find "$1" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' 2>/dev/null \
        | grep -E '^[0-9]+(\.[0-9]+)+$' | sort -V | tail -1
}

# Windows profile that has Inventor settings. Honors $WIN_USER.
detect_win_user() {
    if [ -n "${WIN_USER:-}" ]; then printf '%s\n' "$WIN_USER"; return; fi
    local d n best="" fallback=""
    for d in "$WIN_ROOT/Users"/*/; do
        n="$(basename "$d")"
        case "$n" in
            Public|Default|"Default User"|"All Users"|defaultuser*|WDAGUtilityAccount) continue ;;
        esac
        [ -f "$d/NTUSER.DAT" ] || continue
        [ -z "$fallback" ] && fallback="$n"
        if [ -d "$d/AppData/Roaming/Autodesk/Inventor $INV_YEAR" ]; then best="$n"; break; fi
    done
    printf '%s\n' "${best:-$fallback}"
}

# Linux username as uppercase hex: the IDSDK IPC directory name.
idsdk_user_hex() { printf '%s' "$USER" | od -An -tx1 | tr -d ' \n' | tr '[:lower:]' '[:upper:]'; }
IDSDK_IPC_ROOT="$P_C/ProgramData/Autodesk/IDSDK/$(idsdk_user_hex)/interprocess"

# Version detection from the Windows source (used while building the prefix)
detect_source_versions() {
    ASC_VER="${ASC_VER:-$(latest_version_dir "$WIN_ASC_BASE")}"
    LIC_VER="${LIC_VER:-$(latest_version_dir "$WIN_LIC_BASE")}"
}

# Version detection from the built prefix (used at launch time; Windows not needed)
detect_prefix_versions() {
    LIC_VER="${LIC_VER:-$(latest_version_dir "$P_LIC_BASE")}"
    ASC_VER="${ASC_VER:-$(latest_version_dir "$P_ASC_BASE")}"
}

# A string value from the exported .reg file.
#   reg_value 'Inventor\RegistryVersion30.0' ClientVersion
# The key is matched literally as the END of the key path. Handles plain
# "..." strings and hivexregedit's default hex(1)/hex(2) UTF-16LE encoding.
reg_value() {
    [ -f "$REG_FILE" ] || return 0
    RV_KEY="\\$1]" RV_NAME="\"$2\"=" awk '
        function hexval(c) { return index("0123456789abcdef", tolower(c)) - 1 }
        function utf16(s,   out, i, n, b) {
            gsub(/[^0-9a-fA-F,]/, "", s); n = split(s, b, ",")
            for (i = 1; i < n; i += 2)
                if (b[i] != "00" || b[i+1] != "00") out = out sprintf("%c", hexval(substr(b[i],1,1))*16 + hexval(substr(b[i],2,1)))
            return out
        }
        { sub(/\r$/, "") }
        /^\[/ { k = ENVIRON["RV_KEY"]; inkey = (length($0) >= length(k) && substr($0, length($0) - length(k) + 1) == k); next }
        !inkey { next }
        cont { v = v $0; if ($0 !~ /\\$/) { print utf16(v); exit } ; next }
        index($0, ENVIRON["RV_NAME"]) == 1 {
            v = substr($0, length(ENVIRON["RV_NAME"]) + 1)
            if (v ~ /^"/) { sub(/^"/, "", v); sub(/"$/, "", v); print v; exit }
            if (v ~ /^hex\([12]\):/) { sub(/^hex\([12]\):/, "", v); if (v ~ /\\$/) { cont = 1; next } ; print utf16(v); exit }
        }
    ' "$REG_FILE"
}

# Identity Manager versions referenced in the registry export (one per line)
reg_idmgr_versions() {
    [ -f "$REG_FILE" ] || return 0
    grep -aoE 'AdskIdentityManager\\[0-9]+(\.[0-9]+)+\]' "$REG_FILE" \
        | grep -oE '[0-9]+(\.[0-9]+)+' | sort -uV
}

# FileVersion from a PE file's version resource, e.g. 30.40.43500.0000
inv_file_version() {
    [ -f "$1" ] || return 0
    strings -el "$1" 2>/dev/null | grep -A1 -m1 -x FileVersion | tail -1 | grep -E '^[0-9]+(\.[0-9]+)+$' || true
}

wine_version() { wine --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+(\.[0-9]+)?' | head -1; }

# Directory holding the system's 64-bit PE builtin DLLs (where wbemprox.dll lives)
wine_pe_dir() {
    local d bin
    bin="$(command -v wine 2>/dev/null || true)"
    for d in \
        "${bin:+$(dirname "$(readlink -f "$bin")")/../lib/wine/x86_64-windows}" \
        /usr/lib/wine/x86_64-windows /usr/lib64/wine/x86_64-windows \
        /usr/local/lib/wine/x86_64-windows; do
        [ -n "$d" ] && [ -f "$d/wbemprox.dll" ] && { readlink -f "$d"; return; }
    done
}

# The winum build the Wine in PATH belongs to ("winum-11.20-1-x86_64"), from
# the BUILDINFO next to its bin/; empty for any other Wine.
wine_winum_name() {
    local bin root
    bin="$(command -v wine 2>/dev/null)" || return 0
    root="$(dirname "$(dirname "$(readlink -f "$bin")")")"
    [ -f "$root/BUILDINFO" ] || return 0
    head -1 "$root/BUILDINFO" | grep -q '^winum' || return 0
    sed -n 's/^name: *//p' "$root/BUILDINFO" | head -1
}

# The Wine runtime a prefix is updated for: `wine --version` plus the winum
# build (from BUILDINFO), e.g. "wine-11.20 winum-11.20-1-x86_64" - the
# version alone is "wine-11.20" for this project's former wine-inventor-11.20-6
# and for winum-11.20-1 alike.
wine_runtime_id() { local w; w="$(wine_winum_name)"; echo "$(wine --version 2>/dev/null)${w:+ $w}"; }

# Was the prefix last updated for another Wine than the one in PATH? The
# prefix's state (.inventor-on-linux/state, "runtime=", written by migration
# 0002 and by launch-inventor.sh after `wineboot -u`) says so. A prefix
# without that record is compared by the copies of Wine's builtin DLLs in
# system32/syswow64 (ntdll.dll): `wineboot -i` writes them when it creates
# a prefix, `wineboot -u` does not replace them, so equal copies mean the
# prefix was made by this Wine. A Wine without that layout (Nix, some
# distributions) is never reported as different.
prefix_runtime_differs() {
    local root rt pf rec
    rec="$(sed -n 's/^runtime=//p' "$WINEPREFIX/.inventor-on-linux/state" 2>/dev/null | tail -1)"
    if [ -n "$rec" ]; then [ "$rec" != "$(wine_runtime_id)" ]; return; fi
    root="$(dirname "$(dirname "$(readlink -f "$(command -v wine)")")")"
    for rt in x86_64-windows:system32 i386-windows:syswow64; do
        pf="$WINEPREFIX/drive_c/windows/${rt#*:}/ntdll.dll"
        rt="$root/lib/wine/${rt%%:*}/ntdll.dll"
        [ -f "$rt" ] && [ -f "$pf" ] || continue
        cmp -s "$rt" "$pf" || return 0
    done
    return 1
}

# Why the prefix needs `wineboot -u` for the Wine in PATH, as one line for
# the launcher's message; empty when it does not. The two checks the
# launcher has always made, named: the Wine version the prefix was last set
# up for (.inventor-wine-version) and the runtime recorded in its state
# (prefix_runtime_differs). The version alone ("wine-11.20") is the same
# for winum-11.20-1, winum-11.20-2 and a system Wine 11.20, so the message
# used to show no difference at all (maintainer's everyday prefix,
# 2026-11-16).
prefix_update_reason() {
    local now ver rec id
    now="$(wine --version 2>/dev/null)"
    ver="$(cat "$WINEPREFIX/.inventor-wine-version" 2>/dev/null)"
    if [ "$ver" != "$now" ]; then
        echo "the prefix was last set up for ${ver:-an unknown Wine} (.inventor-wine-version), now $now"
        return 0
    fi
    rec="$(sed -n 's/^runtime=//p' "$WINEPREFIX/.inventor-on-linux/state" 2>/dev/null | tail -1)"
    id="$(wine_runtime_id)"
    if [ -n "$rec" ]; then
        [ "$rec" = "$id" ] || echo "the prefix was last updated for \"$rec\", now \"$id\" (runtime= in .inventor-on-linux/state)"
        return 0
    fi
    if prefix_runtime_differs; then
        echo "Wine's DLLs in the prefix (ntdll.dll) are not the ones of $id"
    fi
    return 0
}

# `wineboot -u` [LOGFILE]. With Microsoft's mscoree.dll in the prefix (.NET
# Framework installed in place of wine-mono), the update's 64-bit
# `rundll32 setupapi,InstallHinfSection DefaultInstall ... wine.inf` loads
# that mscoree.dll (and mscoreei.dll) and the .NET shim shows "This
# application could not be started" until someone closes it (measured on a
# copy of a 2027 prefix with .NET 4.8, 2026-11-11; NoGuiFromShim=1 did not
# stop it). With mscoree disabled for the update alone, the window does not
# come; the .NET installer has registered mscoree already, and an update
# that cannot load it cannot bring wine-mono back either. A prefix on
# wine-mono keeps its mscoree, so the update can still update wine-mono.
wine_update_prefix() {
    local log="${1:-$LOGDIR/setup-wine.log}" f="$P_C/windows/system32/mscoree.dll"
    if [ -f "$f" ] && ! grep -qs WINE_MONO_OVERRIDES "$f"; then
        WINEDLLOVERRIDES="${WINEDLLOVERRIDES:+$WINEDLLOVERRIDES;}mscoree=d" wineboot -u >>"$log" 2>&1
    else
        wineboot -u >>"$log" 2>&1
    fi
}

# Microsoft's .NET Framework 4.8 in the prefix (not wine-mono): its CLR in
# both Framework folders, Microsoft's mscoree.dll in system32 and syswow64
# (there, and not Wine's mono-backed one, which carries WINE_MONO_OVERRIDES),
# and mscoree loaded native. dotnet48_why prints the first condition that
# fails (nothing when all hold); dotnet48_present is its exit status.
dotnet48_why() {
    local d fw out
    for fw in Framework64 Framework; do
        [ -f "$P_C/windows/Microsoft.NET/$fw/v4.0.30319/clr.dll" ] \
            || { echo "no windows/Microsoft.NET/$fw/v4.0.30319/clr.dll in $WINEPREFIX"; return 1; }
    done
    for d in system32 syswow64; do
        [ -f "$P_C/windows/$d/mscoree.dll" ] || { echo "no windows/$d/mscoree.dll in $WINEPREFIX"; return 1; }
        if grep -qs WINE_MONO_OVERRIDES "$P_C/windows/$d/mscoree.dll"; then
            echo "windows/$d/mscoree.dll is Wine's mono one"; return 1
        fi
    done
    # the whole output first, then grep: no pipe that pipefail could fail
    out="$(WINEDEBUG=-all wine_capture reg query 'HKCU\Software\Wine\DllOverrides' /v mscoree)" || true
    if ! printf '%s\n' "$out" | grep -qiE '^[[:space:]]*mscoree[[:space:]]+REG_SZ[[:space:]]+native'; then
        echo "DllOverrides mscoree is not native (wine: $(command -v wine || echo none), WINEPREFIX=$WINEPREFIX," \
             "reg query: $(printf '%s' "$out" | tr -d '\r' | tr '\n' ' ' | cut -c1-200))"
        return 1
    fi
}
dotnet48_present() { dotnet48_why >/dev/null; }

# The add-ins off by default in this prefix: INV_DEFAULT_DISABLED_ADDINS, plus
# INV_DOTNET48_ADDINS when .NET Framework 4.8 is missing. One name per line.
inv_default_disabled_addins() {
    printf '%s\n' "${INV_DEFAULT_DISABLED_ADDINS[@]}"
    dotnet48_present || printf '%s\n' "${INV_DOTNET48_ADDINS[@]}"
}

# ProgramData add-ins (P_PD_ADDINS): paths below <dir> of the files named
# exactly NAME (any case), in subfolders up to four levels deep.
pd_addins_matching() {  # <dir> <name>
    [ -d "$1" ] || return 0
    find "$1" -mindepth 1 -maxdepth 4 -type f -iname "$2" -printf '%P\n' 2>/dev/null | sort
}
# Turn off the ProgramData add-in NAME: each copy moves to P_PD_ADDINS_OFF
# with its relative path, which is printed. A copy already off is left alone.
pd_addin_disable() {  # <name>
    local rel
    while IFS= read -r rel; do
        [ -n "$rel" ] || continue
        if [ -e "$P_PD_ADDINS_OFF/$rel" ]; then
            warn "$rel is on in ProgramData and also in Addins.disabled/programdata - left as it is"
            continue
        fi
        mkdir -p "$P_PD_ADDINS_OFF/$(dirname "$rel")"
        mv -n -- "$P_PD_ADDINS/$rel" "$P_PD_ADDINS_OFF/$rel"
        printf '%s\n' "$rel"
    done < <(pd_addins_matching "$P_PD_ADDINS" "$1")
}
# Turn on the ProgramData add-in NAME again: back to its folder (printed).
pd_addin_enable() {  # <name>
    local rel
    while IFS= read -r rel; do
        [ -n "$rel" ] || continue
        if [ -e "$P_PD_ADDINS/$rel" ]; then
            warn "$rel is in ProgramData already - its disabled copy is left as it is"
            continue
        fi
        mkdir -p "$P_PD_ADDINS/$(dirname "$rel")"
        mv -n -- "$P_PD_ADDINS_OFF/$rel" "$P_PD_ADDINS/$rel"
        printf '%s\n' "$rel"
    done < <(pd_addins_matching "$P_PD_ADDINS_OFF" "$1")
}

# Move add-ins from the old Bin\Addins\disabled\ (still scanned by Inventor)
# to P_ADDINS_OFF. Safe to call any time.
migrate_disabled_addins() {
    local old="$P_ADDINS/disabled" f
    [ -d "$old" ] || return 0
    mkdir -p "$P_ADDINS_OFF/libs"
    for f in "$old"/*.addin "$old"/*.Addin "$old"/*.ADDIN; do
        [ -f "$f" ] && mv -f "$f" "$P_ADDINS_OFF/"
    done
    if [ -d "$old/libs" ]; then
        for f in "$old/libs"/*; do [ -f "$f" ] && mv -f "$f" "$P_ADDINS_OFF/libs/"; done
        rmdir "$old/libs" 2>/dev/null || true
    fi
    rmdir "$old" 2>/dev/null || warn "could not remove $old (not empty?)"
    info "moved disabled add-ins out of Bin\\Addins (Inventor scans its subfolders)"
}

# --- DXVK --------------------------------------------------------------------

# What install_dxvk / install_vkd3d will do, for progress messages.
dxvk_label() {
    case "$INV_DXVK" in
        system) echo "system setup_dxvk" ;;
        none) echo "provided elsewhere" ;;
        *) echo "$DXVK_VER, pinned" ;;
    esac
}
vkd3d_label() {
    case "$INV_VKD3D" in
        off) echo off ;;
        none) echo "provided elsewhere" ;;
        *) echo "$VKD3D_VER, pinned" ;;
    esac
}

# --- product profiles ----------------------------------------------------------
# What the shared core does for each product: scripts/profiles/<product>.json,
# read by profile.py (the shell never parses JSON). INV_PRODUCT chooses the
# profile (set near the top of this file).
profile_load() {   # sets PROFILE_PRODUCT, PROFILE_NAME, PROFILE_DXVK, PROFILE_VKD3D, PROFILE_D3DCOMPILER
    local out
    out="$(python3 -I "$COMMON_DIR/profile.py" shell "$INV_PRODUCT")" ||
        { err "no usable product profile for INV_PRODUCT=$INV_PRODUCT (scripts/profiles/)"; return 1; }
    eval "$out"
}

# Download (once, cached in DOWNLOAD_DIR), verify, and copy DXVK into the prefix.
# d3dcompiler_47: native as in the original setup (Inventor brings the DLL),
# or what the product's profile says (cfg_graphics sets PROFILE_D3DCOMPILER).
install_dxvk() {
    if [ "$INV_DXVK" = none ]; then
        # Not DXVK's: the product's own d3dcompiler_47, as in the original setup.
        wine_reg_add 'HKCU\Software\Wine\DllOverrides' /v d3dcompiler_47 /t REG_SZ /d "${PROFILE_D3DCOMPILER:-native}"
        info "DXVK not installed in the prefix (INV_DXVK=none)"
        return 0
    fi
    if [ "$INV_DXVK" = system ]; then
        command -v setup_dxvk >/dev/null || die "INV_DXVK=system but setup_dxvk is not installed"
        setup_dxvk install >>"$LOGDIR/setup-wine.log" 2>&1
    else
        local tgz="$DOWNLOAD_DIR/dxvk-$DXVK_VER.tar.gz" tmp d
        local url="https://github.com/doitsujin/dxvk/releases/download/v$DXVK_VER/dxvk-$DXVK_VER.tar.gz"
        mkdir -p "$DOWNLOAD_DIR"
        if [ ! -f "$tgz" ]; then
            info "downloading $url"
            curl -fL --retry 3 -o "$tgz.part" "$url" || die "DXVK download failed"
            mv "$tgz.part" "$tgz"
        fi
        if ! echo "$DXVK_SHA256  $tgz" | sha256sum -c --quiet - >/dev/null 2>&1; then
            rm -f "$tgz"
            die "DXVK $DXVK_VER checksum mismatch - file deleted. (Changed DXVK_VER? Set DXVK_SHA256 too.)"
        fi
        ok "DXVK $DXVK_VER sha256 verified"
        tmp="$(mktemp -d)"
        tar -xzf "$tgz" -C "$tmp"
        for d in "${DXVK_DLLS[@]}"; do
            cp "$tmp/dxvk-$DXVK_VER/x64/$d.dll" "$P_C/windows/system32/"
            if [ -d "$P_C/windows/syswow64" ]; then cp "$tmp/dxvk-$DXVK_VER/x32/$d.dll" "$P_C/windows/syswow64/"; fi
        done
        rm -rf "$tmp"
    fi
    # native = load DXVK's DLLs instead of Wine's wined3d; d3dcompiler_47 as above
    for d in "${DXVK_DLLS[@]}"; do
        wine_reg_add 'HKCU\Software\Wine\DllOverrides' /v "$d" /t REG_SZ /d native
    done
    wine_reg_add 'HKCU\Software\Wine\DllOverrides' /v d3dcompiler_47 /t REG_SZ /d "${PROFILE_D3DCOMPILER:-native}"
}

# Same for vkd3d-proton (Direct3D 12). INV_VKD3D=off: Wine's builtin d3d12 again.
install_vkd3d() {
    local d
    if [ "$INV_VKD3D" = none ]; then
        info "vkd3d-proton not installed in the prefix (INV_VKD3D=none)"
        return 0
    fi
    if [ "$INV_VKD3D" = off ]; then
        for d in "${VKD3D_DLLS[@]}"; do
            # builtin explicitly: vkd3d-proton's DLLs may still be in system32
            wine_reg_add 'HKCU\Software\Wine\DllOverrides' /v "$d" /t REG_SZ /d builtin
        done
        info "vkd3d-proton off (INV_VKD3D=off) - Wine's own d3d12"
        return 0
    fi
    local tzst="$DOWNLOAD_DIR/vkd3d-proton-$VKD3D_VER.tar.zst" tmp
    fetch_vkd3d || die "vkd3d-proton $VKD3D_VER: no verified download (offline? Changed VKD3D_VER? Set VKD3D_SHA256 and VKD3D_URL too.)"
    tmp="$(mktemp -d)"
    tar --zstd -xf "$tzst" -C "$tmp" || { rm -rf "$tmp"; die "unpacking vkd3d-proton failed (zstd missing?)"; }
    for d in "${VKD3D_DLLS[@]}"; do
        cp "$tmp/vkd3d-proton-$VKD3D_VER/x64/$d.dll" "$P_C/windows/system32/"
        if [ -d "$P_C/windows/syswow64" ]; then cp "$tmp/vkd3d-proton-$VKD3D_VER/x86/$d.dll" "$P_C/windows/syswow64/"; fi
    done
    rm -rf "$tmp"
    for d in "${VKD3D_DLLS[@]}"; do
        wine_reg_add 'HKCU\Software\Wine\DllOverrides' /v "$d" /t REG_SZ /d native
    done
}

# The archive in DOWNLOAD_DIR, downloaded if needed and SHA-256 checked.
# Returns MIG_DEFER (75) when it cannot be had: migration 0009 runs at a
# launcher start, which must not need the network (install_vkd3d dies).
fetch_vkd3d() {
    local tzst="$DOWNLOAD_DIR/vkd3d-proton-$VKD3D_VER.tar.zst"
    mkdir -p "$DOWNLOAD_DIR"
    if [ ! -f "$tzst" ]; then
        info "downloading $VKD3D_URL"
        if ! curl -fL --retry 3 --connect-timeout 15 --max-time 300 -o "$tzst.part" "$VKD3D_URL"; then
            rm -f "$tzst.part"
            warn "vkd3d-proton download failed (offline?)"
            return 75
        fi
        mv "$tzst.part" "$tzst"
    fi
    if ! echo "$VKD3D_SHA256  $tzst" | sha256sum -c --quiet - >/dev/null 2>&1; then
        rm -f "$tzst"
        warn "vkd3d-proton $VKD3D_VER checksum mismatch - file deleted"
        return 75
    fi
    ok "vkd3d-proton $VKD3D_VER sha256 verified"
}

vkd3d_ok() {   # 0 when the prefix's d3d12/d3d12core are those of the pinned vkd3d-proton
    local e n f
    for e in $VKD3D_DLL_SHA256; do
        n="${e%%=*}"
        case "$n" in
            x64/*) f="$P_C/windows/system32/${n#x64/}" ;;
            x86/*) [ -d "$P_C/windows/syswow64" ] || continue; f="$P_C/windows/syswow64/${n#x86/}" ;;
            *) continue ;;
        esac
        [ -f "$f" ] && echo "${e#*=}  $f" | sha256sum -c --quiet - >/dev/null 2>&1 || return 1
    done
}

# --- tar.exe -------------------------------------------------------------------
# libarchive's signed Windows build of bsdtar as tar.exe (Windows 10 ships
# bsdtar as System32\tar.exe; Wine has none). Pinned values in bsdtar.env,
# shared with install-from-image.py, which does the same before the packages.
bsdtar_ok() {   # 0 when every tar.exe in the prefix is the pinned bsdtar.exe
    local d f
    # shellcheck source=bsdtar.env
    source "${INV_BSDTAR_ENV:-$COMMON_DIR/bsdtar.env}"   # INV_BSDTAR_ENV: tests only
    for d in system32 syswow64; do
        [ "$d" = syswow64 ] && [ ! -d "$P_C/windows/syswow64" ] && continue
        f="$P_C/windows/$d/tar.exe"
        [ -f "$f" ] && echo "$BSDTAR_EXE_SHA256  $f" | sha256sum -c --quiet - >/dev/null 2>&1 || return 1
    done
}

install_bsdtar() {
    # shellcheck source=bsdtar.env
    source "${INV_BSDTAR_ENV:-$COMMON_DIR/bsdtar.env}"   # INV_BSDTAR_ENV: tests only
    local zip="$DOWNLOAD_DIR/$BSDTAR_ZIP" d doc
    mkdir -p "$DOWNLOAD_DIR"
    # Run by migration 0006 at a launcher start, which must not need the
    # network: a download that fails or a file that does not match returns
    # MIG_DEFER (75) - the runner puts the step off and Inventor starts.
    # tar.exe is only needed to install the Electrical Catalog Browser, and
    # install-from-image.py puts it in place itself before the packages.
    if [ ! -f "$zip" ]; then
        info "downloading $BSDTAR_URL"
        if ! curl -fL --connect-timeout 15 --max-time 300 -o "$zip.part" "$BSDTAR_URL"; then
            rm -f "$zip.part"
            warn "bsdtar download failed (offline?) - tar.exe is needed only to install the Electrical Catalog Browser"
            return 75
        fi
        mv "$zip.part" "$zip"
    fi
    if ! echo "$BSDTAR_SHA256  $zip" | sha256sum -c --quiet - >/dev/null 2>&1; then
        rm -f "$zip"
        warn "$BSDTAR_ZIP checksum mismatch - file deleted"
        return 75
    fi
    ok "bsdtar $BSDTAR_VER sha256 verified"
    for d in system32 syswow64; do
        [ "$d" = syswow64 ] && [ ! -d "$P_C/windows/syswow64" ] && continue
        python3 -I -c 'import sys, zipfile; open(sys.argv[3], "wb").write(zipfile.ZipFile(sys.argv[1]).read(sys.argv[2]))' \
            "$zip" "$BSDTAR_MEMBER" "$P_C/windows/$d/tar.exe"
    done
    doc="$WINEPREFIX/.inventor-on-linux/doc/libarchive-$BSDTAR_VER"
    mkdir -p "$doc"
    cp "$COMMON_DIR/licenses/libarchive-$BSDTAR_VER-COPYING" "$doc/COPYING"
    bsdtar_ok || die "tar.exe in the prefix is not the expected bsdtar.exe"
}

# --- isolation ---------------------------------------------------------------
# Limits what the Windows programs SEE: drive letters and the user's shell
# folders. This is not a security boundary - Wine programs run as your user and
# can still reach Unix paths directly (e.g. \\?\unix\...). It stops file
# dialogs, drive scans and default save locations from touching the rest of
# the system. For a real boundary see docs/arch-hyprland.md (bubblewrap).

# Filesystem part: safe to run on every launch (no Wine needed).
sandbox_fs() {
    [ "$INV_SANDBOX" = 1 ] || return 0
    local dd="$WINEPREFIX/dosdevices" l n
    [ -d "$dd" ] || return 0
    for l in "$dd"/*; do
        n="$(basename "$l")"
        case "$n" in
            c:) ;;                                   # the prefix's own drive_c
            [a-z]:|[a-z]::) rm -f -- "$l" ;;          # z: -> /, raw devices, auto-mounted media
        esac
    done
    if [ -n "$INV_DATA_DIR" ]; then
        mkdir -p "$INV_DATA_DIR"
        ln -sfn "$INV_DATA_DIR" "$dd/d:"
    fi
    local i=0 f
    for f in "${INV_FONT_DIRS[@]}"; do
        [ -d "$f" ] || continue
        [ "$i" -lt "${#INV_FONT_LETTERS[@]}" ] || break
        ln -sfn "$f" "$dd/${INV_FONT_LETTERS[$i]}:"
        i=$((i + 1))
    done
    # Desktop, Documents, Downloads, ... are symlinks into $HOME by default:
    # replace every directory symlink that leaves the prefix with a real directory.
    local prefix_real data_real=""; prefix_real="$(readlink -f "$WINEPREFIX")"
    [ -n "$INV_DATA_DIR" ] && data_real="$(readlink -f "$INV_DATA_DIR")"
    while IFS= read -r -d '' l; do
        case "$(readlink -f "$l")" in
            "$prefix_real"/*) ;;
            "${data_real:-/nonexistent}") ;;                  # Documents -> your Inventor folder (below)
            *) if [ -d "$l" ]; then rm -f -- "$l"; mkdir -p -- "$l"; fi ;;
        esac
    done < <(find "$P_C/users" -maxdepth 4 -type l -print0 2>/dev/null)
    # Documents = your Inventor folder (D:): Inventor's Save/Open dialogs start
    # there, so files don't end up hidden in the prefix. What is already in the
    # prefix's Documents is moved over (nothing is overwritten).
    local docs="$P_USER/Documents" e
    if [ -n "$data_real" ] && [ -d "$P_USER" ] && [ "$(readlink -f "$docs")" != "$data_real" ]; then
        if [ -d "$docs" ] && [ ! -L "$docs" ]; then
            for e in "$docs"/* "$docs"/.[!.]*; do
                [ -e "$e" ] || continue
                [ -e "$data_real/$(basename "$e")" ] || mv -- "$e" "$data_real/"
            done
            rmdir -- "$docs" 2>/dev/null || mv -- "$docs" "$docs.old-$(date +%s)"
        fi
        rm -f -- "$docs"
        ln -s "$data_real" "$docs"
    fi
    # Don't let wineboot re-create the links/drives automatically after a Wine
    # update; launch-inventor.sh runs the update itself and re-applies this.
    echo disable > "$WINEPREFIX/.update-timestamp"
}

# Font paths Wine stored while a font folder had no drive letter look like
# "\\??\\unix\\usr\\share\\fonts\\..." (in system.reg). Deleting Wine's
# "External Fonts" list makes it re-register every font with the current
# drive letters on the next start. Run only with no wineserver running.
fix_font_registry() {
    [ -f "$WINEPREFIX/system.reg" ] || return 0
    local n
    n=$(grep -cF '??\\unix\\' "$WINEPREFIX/system.reg" || true)
    [ "${n:-0}" -gt 0 ] || return 0
    info "    $n font path(s) without a drive letter in the registry - re-registering fonts"
    wine_stop
    wine_q reg delete 'HKCU\Software\Wine\Fonts\External Fonts' /f || true
    wine_stop
}

# Registry part: hides the "/" (unixfs) entry in file dialogs. Needs Wine.
sandbox_reg() {
    [ "$INV_SANDBOX" = 1 ] || return 0
    wine_q reg delete 'HKLM\Software\Microsoft\Windows\CurrentVersion\Explorer\Desktop\Namespace\{9D20AAE8-0625-44B0-9CA7-71889C2254D9}' /f || true
}

# WebView2 (App Home page, licensing dialog, notifications) under Wine.
# Runtime 15x's GPU process dies on a CHECK three times and the browser exits
# ("GPU process isn't usable. Goodbye.") -> white windows. What made it render:
#   - msedgewebview2.exe reported as Windows 7 (Wine AppDefaults), so Chromium
#     avoids the Windows 10 presentation paths Wine lacks;
#   - wined3d instead of DXVK (and Wine's d3d12, not vkd3d-proton) for msedgewebview2.exe only (wined3d accepts a
#     D3D_DRIVER_TYPE_WARP device, DXVK rejects it);
#   - switches via the HKLM WebView2 policy - the WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS
#     environment variable does not reach the browsers started by
#     AdskLicensingAgent / Inventor.
webview2_reg() {
    local k='HKCU\Software\Wine\AppDefaults\msedgewebview2.exe' d app
    wine_reg_add "$k" /v Version /t REG_SZ /d win7
    for d in d3d11 dxgi d3d10core d3d9 d3d12 d3d12core; do wine_reg_add "$k\\DllOverrides" /v "$d" /t REG_SZ /d builtin; done
    k='HKLM\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments'
    for app in '*' AdskLicensingAgent.exe AdskIdentityManager.exe; do
        wine_reg_add "$k" /v "$app" /t REG_SZ /d "$INV_WEBVIEW2_ARGS"
    done
    wine_reg_add "$k" /v Inventor.exe /t REG_SZ /d "$INV_WEBVIEW2_ARGS_INVENTOR"
}

# Copy a Linux file into C:\windows\temp and print its Windows path, so Wine
# can open it without a Z: drive.
to_wine_temp() {
    local dst
    dst="$P_C/windows/temp/$(basename "$1")"
    mkdir -p "$P_C/windows/temp"
    cp -f "$1" "$dst"
    printf 'C:\\windows\\temp\\%s\n' "$(basename "$1")"
}

# Import a .reg file into the prefix.
# Wine's regedit treats a file WITHOUT a UTF-16 byte-order mark as ANSI and
# widens every byte of hex(1)/hex(2)/hex(7) data to its own character. The
# hivexregedit export stores strings as UTF-16LE bytes, so "False" (46,00,61,00,...)
# would become "F\0a\0l\0s\0e\0" - which is how InfoCenter crashed Inventor
# (FormatException: 'False' is not a valid Boolean). Converting the whole file
# to UTF-16LE with a BOM makes regedit take the bytes as they are.
import_reg_file() {
    local src="$1" name tmp
    name="$(basename "$src" .reg)-utf16.reg"
    tmp="$P_C/windows/temp/$name"
    mkdir -p "$P_C/windows/temp"
    { printf '\xff\xfe'; iconv -f UTF-8 -t UTF-16LE "$src"; } > "$tmp" || die "iconv failed for $src"
    wine_q regedit /S "C:\\windows\\temp\\$name"
    rm -f "$tmp"
}

mkdir -p "$LOGDIR"
