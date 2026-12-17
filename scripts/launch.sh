#!/bin/bash
# Launch a product under Wine with its required services, in order:
#   Identity Manager (SSO) -> Licensing Service -> the product's program
# Works from a terminal or from the app-launcher entry (logs go to logs/).
#
#   bash scripts/launch.sh [--product NAME] [--year YEAR] [--app vault] [FILES...]
#
# --product: a profile in scripts/profiles/ (default INV_PRODUCT, inventor);
# --year: the release (default: as common.sh chooses, INV_YEAR); --app vault
# (or INV_APP=vault) starts Vault Explorer instead of Inventor (the Vault
# client of the same release, installed into Inventor's prefix from its
# Create Installer); Inventor opened from Vault then finds the services
# running. scripts/launch-inventor.sh is this with --product inventor.
# A product whose profile says "experimental" (Revit) starts only with
# INV_EXPERIMENTAL_PRODUCTS=1; Inventor is supported, AutoCAD beta.

set -uo pipefail
while [ $# -gt 0 ]; do
    case "$1" in
        --product) export INV_PRODUCT="${2:?--product needs a name}"; shift 2 ;;
        --year) export INV_YEAR="${2:?--year needs a release}"; shift 2 ;;
        --app) export INV_APP="${2:?--app needs a name}"; shift 2 ;;
        -h|--help) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        --) shift; break ;;
        *) break ;;
    esac
done
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/lib/common.sh"
# the product's short name in messages: Inventor, AutoCAD, ...
P_NAME="${INV_PRODUCT_NAME#Autodesk }"
if [ "$INV_PRODUCT_STATUS" = experimental ] && [ -z "${INV_EXPERIMENTAL_PRODUCTS:-}" ]; then
    err "starting $P_NAME is not part of this project yet (README, Plans)"
    exit 1
fi

export WINEDEBUG="${WINEDEBUG:-err+all,fixme-all}"
export DXVK_LOG_LEVEL="${DXVK_LOG_LEVEL:-info}"
export WINE_LARGE_ADDRESS_AWARE=1
# DXVK (Direct3D 9-11) and vkd3d-proton (Direct3D 12) on the same GPU
[ -n "$INV_GPU" ] && export DXVK_FILTER_DEVICE_NAME="$INV_GPU" VKD3D_FILTER_DEVICE_NAME="$INV_GPU"
# msquic= : stops .NET 8 crashing in its QUIC networking stack (README, Key Discovery #6)
export WINEDLLOVERRIDES="${WINEDLLOVERRIDES:+$WINEDLLOVERRIDES;}msquic="

TS=$(date +%Y%m%d-%H%M%S)
IDSERVICES_LOG="$P_USER/AppData/Local/Autodesk/Identity Services/Log/IdServices.log"
detect_prefix_versions
LIC_EXE="C:\\Program Files (x86)\\Common Files\\Autodesk Shared\\AdskLicensing\\$LIC_VER\\AdskLicensingService\\AdskLicensingService.exe"
IDMGR_EXE='C:\Program Files\Autodesk\AdskIdentityManager\Current\AdskIdentityManager.exe'

notify() { command -v notify-send >/dev/null && notify-send -a "$P_NAME" "$INV_PRODUCT_NAME" "$*" || true; }

MAIN_EXE="$P_C/${INV_PRODUCT_EXE//\{year\}/$INV_YEAR}"
[ -f "$MAIN_EXE" ] || { err "prefix not built: $MAIN_EXE missing"; notify "Prefix not built - run the installer again"; exit 1; }
[ -n "$LIC_VER" ] || { err "AdskLicensing not found in prefix"; exit 1; }

