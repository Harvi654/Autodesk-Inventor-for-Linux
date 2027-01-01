{ self }:
{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.programs.autodesk-inventor;
  icons = pkgs.runCommand "autodesk-inventor-icons" { } ''
    for size in 16 24 32 48 64 128 256; do
      install -Dm644 ${../config/icons}/hicolor/''${size}x''${size}/inventor-on-linux.png \
        "$out/share/icons/hicolor/''${size}x''${size}/apps/inventor-on-linux.png"
    done
    install -Dm644 ${../config/icons/inventor-on-linux.svg} \
      "$out/share/icons/hicolor/scalable/apps/inventor-on-linux.svg"
  '';
  defaultPackages = {
    "2026" = self.packages.x86_64-linux.inventor-2026;
    "2027" = self.packages.x86_64-linux.inventor-2027;
  };
  configuredPackageFor =
    year: if year == "2026" then cfg.package else cfg.packages.${year} or defaultPackages.${year};
  # The module declares the adskidmgr:// handler below, so its launchers must
  # not make themselves the user's handler at every launch.
  packageFor =
    year:
    let
      package = configuredPackageFor year;
    in
    if package ? withArgs then
      package.withArgs (
        { registerHostUrlHandlers = false; }
        // lib.optionalAttrs (cfg.wineDriver != "x11") { inherit (cfg) wineDriver; }
      )
    else
      package;
  desktopNameFor = year: if year == "2026" then "autodesk-inventor" else "autodesk-inventor-${year}";
  # adskidmgr:// is one scheme for all releases; see nix/url-dispatcher.nix.
  urlHandler =
    import ./url-dispatcher.nix
      {
        inherit lib;
        inherit (pkgs) writeShellScript;
      }
      (
        map (year: {
          name = year;
          exe = lib.getExe (packageFor year);
        }) (lib.reverseList (lib.sort builtins.lessThan cfg.versions))
      );
  urlHandlerDesktop =
    (pkgs.makeDesktopItem {
      name = "autodesk-inventor-url-handler";
      desktopName = "Autodesk Inventor sign-in";
      exec = "${urlHandler} %u";
      noDisplay = true;
      terminal = false;
      mimeTypes = [ "x-scheme-handler/adskidmgr" ];
    }).overrideAttrs
      (old: {
        passthru = (old.passthru or { }) // {
          inherit urlHandler;
        };
      });
  desktopFor =
    year:
    pkgs.makeDesktopItem {
      name = desktopNameFor year;
      desktopName = "Autodesk Inventor ${year}";
      icon = "inventor-on-linux";
      exec = "${lib.getExe (packageFor year)} %U";
      terminal = false;
      categories = [
        "Graphics"
        "Engineering"
      ];
    };

  # At the start of a graphical session, report user-level desktop entries
  # that hide the module's entries or start an old launcher
  # (nix/desktop-check.sh). It runs regardless of which entry the menu
  # starts, so it also warns when a hidden entry never reaches the current
  # launcher.
  desktopCheck = pkgs.writeShellScript "autodesk-inventor-desktop-check" ''
    export PATH=${
      lib.makeBinPath [
        pkgs.coreutils
        pkgs.gnugrep
        pkgs.libnotify
      ]
    }:$PATH
    exec ${pkgs.bash}/bin/bash ${./desktop-check.sh} ${
      lib.escapeShellArgs (
        map (year: "${desktopNameFor year}.desktop") cfg.versions
        ++ [ "autodesk-inventor-url-handler.desktop" ]
      )
    } -- ${lib.escapeShellArgs (map (year: lib.getExe (packageFor year)) cfg.versions)}
  '';
in
{
  options.programs.autodesk-inventor = {
    checkUserDesktopEntries = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "At the start of each graphical session, warn (in the journal and with a desktop notification) about desktop entries in the user's ~/.local/share/applications that hide the module's Inventor entries or start an old launcher. Nothing is changed or removed.";
    };
    enable = lib.mkEnableOption "Autodesk Inventor through Wine and nix-overlayfs";
    acceptAutodeskTerms = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = ''
        Agree to Autodesk's terms - the License and Services Agreement and the
        Terms of Use (https://www.autodesk.com/company/terms-of-use/en/general-terms),
        which Autodesk's own installer shows before installing. The script
        installer asks the same once per prefix (--accept-autodesk-terms);
        the module installs nothing until this is true.
      '';
    };
    wineDriver = lib.mkOption {
      type = lib.types.enum [
        "x11"
        "wayland"
      ];
      default = "x11";
      description = ''
        Wine's display driver: "x11" (X11, through XWayland on a Wayland
        desktop; the supported path) or "wayland" (Wine's native Wayland
        driver; experimental, needs a Wayland session). Both use the same
        installation and the same writable state per release.
      '';
    };
    versions = lib.mkOption {
      type = lib.types.listOf (
        lib.types.enum [
          "2026"
          "2027"
        ]
      );
      default = [ ];
      description = "Inventor releases to install explicitly, each with separate persistent state. An empty list installs nothing.";
    };
    packages = lib.mkOption {
      type = lib.types.attrsOf lib.types.package;
      default = { };
      description = "Packages by release, optionally overridden with lib.mkInventor.";
    };
    package = lib.mkOption {
      type = lib.types.package;
      default = cfg.packages."2026" or defaultPackages."2026";
      description = "Inventor 2026 package; retained for compatibility with existing configurations.";
    };
  };
  config = lib.mkMerge [
    {
      warnings =
        lib.optional (cfg.enable && cfg.versions == [ ])
          "programs.autodesk-inventor.versions is empty; select [ \"2026\" ] and/or [ \"2027\" ] to install Inventor.";
    }
    (lib.mkIf (cfg.enable && cfg.versions != [ ]) {
      assertions = [
        {
          assertion = lib.unique cfg.versions == cfg.versions;
          message = "programs.autodesk-inventor.versions must not contain duplicate releases.";
        }
        {
          assertion = cfg.acceptAutodeskTerms;
          message = ''
            Autodesk Inventor is installed under Autodesk's terms - the License and
            Services Agreement and the Terms of Use, which Autodesk's own installer
            shows before installing:
              https://www.autodesk.com/company/terms-of-use/en/general-terms
            Read them and set programs.autodesk-inventor.acceptAutodeskTerms = true;
          '';
        }
        {
          assertion = pkgs.stdenv.hostPlatform.system == "x86_64-linux";
          message = "Autodesk Inventor currently supports x86_64-linux only.";
        }
      ];
      environment.systemPackages = [
        icons
        urlHandlerDesktop
      ]
      ++ lib.concatMap (year: [
        (packageFor year)
        (desktopFor year)
      ]) cfg.versions;
      hardware.graphics.enable = true;
      programs.fuse.enable = true;
      xdg.mime.enable = true;
      xdg.mime.defaultApplications."x-scheme-handler/adskidmgr" = "autodesk-inventor-url-handler.desktop";
      systemd.user.services.autodesk-inventor-desktop-check = lib.mkIf cfg.checkUserDesktopEntries {
        description = "Check for user desktop entries hiding Autodesk Inventor's";
        # There is no After=graphical-session.target: WantedBy already orders
        # the target after this unit (a target's default dependencies), and
        # the reverse ordering would make a cycle that systemd resolves by
        # dropping this job.
        wantedBy = [ "graphical-session.target" ];
        partOf = [ "graphical-session.target" ];
        serviceConfig = {
          Type = "oneshot";
          ExecStart = "${desktopCheck}";
        };
      };
    })
  ];
}
