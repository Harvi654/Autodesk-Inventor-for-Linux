# README section moved to the AutoCAD repository (2026-12-06)

Was in this README for v0.5.0; the steps now live in [Autodesk-AutoCAD-on-Linux](https://github.com/Harvi654/Autodesk-AutoCAD-on-Linux).

## AutoCAD 2027 (beta)

Since v0.5.0 this installer also installs **Autodesk AutoCAD 2027**, the
same way as Inventor and into a prefix of its own (`~/.wine-autocad2027`,
never into Inventor's). Beta: it installs, signs in, draws, orbits, saves
and opens drawings (the sample drawings too) on the maintainer's machine
(AMD RX 9060 XT, KDE Plasma on Wayland), but it is not yet compared with
Windows or tested by others. Reports are welcome.

1. **Download** AutoCAD as in [step 1](#1-download-inventor-from-autodesk-create-installer),
   with the **AutoCAD** tile instead of Inventor's: you get one file such
   as `Create_Installer_ACD_2027_1_1_English_WIN64.exe` (`_1_1` = the
   2027.1.1 update comes with it).
2. **Install** (with this project from [step 2](#2-get-this-project)):

   ```bash
   cd ~/inventor-on-linux
   ```
   ```bash
   bash scripts/install.sh ~/Downloads/Create_Installer_ACD_2027_1_1_English_WIN64.exe
   ```

   The installer sees from the file that it is AutoCAD (it says so, and
   that AutoCAD is in beta), downloads and builds the image, installs it
   with its update, sets up the prefix and adds **Autodesk AutoCAD 2027**
   to your app menu. `--media-dir` and the other options work as for
   Inventor.
3. **Start** it from the app menu, or:

   ```bash
   bash ~/inventor-on-linux/scripts/launch.sh --product autocad --year 2027
   ```

   The first start opens your browser for the Autodesk sign-in.

Not yet: the graphical installer (**Setup**) and `uninstall.sh` know only
Inventor; AutoCAD's own file types (`.dwg` is offered under "Open with",
not made the default); a comparison with Autodesk's installer on Windows.
AutoCAD draws with Wine's own Direct3D (DXVK hides some of its overlays).
To remove it:

```bash
export INV_PRODUCT=autocad
```
```bash
export INV_YEAR=2027
```
```bash
bash ~/inventor-on-linux/scripts/install-desktop-integration.sh --uninstall
```

then remove (or move away) `~/.wine-autocad2027`.