INV_APP="${INV_APP:-$INV_PRODUCT}"
[ "$INV_PRODUCT" = inventor ] || [ "$INV_APP" = "$INV_PRODUCT" ] || { err "--app $INV_APP is for Inventor's prefix"; exit 1; }
case "$INV_APP" in
    inventor) APP_DIR="$P_INV/Bin" APP_EXE=Inventor.exe ;;
    "$INV_PRODUCT") APP_DIR="$(dirname "$MAIN_EXE")" APP_EXE="$(basename "$MAIN_EXE")" ;;
    vault)
        # Vault's .NET host uses the working directory as content root, and a
        # Linux folder without a drive letter (no Z: with isolation) makes it
        # fail with DirectoryNotFoundException "...\unix\home\...": start it
        # from its own folder.
        APP_DIR="$(ls -d "$P_C/Program Files/Autodesk/Vault Client "*/Explorer 2>/dev/null | tail -1)"
        APP_EXE=Connectivity.Vault.exe
        # Neither release nor prefix given (a terminal, not the menu entry):
        # the release would be 2026 when its prefix holds Inventor, though the
        # Vault client is in another one (maintainer, 2026-12-05) - take the
        # newest installed release whose prefix has it.
        if [ ! -f "$APP_DIR/$APP_EXE" ] && [ "$INV_YEAR_GIVEN" -eq 0 ] && [ "$INV_PREFIX_SOURCE" != environment ] &&
           [ -z "${_INV_VAULT_FOUND:-}" ]; then
            while IFS=$'\t' read -r _y _p; do
                if ls "$_p/drive_c/Program Files/Autodesk/Vault Client "*/Explorer/"$APP_EXE" >/dev/null 2>&1; then
                    info "Vault client found with Inventor $_y in $_p"
                    exec env INV_YEAR="$_y" INV_PREFIX="$_p" _INV_VAULT_FOUND=1 bash "$0" "$@"
                fi
            done < <(inventor_installs | sort -rn -k1,1)
        fi
        [ -f "$APP_DIR/$APP_EXE" ] || { err "Vault client not installed in $INV_PREFIX - give its Create Installer (Create_Installer_PLC0000006_...) to scripts/install.sh, or export INV_YEAR=<year> for another release's prefix"; exit 1; }
        # Vault is DPI unaware; above 96 DPI its CefSharp start page lands in
        # the wrong place. Migration 0014 sets dpiAwareness=1 for it, so it
        # scales itself. Started next to a running Inventor below, the
        # prefix had the migrations at Inventor's start.
        ;;
    *) err "INV_APP must be inventor or vault"; exit 1 ;;
esac

# Files to open (from the file manager or the command line): Linux paths ->
# the Windows paths the prefix sees. With isolation that is only D: (your
# Inventor folder) and C: (the prefix itself).
WIN_ARGS=()
for a in "$@"; do
    # options and Windows paths pass through unchanged
    case "$a" in -*) WIN_ARGS+=("$a"); continue ;; esac
    if [ ! -e "$a" ]; then WIN_ARGS+=("$a"); continue; fi
    p="$(realpath "$a")" w=""
    dd="$(realpath -m "${INV_DATA_DIR:-/nonexistent}")" cd_="$(realpath -m "$WINEPREFIX/drive_c")"
    if [ -n "$INV_DATA_DIR" ] && [ "${p#"$dd"/}" != "$p" ]; then w="D:/${p#"$dd"/}"
    elif [ "${p#"$cd_"/}" != "$p" ]; then w="C:/${p#"$cd_"/}"
    elif [ "$INV_SANDBOX" != 1 ]; then w="$(winepath -w "$p" 2>/dev/null)"
    fi
    if [ -z "$w" ]; then
        err "$p is outside the folders Inventor can see - move it into ${INV_DATA_DIR:-the prefix} (D:)"
        notify "Inventor can only open files in ${INV_DATA_DIR:-~/Inventor} (drive D:). Move $(basename "$p") there."
        continue
    fi
    WIN_ARGS+=("${w//\//\\}")
