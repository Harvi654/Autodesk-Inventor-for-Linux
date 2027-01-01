{
  pkgs,
  overlayfsLib,
  # Wine and layers the installation is built with (the winum release).
  modules,
  # Wine Inventor runs: a build of the same release, possibly with winum
  # candidates under test. Changing it rebuilds only the launcher.
  launchModules ? modules,
}:
{
  # A fixed-output derivation containing the original Autodesk install image.
  media,
  updates ? [ ],
  year ? "2026",
  version ? year,
  executableName ? if year == "2026" then "inventor" else "inventor-${year}",
  contentCenter ? true,
  # At every launch, make this release the user's adskidmgr:// handler
  # (~/.local/share/applications, ~/.config/mimeapps.list). The NixOS module
  # declares one handler for all releases instead and turns this off.
  registerHostUrlHandlers ? true,
  # Runtime layers for Direct3D (nix-overlayfs file layers, for example
  # modules.dxvkRelease { ... } or modules.vkd3d-proton.override { ... });
  # null = the pinned defaults below. Changing them rebuilds only the launcher.
  dxvkLayer ? null,
  vkd3dLayer ? null,
  # Wine's display driver: "x11" (validated; X11 or XWayland) or "wayland"
  # (experimental). It is set in the config layer, so each choice is its own
  # package (for example `inventor-2027.withArgs { wineDriver = "wayland"; }`).
  wineDriver ? "x11",
}@inventorArgs:
assert builtins.elem wineDriver [
  "x11"
  "wayland"
];
let
  inherit (pkgs) lib;
  inventorMeta = {
    description = "Autodesk Inventor ${year} through Wine and nix-overlayfs";
    homepage = "https://www.autodesk.com/products/inventor/overview";
    license = lib.licenses.unfree;
    platforms = [ "x86_64-linux" ];
  };
  # The composed launcher and captured installation both contain Autodesk code.
  withInventorMeta =
    package: executable:
    package.overrideAttrs (old: {
      meta = (old.meta or { }) // inventorMeta // { mainProgram = executable; };
      passthru = (old.passthru or { }) // {
        basePackage = package.basePackage.overrideAttrs (base: {
          meta = (base.meta or { }) // inventorMeta;
        });
        # The same release with other mkInventor arguments, for example
        # `withArgs { registerHostUrlHandlers = false; }`.
        withArgs =
          extra:
          import ./inventor.nix {
            inherit
              pkgs
              overlayfsLib
              modules
              launchModules
              ;
          } (inventorArgs // extra);
        # The wrapper the launcher runs Wine through (checked by the flake).
        inherit launchWine;
        # The installation layer and the installer files it is built from.
        installation = {
          layer = installed;
          inherit installerSource bsdtarArchive;
        };
      };
    });
  # Licensing and SSO stay alive after Inventor exits. End this prefix's Wine
  # session when the main process exits so overlayfs can unmount it cleanly.
  launchTools = launchModules.runtime.toolsPackage;
  launchWine = pkgs.writeShellScript "inventor-wine-session" ''
    set +e
    ${launchTools}/bin/wine "$@"
    status=$?
    ${launchTools}/bin/wineserver -k
    exit "$status"
  '';
  launchRuntime = launchModules.runtime // {
    mkSession =
      args:
      let
        session = launchModules.runtime.mkSession args;
      in
      session
      // {
        commands =
          session.commands
          // lib.optionalAttrs (args.phase == "launch") {
            wine = "${launchWine}";
          };
      };
  };
  tools = [
    pkgs.python3
    pkgs._7zz
    pkgs.cabextract
    pkgs.unzip
    pkgs.coreutils
    pkgs.findutils
    pkgs.gnugrep
    pkgs.gnused
    pkgs.gawk
    pkgs.gnutar
    pkgs.xz
    pkgs.zstd
  ];
  # Only the files that the installation build runs: install-from-image.py and
  # what it imports and reads. The prefix setup after it is nix/post-install.sh,
  # not finish-install.sh and the script migrations (nix/migrations.nix), so
  # edits to the rest of scripts/ do not reinstall Inventor. When
  # install-from-image.py starts using a new file, add that file here.
  installerSource = lib.fileset.toSource {
    root = ../.;
    fileset = lib.fileset.unions [
      ../scripts/install-from-image.py
      ../scripts/lib/odis.py
      ../scripts/lib/regf.py
      ../scripts/lib/licensing.py
      ../scripts/lib/bsdtar.env
      ../scripts/lib/licenses
    ];
  };
  # The files that nix/config-layer.sh runs: common.sh with what it sources
  # and reads, and linux-fonts.sh.
  configSource = lib.fileset.toSource {
    root = ../.;
    fileset = lib.fileset.unions [
      ../scripts/linux-fonts.sh
      ../scripts/lib/common.sh
      ../scripts/lib/requirements.env
      ../scripts/lib/requirements.py
    ];
  };
  fonts = pkgs.symlinkJoin {
    name = "inventor-fonts";
    paths = [
      pkgs.liberation_ttf
      pkgs.dejavu_fonts
      pkgs.noto-fonts
      pkgs.carlito
      pkgs.caladea
    ];
  };
  # tar.exe for the prefix: libarchive's signed Windows build of bsdtar,
  # which the Electrical Catalog Browser's installer needs. The URL and SHA-256
  # come from scripts/lib/bsdtar.env, which install-from-image.py also uses to
  # check the archive. install-from-image.py takes the archive from
  # DOWNLOAD_DIR.
  bsdtarEnv = import ./env-file.nix { inherit lib; } ../scripts/lib/bsdtar.env;
  bsdtarArchive = pkgs.fetchurl {
    name = bsdtarEnv.BSDTAR_ZIP;
    url = bsdtarEnv.BSDTAR_URL;
    sha256 = bsdtarEnv.BSDTAR_SHA256;
  };
  # Direct3D 8-11 and 12 on Vulkan, as separate layers that the launcher adds
  # (mounted below the installation, which has none of their files):
  # a new version rebuilds only the launcher. Their DLL overrides are in the
  # layers' registry, so the per-program exception the prefix setup writes
  # for msedgewebview2.exe (wined3d, Wine's d3d12) still applies.
  # (mkInventor's dxvkLayer / vkd3dLayer arguments replace them.)
  dxvk =
    if dxvkLayer != null then
      dxvkLayer
    else
      modules.dxvkRelease {
        version = "2.7.1";
        src = pkgs.fetchurl {
          url = "https://github.com/doitsujin/dxvk/releases/download/v2.7.1/dxvk-2.7.1.tar.gz";
          hash = "sha256-2Fznx59X7NdlqqG55wB8uHXm/en20zHfeZvOc9UTzoc=";
        };
      };
  # winum's build of vkd3d-proton 3.0.1 with the GPU ray tracing fixes
  # (gpu/vkd3d-proton/ in winum, docs/arch-hyprland.md "GPU ray tracing").
  vkd3dProton =
    if vkd3dLayer != null then
      vkd3dLayer
    else
      modules.vkd3d-proton.override {
        archiveVersion = "3.0.1-winum-1";
        archive = pkgs.fetchurl {
          url = "https://github.com/Harvi654/winum/releases/download/vkd3d-proton-3.0.1-winum-1/vkd3d-proton-3.0.1-winum-1.tar.zst";
          sha256 = "7d20a226388830a268943c6d0845e0e51f0569fd540df0e2f0153e31a838c8b7";
        };
      };
  # WebView2 (Home page, sign-in and licensing windows) is nix-overlayfs's
  # pinned layer (154.0.4258.62, x64), built on the same base environment as
  # the installation (no Wine Mono, see below). The layer's build checks the
  # installed msedgewebview2.exe. Its registry settings for Wine are in the
  # config layer (webview2_reg).
  webview2 = modules.webview2.override { managedRuntime = "external"; };
  # Microsoft's .NET Framework 4.8 (3D PDF, Import CAD's Property Mapping) as
  # nix-overlayfs's dotnet-framework-4-8 layer below the installation, in
  # place of Wine Mono; the installer's own .NET step is skipped here. It
  # exports mscoree=native (dllOverrides) to the launcher.
  dotnet48 = modules.dotnet-framework-4-8;
  # Fonts, WebView2 and X11 settings (nix/config-layer.sh): a separate layer
  # that the launcher adds, independent of the installation. A change rebuilds
  # only this layer and the launcher. Every release with the same display
  # driver uses the same layer.
  configLayer =
    (overlayfsLib.mkWindowsPackage {
      inherit (modules) runtime;
      managedRuntime = "external";
      pname = "inventor-config-${wineDriver}";
      version = "1";
      packageName = "inventor-config-${wineDriver}";
      src = configSource;
      unshareInstall = { session, ... }: ''
        set -euo pipefail
        export PATH=${
          lib.makeBinPath (tools ++ [ pkgs.glibc.bin ])
        }:${modules.runtime.toolsPackage}/bin:$PATH
        export PROJECT="$TMPDIR/inventor-config-project"
        mkdir -p "$PROJECT"
        cp -R "$src"/. "$PROJECT"/
        chmod -R u+w "$PROJECT"
        mkdir -p "$PROJECT/registry" "$PROJECT/wine"
        # common.sh reads the script installer's winum release from these;
        # the layer runs the Nix Wine (INV_WINE=system), so they stay empty.
        touch "$PROJECT/wine/version.env" "$PROJECT/wine/SHA256SUMS"
        cat > "$PROJECT/config.env" <<'EOF'
        INV_FONT_DIRS=(${fonts}/share/fonts ${modules.runtime.toolsPackage}/share/wine)
        EOF
        export INV_LOGDIR="$TMPDIR/inventor-config-logs" XDG_CACHE_HOME="$TMPDIR/inventor-config-cache"
        INVENTOR_WINE_DRIVER=${lib.escapeShellArg wineDriver} bash ${./config-layer.sh}
        ${session.commands.wineserver} --wait
      '';
    }).overrideAttrs
      (old: {
        meta = (old.meta or { }) // {
          license = lib.licenses.unfree;
        };
      });
  # The installation, built with the release Wine in the Nix sandbox: the
  # install image, its updates and the prefix setup in one layer. DXVK and
  # vkd3d-proton are not installed into it (separate layers).
  #
  # It is one layer, not two (image and update): nix-overlayfs drops
  # windows/Installer (the MSI cache that an MSP update patches against) from a
  # captured layer, and its direct mode cannot record files that a build
  # deletes from a layer below. The files that the update removed (moved to
  # .inventor-on-linux/removed-by-update/) would come back from the image's
  # layer. So a new update reinstalls the image.
  installed = overlayfsLib.mkWindowsPackage {
    inherit (modules) runtime;
    inherit version;
    # A base environment without Wine Mono: .NET comes from the dotnet48 layer.
    managedRuntime = "external";
    portableReparsePoints = true;
    pname = "inventor";
    packageName = "autodesk-inventor-${year}-installation";
    src = media;
    overlayDependencies = [
      webview2
      dotnet48
    ];
    unshareInstall = { session, ... }: ''
      set -euo pipefail
      export PATH=${lib.makeBinPath tools}:${modules.runtime.toolsPackage}/bin:$PATH
      export INV_YEAR=${lib.escapeShellArg year}
      export INV_NORMALIZE_REPARSE=${session.commands.normalizeReparsePoints}
      export INV_PREFIX="$WINEPREFIX" INV_LOGDIR="$TMPDIR/inventor-logs"
      export XDG_CACHE_HOME="$TMPDIR/inventor-cache"
      mkdir -p "$INV_LOGDIR" "$TMPDIR/inventor-project" "$TMPDIR/inventor-downloads"
      cp -R ${installerSource}/scripts "$TMPDIR/inventor-project/scripts"
      chmod -R u+w "$TMPDIR/inventor-project"
      export DOWNLOAD_DIR="$TMPDIR/inventor-downloads"
      ln -s ${bsdtarArchive} "$DOWNLOAD_DIR/${bsdtarEnv.BSDTAR_ZIP}"
      python3 "$TMPDIR/inventor-project/scripts/install-from-image.py" "$src" \
        --prefix "$WINEPREFIX" --prepared-prefix --preinstalled-webview2 --no-dotnet48 ${
          lib.optionalString (!contentCenter) "--no-content"
        }
      ${lib.concatMapStringsSep "\n" (update: ''
        python3 "$TMPDIR/inventor-project/scripts/install-from-image.py" ${lib.escapeShellArg (toString update)} \
          --prefix "$WINEPREFIX"
      '') updates}
      ${session.commands.normalizeReparsePoints} "$WINEPREFIX"
      bash ${./post-install.sh}
      test -f "$WINEPREFIX/drive_c/Program Files/Autodesk/Inventor ${year}/Bin/Inventor.exe"
      # .NET Framework 4.8 from the dotnet48 layer (3D PDF, Import CAD property mapping)
      test -f "$WINEPREFIX/drive_c/windows/Microsoft.NET/Framework64/v4.0.30319/clr.dll"
      test -f "$WINEPREFIX/drive_c/windows/Microsoft.NET/Framework/v4.0.30319/clr.dll"
    '';
  };
