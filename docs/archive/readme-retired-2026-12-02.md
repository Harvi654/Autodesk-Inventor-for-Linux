# README sections retired on 2026-12-02 (v0.4.2)

Moved here unchanged when the README was shortened for v0.4.2: what the
status box said about v0.4.0, the "Keeping it working" notes for
installations from v0.1 to v0.3, the old wording of the reinstall section
and the "Done" part of the Roadmap. The README links here.

## Status box: New in v0.4.0

> **New in [v0.4.0](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/releases/tag/v0.4.0):**
> the same installation as Autodesk's installer gives on Windows, GPU ray
> tracing in Inventor 2027, and prefix migrations - existing installations
> are brought up to date by the launcher. Coming from v0.3.x? See
> [Upgrading](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/releases/tag/v0.4.0).

## Keeping it working (as of v0.4.1)

- Update this project: `cd ~/inventor-on-linux && git pull`
- Your Wine prefix follows by itself: the launcher (and the installer's
  Update button) applies the prefix changes made since it was installed -
  numbered steps, each saved first and put back if it fails. By hand, with
  Inventor closed: `bash scripts/migrate-prefix.sh --status`, then
  `bash scripts/migrate-prefix.sh` (for a prefix other than the default,
  `export INV_PREFIX=...` and `export INV_YEAR=...` first). Tested on copies of a 2026 prefix from
  before winum and a 2027 prefix with .NET 4.8 (2026-11-11).
- Inventor runs on [winum](https://github.com/Harvi654/winum), a Wine with the
  fixes for Inventor and other engineering programs, installed in
  `~/.local/share/inventor-on-linux`, so Arch's Wine updates don't affect it,
  and other Wine programs don't use it. When a `git pull` names a newer winum
  release, the launcher tells you; then run
  `bash ~/inventor-on-linux/scripts/get-wine.sh`.
- Coming from this project's own Wine (`wine-inventor-11.20-6` and older)?
  `bash scripts/get-wine.sh` installs winum; the old build is used only until
  then and can be removed (`get-wine.sh` prints the folder).
- Your own Wine instead (`INV_WINE=system` in `config.env`): the Wine in
  `PATH` is used as it is. A winum in `PATH` is recognised (its `BUILDINFO`);
  any other Wine has none of the fixes, and the launcher says so. Fixes
  copied into Arch's Wine by v0.1 are no longer built or checked;
  `sudo pacman -S wine` puts Arch's original files back.

## 3D PDF and Property Mapping in an older installation (as of v0.4.1)

An installation made before 2026-11-11 has no .NET Framework 4.8 in its
prefix (the installer got that step then), so 3D PDF (Anark) and Import
CAD's Property Mapping do not work in it; the launcher says so once. The
prefix updates (above) do not add it - replacing wine-mono with .NET is
done by a new installation. Your files in `~/Inventor` (drive `D:`) are not
in the prefix and stay; you sign in to Autodesk again.

With Inventor closed - the prefix is the one `bash
~/inventor-on-linux/scripts/migrate-prefix.sh --status` names on its first
line (`~/.wine-inventor2026` here; for 2027 use 2027 throughout):

```bash
mv ~/.wine-inventor2026 ~/.wine-inventor2026.old
```

```bash
export INV_YEAR=2026
```

```bash
bash ~/inventor-on-linux/scripts/install.sh ~/Downloads/Inventor
```

(`~/Downloads/Inventor` is the folder with Autodesk's download, as for the
first installation.) The old prefix is kept as `.old` - the scripts ignore
it - until the new one works; then `rm -rf ~/.wine-inventor2026.old`. If
`config.env` names the prefix (`INV_PREFIX=...`), move that one and give
the installer the same path with `--prefix`.

## Uninstall (as of v0.4.1)

```bash
bash ~/inventor-on-linux/scripts/uninstall.sh
```

Removes the launcher entry, winum and older builds of this project's Wine
(and fixes copied into the system's Wine by v0.1, by reinstalling Arch's
`wine` package) and, after
asking, the Wine prefix. Your Inventor files in
`~/Inventor` are kept.

## Roadmap (as of v0.4.1)

Done:

- [x] prebuilt Wine with the fixes, so nothing has to be compiled (v0.2)
- [x] [winum](https://github.com/Harvi654/winum) as the Wine for Inventor
      (winum-11.20-1): one Wine shared with other engineering programs, with
      tests on real Windows for every fix
- [x] a graphical installer, with several releases side by side (v0.2.1, v0.3, v0.4)
- [x] Inventor 2027 (2027.2 - Arch, and a clean install in an Ubuntu 26.04 VM)
- [x] Ubuntu / Debian (Ubuntu 26.04.1: clean installation of Inventor 2027
      in a VM with the whole current installer - winum, .NET 4.0 + 4.8,
      3D PDF and Stress Analysis working, 2026-11-11)
- [x] Fedora (Fedora 44 Workstation installs and runs - first test in a VM)
- [x] GPU ray tracing in Inventor 2027 (AMD and NVIDIA; winum's
      vkd3d-proton, v0.4)
- [x] 3D PDF (with .NET Framework 4.8)
- [x] .NET Framework 4.8 in the prefix, set up by the installer (3D PDF,
      Import CAD's Property Mapping; clean Inventor 2027.2 installation)
- [x] Import CAD (STEP) into an assembly in 2027 - Reference and Convert
      Model, with winum-11.20-2 (four ole32/packager fixes by @krokosik);
      Property Mapping with .NET 4.8
      ([#10](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/10), v0.4)
- [x] updates that reach existing installations: numbered prefix
      migrations, run by the launcher at every start (v0.4)
- [x] the status bar workaround by default, until a Wine fix (migration
      0003, v0.4)
- [x] installer completeness review: a prefix compared with a Windows
      installation of the same image (files and registry), base and update,
      and the gaps closed ([review](docs/installer-completeness-review.md), v0.4)

Next release (in progress):

- [x] Wine 11.22 (winum-11.22-3: the 11.22 base plus Inventor Nastran's
      fixes and ClearType font smoothing)
- [ ] GPU ray tracing set up by the installer, with a check whether the card
      and driver support it (Inventor 2027: Graphics Driver = DirectX 12 and
      `EnableHydra`; the registry value of the Graphics Driver choice is still
      to be found)
- [ ] Microsoft's Access Database Engine as an optional installer step, for
      the Electrical Catalog Browser
- [ ] Autodesk's terms shown before installing, with an explicit yes (as
      Autodesk's own installer does), and one installer for Inventor,
      AutoCAD and Revit ([plan](docs/drafts/shared-installer-plan.md))

Later, roughly in this order:

- [ ] Weldments, Tube & Pipe, Cable & Harness, Inventor Studio - test in
      depth and fix (testers who use them are welcome)
- [ ] Autodesk Vault Basic client (contribution in review)
- [ ] openSUSE (contribution in review)
- [ ] more testing on other hardware (NVIDIA-only, Intel-only, laptops)
- [ ] other desktops: KDE Plasma and GNOME (Wayland) work in first tests -
      Hyprland-specific parts are only window rules
- [ ] AutoCAD (experiments, on the `autocad` branch)
- [ ] native Wayland, when Wine's Wayland driver can run Inventor's
      WebView2 pages and dialogs