done
[ $# -eq 0 ] || [ ${#WIN_ARGS[@]} -gt 0 ] || exit 1

# Inventor or Vault Explorer running in this prefix (not in another release's)
RUN_PATTERN="inventor|connectivity\\.vault"
[ "$INV_PRODUCT" = inventor ] || RUN_PATTERN="${APP_EXE%.exe}"
app_running_in_prefix() {   # [pattern] (default: Inventor or Vault Explorer; another product's program)
    local pid
    for pid in $(pgrep -if "(^|[\\\\/])(${1:-$RUN_PATTERN})\\.exe( |\$)"); do
        tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null | grep -qxF "WINEPREFIX=$WINEPREFIX" && return 0
    done
    return 1
}

# The other program of the pair already runs in this prefix: its launcher set
# the prefix up (services, isolation) and keeps it until both are closed, so
# only start this one - a second setup would wipe the running Identity
# Manager's state.
if [ "$INV_APP" = vault ] && app_running_in_prefix; then
    info "starting Vault Explorer next to the running Inventor/Vault"
    cd "$APP_DIR" && wine "$APP_EXE" >>"$LOGDIR/vault-$(date +%Y%m%d-%H%M%S).log" 2>&1 &
    exit 0
fi
if [ "$INV_APP" = inventor ] && ! app_running_in_prefix inventor && app_running_in_prefix 'connectivity\.vault'; then
    info "starting Inventor next to the running Vault Explorer"
    cd "$APP_DIR" && wine "$APP_EXE" "${WIN_ARGS[@]}" >>"$LOGDIR/inventor-$(date +%Y%m%d-%H%M%S).log" 2>&1 &
    exit 0
fi
if [ "$INV_PRODUCT" = inventor ] && pgrep -if '(^|[\\/])inventor\.exe( |$)' >/dev/null; then
    if [ ${#WIN_ARGS[@]} -gt 0 ]; then
        # hand the files to the running Inventor (Windows' "open" for the file type)
        for w in "${WIN_ARGS[@]}"; do info "opening $w in the running Inventor"; wine start "$w" >/dev/null 2>&1 & done
        exit 0
    fi
    warn "Inventor is already running"
    notify "Inventor is already running"
    exit 0
fi

# Inventor needs the fixes in winum (Stress Analysis, Design Accelerator,
# dialogs, ...). winum is either installed by get-wine.sh (INV_WINE=auto or
# bundled) or put in PATH by the user (INV_WINE=system); any other Wine has
# none of them.
if [ "$INV_WINE" = bundled ] && [ "$INV_WINE_ACTIVE" != bundled ]; then
    err "INV_WINE=bundled but winum is not installed: bash $SCRIPTS_DIR/get-wine.sh"
    notify "winum is not installed - run get-wine.sh"; exit 1
fi
if [ "$INV_WINE_OUTDATED" = 1 ]; then
    warn "using $INV_WINE_DIR - $INV_WINE_NAME is the current one: bash $SCRIPTS_DIR/get-wine.sh"
    notify "A newer winum for Inventor is available - run get-wine.sh"
fi
INV_WINUM="$(wine_winum_name)"
if [ "$INV_WINE_ACTIVE" = system ] && [ -z "$INV_WINUM" ]; then
    info "Wine $(wine_version) is not winum - Inventor's fixes are only in winum (bash $SCRIPTS_DIR/get-wine.sh)"
elif [ -n "$INV_WINUM" ] && [ "$INV_WINUM" != "$INV_WINE_NAME" ]; then
    info "Wine in use is $INV_WINUM; this project is tested with $INV_WINE_NAME"
fi
# .NET Framework 4.8 from the install image (install-from-image.py): if a
# Wine update or anything else put wine-mono back, 3D PDF and Import CAD's
# property mapping run on it again - say so.
if grep -qs '"prerequisite:dotnet48"' "$WINEPREFIX/.odis-install-state.json" && ! dotnet48_present; then
    warn ".NET Framework 4.8 is no longer complete in this prefix (wine-mono back?) - 3D PDF needs it"
    warn "run the product image again: python3 $SCRIPTS_DIR/install-from-image.py <image> --prefix $WINEPREFIX"
fi

# The adskidmgr:// login callback (adskidmgr-callback.sh, started by the
# browser) must reach THIS prefix and its wineserver - tell it which prefix
# and which Wine are running (scripts/lib/active-session.sh).
. "$SCRIPTS_DIR/lib/active-session.sh"
ACTIVE_PREFIX_FILE="$(inv_active_session_file)"
inv_write_active_session "$WINEPREFIX" "$(dirname "$(command -v wine)")"

cleanup() { info "shutting down Wine prefix"; wineserver -k 2>/dev/null; rm -f "$ACTIVE_PREFIX_FILE"; }
trap cleanup EXIT
trap 'exit 130' INT TERM

echo "=== $P_NAME $INV_YEAR | prefix $WINEPREFIX | $(wine --version 2>/dev/null) ($INV_WINE_ACTIVE${INV_WINE_DIR:+: $INV_WINE_DIR}${INV_WINUM:+, $INV_WINUM}) | logs $LOGDIR/*-$TS.log ==="

# 0. Stale Boost.Interprocess state deadlocks Identity Manager. Wipe ALL
#    session dirs, not only 01000000 (README, Open Problem #4).
info "[0/4] cleaning IDSDK IPC state"
rm -rf -- "$IDSDK_IPC_ROOT"
mkdir -p "$IDSDK_IPC_ROOT/01000000"

[ "$INV_PRODUCT" != inventor ] || migrate_disabled_addins

info "[1/4] starting wineserver"
# Drives first: Wine records font paths in the registry when it starts, and a
# font folder without a drive letter gets a "\\??\\unix\\..." path that WPF
# cannot handle. So the font drives must exist before ANY wine process runs.
sandbox_fs
fix_font_registry
# Prefix migrations (scripts/lib/migrations/): the steps this prefix has not
# had yet, each with a backup that is put back if it fails. Seconds when
# there is nothing to do; optional steps are never run from here. After the
# font drives (above), as they may start Wine.
source "$COMMON_DIR/configure.sh"
source "$COMMON_DIR/migrations.sh"
# Inventor is not running (checked above); services left from an earlier
# session would count as a busy prefix
wine_stop
# Started from the menu, the terminal output is lost: keep the steps' messages
# in setup-wine.log too, which the notification and report.sh point to.
mkdir -p "$LOGDIR"
echo "=== $(date '+%F %T') prefix migrations ($P_NAME $INV_YEAR, $WINEPREFIX)" >> "$LOGDIR/setup-wine.log"
mig_rc=0; run_migrations 2>&1 | tee -a "$LOGDIR/setup-wine.log" || mig_rc=${PIPESTATUS[0]}
if [ "$mig_rc" -eq "$MIG_LOCKED" ]; then
    notify "$P_NAME's prefix is being updated in another window - start $P_NAME again when it has finished"
    exit 1
elif [ "$mig_rc" -ne 0 ]; then
    err "updating the prefix stopped - it is as it was before the failed step; see above and $LOGDIR/setup-wine.log"
    notify "Updating the $P_NAME prefix failed - see $LOGDIR/setup-wine.log"
    exit 1
fi
[ "$INV_PRODUCT" != inventor ] || dotnet48_notice_once
# Update the prefix only when the Wine version changed (auto-update is disabled
# by the isolation setup), then re-apply isolation in case the update re-created
# Z: or the $HOME links.
WINE_NOW="$(wine --version 2>/dev/null)"
# also a new build of the same Wine version (another winum release)
UPDATE_REASON="$(prefix_update_reason)"
if [ -n "$UPDATE_REASON" ]; then
    info "    Wine changed: $UPDATE_REASON"
    info "    updating the prefix (once, up to a minute;
          a Wine window about updating the configuration shows meanwhile - that is normal)"
    wine_update_prefix "$LOGDIR/inventor-$TS.log"
    wineserver -w
    sandbox_reg
    echo "$WINE_NOW" > "$WINEPREFIX/.inventor-wine-version"
    mig_state_set runtime "$(wine_runtime_id)"
fi
# a prefix made by this Wine, without a record yet: record it
[ -n "$(mig_state_get runtime)" ] || mig_state_set runtime "$(wine_runtime_id)"
wineboot >>"$LOGDIR/inventor-$TS.log" 2>&1
sandbox_fs   # again after wineboot, so nothing it does can bring Z: or the $HOME links back

# Inventor registers its file type icons per user (HKCU\Software\Classes);
# Wine's shell reads the machine classes, which still hold the installer's
# old "I" icons - copy them over (from the previous run's registration).
ICONREG="$P_C/windows/temp/inventor-class-icons.reg"
N=0
[ "$INV_PRODUCT" != inventor ] || N="$(python3 -I "$COMMON_DIR/sync-class-icons.py" "$WINEPREFIX" "$ICONREG" 2>/dev/null || echo 0)"
if [ "${N:-0}" -gt 0 ] 2>/dev/null; then
    import_reg_file "$ICONREG" && info "    $N file type entries updated"
fi
rm -f "$ICONREG"

info "[2/4] starting Identity Manager"
# Only look at log lines written after this point, not a previous session's "ready".
LOG_OFFSET=$(stat -c %s "$IDSERVICES_LOG" 2>/dev/null || echo 0)
wine "$IDMGR_EXE" >"$LOGDIR/idmgr-$TS.log" 2>&1 &
READY=0
for i in $(seq 1 45); do
    sleep 1
    if tail -c +"$((LOG_OFFSET + 1))" "$IDSERVICES_LOG" 2>/dev/null | grep -c "SSO Server is ready" >/dev/null; then
        READY=1; ok "Identity Manager ready after ${i}s"; break
    fi
    if ! pgrep -if '(^|[\\/])adskidentitymanager\.exe( |$)' >/dev/null; then
        err "Identity Manager died:"; tail -5 "$LOGDIR/idmgr-$TS.log" | sed 's/^/      /'; break
    fi
done
[ "$READY" -eq 1 ] || warn "Identity Manager not ready after 45s - continuing (cached token may still work)"

info "[3/4] starting Licensing Service $LIC_VER"
wine "$LIC_EXE" >"$LOGDIR/licensing-$TS.log" 2>&1 &
if service_ready="$(python3 -I "$COMMON_DIR/licensing.py" "$WINEPREFIX" "$!")"; then
    ok "$service_ready"
else
    warn "Licensing Service did not answer at the address in its .data file - continuing"
fi

# Experimental (INV_DRIVER_NAMES=1): the display adapters' user-mode driver
# names (InstalledDisplayDrivers), which Windows drivers register and Wine
# leaves out - Inventor reports "Graphics driver file Unknown" without them and
# may refuse GPU ray tracing. Wine rewrites these keys when its display devices
# start, so this runs after that and before Inventor.
if [ "${INV_DRIVER_NAMES:-0}" = 1 ]; then
    CLS='HKLM\System\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}'
    wine reg query 'HKLM\System\CurrentControlSet\Enum\PCI' /s /v Driver 2>/dev/null | tr -d '\r' |
    while read -r line; do
        case "$line" in
            HKEY_*VEN_*) ven="${line#*VEN_}"; ven="${ven%%&*}" ;;
            Driver*REG_SZ*) n="${line##*\\}"
                case "$ven" in
                    1002) names='aticfx64\0aticfx64\0aticfx64\0amdxc64' ;;
                    10DE|10de) names='nvldumdx\0nvldumdx\0nvldumdx\0nvldumdx' ;;
                    8086) names='igdumdim64\0igd10iumd64\0igd10iumd64\0igd12umd64' ;;
                    *) continue ;;
                esac
                wine reg add "$CLS\\$n" /v InstalledDisplayDrivers /t REG_MULTI_SZ /d "$names" /f >/dev/null 2>&1 \
                    && info "    driver names for GPU $n (vendor $ven)" ;;
        esac
    done