in
# The launcher: the installation with the config, DXVK and vkd3d-proton layers
# (nix-overlayfs mounts those below the installation, and they do not
# overlap; see nix/LAYERS.md), run on launchRuntime.
withInventorMeta (overlayfsLib.composeWindowsLayers {
  inherit (modules) runtime;
  inherit launchRuntime;
  managedRuntime = "external";
  packageName = "autodesk-inventor-${year}";
  baseLayer = {
    inherit (installed) basePackage;
    overlayDependencies = [
      webview2
      dotnet48
    ];
    runtimeEnvVars = { };
    requiredManagedRuntime = "external";
  };
  overlayDependencies = [
    configLayer
    dxvk
    vkd3dProton
  ];
  inherit executableName;
  executablePath = "/drive_c/Program Files/Autodesk/Inventor ${year}/Bin/Inventor.exe";
  workingDirectory = "/drive_c/Program Files/Autodesk/Inventor ${year}/Bin";
  runtimeEnvVars = {
    INVENTOR_YEAR = year;
    INVENTOR_WINE_DRIVER = wineDriver;
    WINE_LARGE_ADDRESS_AWARE = "1";
  };
  # Merged with the layers' overrides (mscoree=n comes from the dotnet48 layer).
  dllOverrides = {
    msquic = "";
    "winemenubuilder.exe" = "";
  };
  urlSchemes = [ "adskidmgr" ];
  inherit registerHostUrlHandlers;
  entrypointWrapper = entrypoint: ''
    case "''${1:-}" in
      adskidmgr:*) exec ${entrypoint} --nix-overlayfs-open-url "$1" ;;
      *) exec ${entrypoint} "$@" ;;
    esac
  '';
  urlSchemeOpenCommands = ''
    exec ${launchTools}/bin/wine \
      'C:\Program Files\Autodesk\AdskIdentityManager\Current\AdskIdentityManager.exe' "$callback_url"
  '';
  extraPreLaunchCommands = ''
    export PATH=${launchTools}/bin:${
      lib.makeBinPath (
        tools
        ++ [
          pkgs.util-linux
          pkgs.fontconfig
        ]
      )
    }:$PATH
    ${builtins.readFile ./launch-state.sh}
    ${(overlayfsLib.mkGraphicsBootstrap {
      inherit (launchModules) runtime;
      defaultMode = "system";
    }).extraPreLaunchCommands
    }
    # The script launcher's wait for the Licensing Service (one file, so
    # other edits to scripts/ do not rebuild the launcher).
    inventor_licensing_wait=${../scripts/lib/licensing.py}
    ${builtins.readFile ./launch-services.sh}
  '';
}) executableName
