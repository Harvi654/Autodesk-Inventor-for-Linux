# shellcheck shell=bash
# Step 0015: the base setup of a product other than Inventor - what every
# Autodesk product needs under Wine, the common part of Inventor's 0001
# (shared-installer-plan.md, "One core, many products", item 4). Inventor's
# prefixes have all of it from 0001 and do not get this step
# (migrations/PRODUCTS). The same as the AutoCAD project's setup-prefix.sh,
# without its cleanup of an experiment (ServicesPipeTimeout).
# finish-install.sh runs it again on every call, as 0001 for Inventor.
MIG_DESC="base setup (every product): links, Windows 10, Direct3D by profile, sign-in handler, licensing, WebView2, fonts, isolation"
# installation time: nothing to save (and too much to save: fonts, ...)
MIG_BACKUP=none

mig_apply() {
    step "Current links (Wine leaves Autodesk's junctions as unusable 'Current?' folders)..."
    cfg_current_link "$P_LIC_BASE" Current
    cfg_current_link "$P_LIC_BASE" CurrentSDK AdskLicensingSDK
    cfg_current_link "$P_IDMGR_BASE" Current
    detect_prefix_versions
    [ -n "$LIC_VER" ] || die "AdskLicensing not found in $P_LIC_BASE"
    info "Licensing $LIC_VER | Identity Manager $(latest_version_dir "$P_IDMGR_BASE")"

    step "Windows 10 mode, X11 (XWayland) graphics driver..."
    cfg_wine_mode

    step "Direct3D ($INV_PRODUCT profile)..."
    cfg_graphics

    step "Registry: adskidmgr:// handler..."
    cfg_adskidmgr_handler
    ok "registry keys set"

    step "Licensing service: manual start (the launcher runs it as a process)..."
    cfg_licensing_manual && ok "AdskLicensingService: manual start" || warn "could not change the service start type"

    step "Installing IdSDK SSO plugin into the Licensing Agent..."
    cfg_sso_plugin

    step "WebView2 for Wine (Windows 7 + wined3d for msedgewebview2.exe, policy switches)..."
    webview2_reg
    ok "done"

    step "Fonts (WPF needs fonts for Segoe UI/Arial/Tahoma)..."
    if [ "${INV_FONTS:-linux}" = windows ]; then
        bash "$SCRIPTS_DIR/windows-fonts.sh" || warn "Windows fonts not copied - WPF may FailFast in TypefaceMap.MapUnresolvedCharacters"
    else
        bash "$SCRIPTS_DIR/linux-fonts.sh" || warn "fonts not set up - WPF may FailFast in TypefaceMap.MapUnresolvedCharacters"
    fi

    step "Isolation (drives, home folders)..."
    wine_stop
    rm -f "$WINEPREFIX/dosdevices/m:"   # the install image drive
    cfg_isolation
    wine_stop
    wine --version > "$WINEPREFIX/.inventor-wine-version"
}