fi

info "[4/4] launching ${APP_EXE%.exe}"
cd "$APP_DIR" || exit 1
# Not "wine ... | tee": processes Inventor starts (WebView2, licensing agent)
# inherit the pipe, so tee - and this script - would wait for them after
# Inventor itself has exited or crashed. Write to the log and follow it instead.
LOG="$LOGDIR/$INV_APP-$TS.log"
if [ -n "$INV_VDESKTOP" ]; then
    info "    inside Wine virtual desktop $INV_VDESKTOP"
    wine explorer "/desktop=Inventor,$INV_VDESKTOP" "$APP_EXE" "${WIN_ARGS[@]}" >>"$LOG" 2>&1 &
else
    wine "$APP_EXE" "${WIN_ARGS[@]}" >>"$LOG" 2>&1 &
fi
INV_PID=$!
# Inventor writes the old icons to HKCR (= HKLM in Wine) again while it
# starts: keep putting the per-user icons back during the first minutes (live
# registry; the .reg files on disk lag behind). A New dialog opened before
# that shows the old icons once.
[ "$INV_PRODUCT" != inventor ] || (
    python3 -I "$COMMON_DIR/sync-class-icons.py" --list "$WINEPREFIX" > "$LOGDIR/.class-icons-$TS" 2>/dev/null
    END=$(( $(date +%s) + ${INV_ICON_SYNC_SECONDS:-180} ))
    while [ "$(date +%s)" -lt "$END" ] && kill -0 "$INV_PID" 2>/dev/null; do
        while IFS=$'\t' read -r SUBKEY VALUE; do
            K="HKLM\\Software\\Classes\\$SUBKEY"
            CUR="$(wine_capture reg query "$K" /ve | sed -n 's/.*REG_[A-Z_]*[[:space:]]*//p' | tr -d '\r')"
            [ "$CUR" = "$VALUE" ] || wine reg add "$K" /ve /d "$VALUE" /f </dev/null >/dev/null 2>&1
        done < "$LOGDIR/.class-icons-$TS"
        sleep 3
    done
    rm -f "$LOGDIR/.class-icons-$TS"
) >/dev/null 2>&1 &
tail -n +1 -f --pid="$INV_PID" "$LOG" &
wait "$INV_PID"
RC=$?
sleep 1
info "${APP_EXE%.exe} exited (code $RC)"
# Inventor and Vault share the prefix: the other one may still run (started
# from its own menu entry, or Inventor opened from Vault), and the cleanup
# trap would kill it with wineserver -k, so wait until both are closed.
while app_running_in_prefix; do
    sleep 5
done
