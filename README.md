<div align="center">

# Autodesk Inventor 2026 and 2027 on Linux

<img src="docs/images/logo.png" width="200" alt="Inventor for Linux logo: an I-beam - Autodesk Inventor on Linux with Wine, unofficial community project">

<br>

[![Release](https://img.shields.io/github/v/release/Harvi654/Autodesk-Inventor-for-Linux?label=release&color=2BB673)](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/releases)
![Status](https://img.shields.io/badge/status-beta-2BB673)
![Inventor](https://img.shields.io/badge/Inventor-2026_%C2%B7_2027-E6A23C)
![Platform](https://img.shields.io/badge/Linux-Arch_%C2%B7_Ubuntu_%C2%B7_Fedora_%C2%B7_NixOS-informational)
[![Built on winum](https://img.shields.io/badge/built_on-winum_(Wine)-8A2BE2)](https://github.com/Harvi654/winum)
![GPU](https://img.shields.io/badge/GPU-Vulkan_%C2%B7_DXVK_%C2%B7_vkd3d--proton-76B900)
[![License](https://img.shields.io/badge/license-MIT-blue)](#license)

</div>

<div align="justify">

Install and run **Autodesk Inventor Professional 2026 and 2027** on Linux with
Wine - from Autodesk's own download, without Windows or a virtual machine,
with one command. Both releases can be installed side by side.

</div>

> [!IMPORTANT]
> <div align="justify">
>
> **What I am working on now (2026-12-19):**
>
> - **Wayland support** for both AutoCAD and Inventor.
> - **The open pull requests:** I will review, test and merge them. They
>   are not forgotten - thank you for your patience.
>
> The new way of installing (Create Installer) can still have bugs. They
> are being fixed, or will be when their turn comes: I would rather do
> one thing at a time and do it properly than many things at once. Sorry
> for any bugs or failures in the meantime - please keep reporting them.
>
> </div>

> [!NOTE]
> <div align="justify">
>
> **Status: v0.5.0, in active development.** Works for everyday part,
> assembly, drawing and Content Center work, iLogic, Stress Analysis, 3D PDF,
> Import CAD and GPU ray tracing (Inventor 2027) on **Arch Linux** with
> **Hyprland** or **KDE Plasma** (tested on AMD RX 580, RX 6400 and
> RX 9060 XT, and an Intel UHD 630 + NVIDIA GTX 1050 laptop; testers report
> on other machines, e.g. an NVIDIA RTX 5080). **Ubuntu 26.04** installs and
> runs too (two clean installations in a virtual machine, the second with 3D
> PDF and Stress Analysis), **Fedora 44** in a first test. NixOS: a
> declarative flake (see [NixOS](#nixos)).
>
> **Use Inventor 2027 for new installations.** It is the release this
> project develops and tests against: its installation was compared file by
> file with Autodesk's installer on Windows, base and update. Inventor 2026
> keeps working and is maintained, but no longer actively tested - see
> [Supported releases](#supported-releases).
>
> **New in v0.5.0: AutoCAD 2027 (beta).** The same installer installs
> AutoCAD from its Create Installer into its own prefix, with its own menu
> entry - the steps are in **[AutoCAD on Linux](https://github.com/Harvi654/Autodesk-AutoCAD-on-Linux)**. Since v0.4.5 the
> way to install is Autodesk's **Create Installer** (one small file from
> Products and Services, step 1 below).
>
> New features are added and tested all the time - see
> [What works](#what-works) and [Plans](#plans). Items marked *Testing*
> work in our tests but are not verified in depth or arrive with the next
> release. Reports, and testers who know those parts of Inventor, are very
> welcome.
>
> This is an unofficial community project. It is not made, supported or
> endorsed by Autodesk. You need your own Inventor license (an education
> license works). See [Disclaimer](#disclaimer).
>
> </div>

**Quick start** (details in [Installation](#installation)):

```bash
git clone https://github.com/Harvi654/Autodesk-Inventor-for-Linux.git ~/inventor-on-linux
cd ~/inventor-on-linux
bash scripts/install.sh ~/Downloads/Inventor     # the folder with Autodesk's download
```

## Demo

### Real-time viewport on Linux

https://github.com/user-attachments/assets/d64e236a-c817-4076-bee3-72428a7bc288

## What works

<img src="docs/images/status/verified.svg" width="16" alt="">&nbsp;Verified &nbsp; <img src="docs/images/status/works.svg" width="16" alt="">&nbsp;Works &nbsp; <img src="docs/images/status/testing.svg" width="16" alt="">&nbsp;Testing &nbsp; <img src="docs/images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue &nbsp; <img src="docs/images/status/broken.svg" width="16" alt="">&nbsp;Not working &nbsp; <img src="docs/images/status/planned.svg" width="16" alt="">&nbsp;Planned

| Area | Status | Notes |
|---|---|---|
| Installation and updates from Autodesk's download | <img src="docs/images/status/verified.svg" width="16" alt="">&nbsp;Verified | compared file by file with Autodesk's installer on Windows (2027, base and update) |
| Sign-in and licensing | <img src="docs/images/status/works.svg" width="16" alt="">&nbsp;Works | Autodesk's own, in your web browser |
| Sketches, parts, assemblies, drawings | <img src="docs/images/status/works.svg" width="16" alt="">&nbsp;Works | including GD&amp;T in drawings, materials and appearances |
| Content Center, Design Accelerator, Frame Generator, sheet metal | <img src="docs/images/status/works.svg" width="16" alt="">&nbsp;Works |  |
| iLogic; export STEP, STL, PDF; 3D PDF | <img src="docs/images/status/works.svg" width="16" alt="">&nbsp;Works |  |
| Stress Analysis, Frame Analysis, Dynamic Simulation | <img src="docs/images/status/works.svg" width="16" alt="">&nbsp;Works |  |
| 3D view: Direct3D 11 (DXVK) | <img src="docs/images/status/works.svg" width="16" alt="">&nbsp;Works |  |
| 3D view: Direct3D 12 (Inventor 2027) | <img src="docs/images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | some identical parts in assemblies are drawn as one (<a href="https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/59">#59</a>); the left browser is not repainted when entering Frame Analysis (<a href="https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/64">#64</a>). Both are fine with Graphics Driver = DirectX 11 |
| Ray tracing | <img src="docs/images/status/testing.svg" width="16" alt="">&nbsp;Testing | CPU works; GPU ray tracing works in testing (Inventor 2027 only) |
| Languages other than English | <img src="docs/images/status/testing.svg" width="16" alt="">&nbsp;Testing | installed in the language of the download since v0.4.2 |
| Weldments, Tube &amp; Pipe, Cable &amp; Harness, Inventor Studio | <img src="docs/images/status/testing.svg" width="16" alt="">&nbsp;Testing | testers who use them are welcome |
| Inventor Nastran | <img src="docs/images/status/testing.svg" width="16" alt="">&nbsp;Testing | works when installed by hand into the Inventor prefix |
| Vault Basic client (Vault Explorer, Vault add-in in Inventor) | <img src="docs/images/status/testing.svg" width="16" alt="">&nbsp;Testing | first tests with Inventor 2027: open from Vault, check out, check in; not part of the installation steps yet - [details](docs/arch-hyprland.md#vault-basic-2027-client-vault-explorer--inventors-vault-add-in) |
| Tolerance Analysis | <img src="docs/images/status/planned.svg" width="16" alt="">&nbsp;Planned |  |
| Native Wayland | <img src="docs/images/status/broken.svg" width="16" alt="">&nbsp;Not working | Inventor runs through XWayland |
| AutoCAD 2027 | <img src="docs/images/status/testing.svg" width="16" alt="">&nbsp;Testing | beta since v0.5.0: installs from its Create Installer, signs in, draws, orbits, saves and opens drawings - [AutoCAD on Linux](https://github.com/Harvi654/Autodesk-AutoCAD-on-Linux) |

**[Full list with every feature and its notes →](docs/compatibility.md)** &nbsp;·&nbsp; Found something that does not work? See [Reporting problems](#reporting-problems).

## Requirements

- **Arch Linux** (or a derivative with `pacman`), **Ubuntu 26.04 / Debian 13**
  (`apt`) or **Fedora 44** (`dnf`) - Ubuntu tested in two clean VM
  installations, Fedora in a first test; Wayland or X11. The Wine it uses
  needs **glibc 2.38 or newer**: Debian 12 and the distributions built on
  it (MX Linux 23, LMDE 6) and Ubuntu 22.04 are too old - the installer
  stops at its first step there (#93); MX Linux 25 is Debian 13
- tested desktops: **Hyprland**, **KDE Plasma** and **GNOME** (Wayland); others will likely work too
- an Autodesk account with an Inventor 2027 (or 2026) license, and internet
  access: for signing in (Autodesk's licensing checks the account) and, while
  installing, for Wine, DXVK and vkd3d-proton (pinned downloads)
- about an hour, most of it waiting

Hardware - Autodesk's own requirements for Inventor on Windows are the
starting point; under Wine they are the same or a little higher:

- **Processor:** 64-bit x86 (x86_64). Autodesk asks for at least 2.5 GHz and
  recommends 3.0 GHz or more with 4 or more cores.
- **Memory: 16 GB minimum, 32 GB recommended.** 16 GB is Autodesk's own
  minimum (for assemblies under 500 parts). Inventor itself, its background
  services (licensing, sign-in, WebView2), Wine and the Linux desktop share
  it. On a laptop with 8 GB Inventor starts and opens a part, but only about
  0.5-1 GB stays free with a browser open, so it swaps and is not usable for
  work. The installer warns below 16 GB but does not stop.
- **Graphics:** a GPU with **Vulkan** drivers (AMD/Intel: Mesa; NVIDIA: the
  proprietary driver). Autodesk asks for at least 2 GB of video memory and
  recommends 8 GB. GPU ray tracing (Inventor 2027) needs a card with
  hardware ray tracing and a Vulkan driver that supports it.
- **Disk:** about **32 GB** free while installing Inventor 2027 with its
  update and Content Center (about 25 GB without Content Center): the
  installation itself is about 20 GB (Content Center about 7.5 GB of it),
  the install image about 10 GB, Wine about 1 GB. Before installing,
  Autodesk's Create Installer holds its download cache and the image at the
  same time (about 20 GB, measured 2026-12-04); the cache is removed when
  the image is ready. The image (in `~/.cache/inventor-on-linux/media`, or
  the folder given with `--media-dir`) is needed again only for a repair
  and can be deleted, leaving about 21 GB. Plan for **40 GB**, so that
  updates and your own files fit; an SSD makes opening and saving much
  faster. Installation sizes measured 2026-11-16 on Inventor 2027.2; a full
  2026 installation is about the same size.
- **Mouse** with a wheel: Inventor pans the view with the middle button.

### Supported releases

- **Inventor 2027 - fully supported:** compared with Autodesk's installer on
  Windows, updates tested, new features and fixes go here first.
- **Inventor 2026 - maintained:** it stays in the installer and the NixOS
  package, and fixes in the shared code reach it too, but it is no longer
  compared with Windows or tested after each change. Since 2026-11-16
  we recommend 2027 for new installations: keeping two releases costs time
  and disk space (each prefix is about 20 GB).
- When Inventor 2028 comes out, it becomes the fully supported release,
  2027 is maintained, and 2026 is no longer supported (its notes move to
  `docs/archive/`).

## Installation

In short: download one file from Autodesk (step 1), install (step 2),
start Inventor (step 3). Step 1 is the only one in a browser; everything
else is a command in a terminal or the graphical installer. On Hyprland,
add the [window rules](#hyprland-window-rules) once as well.

### 1. Download Inventor from Autodesk (Create Installer)

Signed in at [manage.autodesk.com](https://manage.autodesk.com):

1. **Products and Services** → the **Inventor Professional** tile.
2. Choose the version **2027** (or 2026), **Win 64** and your **language**.
   The installer installs in the language of the download (English and
   Spanish tested).
3. Click the **arrow** next to **Install** and pick **Download** (not
   "Install", not "Custom Install").
4. Your browser saves **one small file** into your Downloads
   folder. Leave it there and keep its name.

Your Downloads folder then holds, for example:

```
~/Downloads/
└── Create_Installer_INVPROSA_2027_2_English_WIN64.exe     Inventor Professional 2027 (_2 = with the 2027.2 update)
```

- `INVPROSA` is Inventor Professional, `2027` the release, `_2` the update
  that comes with it, `English` the language. With another language or
  update the name differs - that is fine.
- That file is Autodesk's own download tool. The installer runs it under
  Wine in a prefix of its own: it downloads Inventor and builds the install
  image (10-30 minutes, no window, no sign-in), then installs from that
  image. Stopped halfway (Ctrl+C, a lost connection, a shutdown), the same
  command goes on from what was already downloaded.
- Nothing to unpack, nothing else to download: the update comes inside.
  You do not need the "Install" web installer or Autodesk Access.

**Where the download goes.** The installer works in
`~/.cache/inventor-on-linux/media` (or the folder given with
`--media-dir`); after a run it looks like this:

```
~/.cache/inventor-on-linux/media/
└── Create_Installer_INVPROSA_2027_2_English_WIN64/
    ├── image/        the install image (about 10 GB): Inventor, its update in a folder such as WF5/
    └── .complete     marks a finished image - the next run uses it instead of downloading again
```

While the download tool runs it needs about twice the image's size (some
20 GB for Inventor 2027). With little room in your home folder put it on
another disk with `--media-dir /path/with/room` (in the graphical
installer: Options → Where things go → Change…). After the installation
the image is needed only for a repair; you can delete it.

- The installer reads the release from the file name: 2026 goes to
  `~/.wine-inventor2026`, 2027 to `~/.wine-inventor2027`; both can be
  installed side by side.
- **Later updates** (e.g. 2027.3): download Inventor again the same way -
  the new file carries the update - and run step 2 with it; or give
  Autodesk's update download `Inventor_2027.3_Update.exe` to the
  installer.

<details>
<summary>Older ways that still work: Browser download, an unpacked image</summary>

- **Browser download** (Products and Services → Inventor Professional →
  arrow next to the download button → *Direct download* / *Browser
  download*): two files, `Inventor_Professional_2027_English_Win_64bit_db_001_002.exe`
  and `..._db_002_002.7z`, saved into one folder, optionally with
  `Inventor_2027.2_Update.exe`; give the installer that folder. It unpacks
  them into the media folder (about 11 GB).

  ```
  ~/Downloads/Inventor/
  ├── Inventor_Professional_2027_English_Win_64bit_db_001_002.exe   small, comes with the .7z
  ├── Inventor_Professional_2027_English_Win_64bit_db_002_002.7z    several GB
  └── Inventor_2027.2_Update.exe                                    optional, recommended
  ```
- **An already unpacked install image** (a folder with `setup.xml` /
  `manifest/`), e.g. made by Create Installer on Windows: give the
  installer that folder. An update it carries (e.g. in `WF5/`) is installed after
  it; `--no-image-updates` leaves it out.
- Several images of one release (e.g. a Create Installer and a Browser
  download) are refused: give one.

</details>

### 2. Install

**The easy way: one command.** With the Create Installer from step 1 in
your Downloads folder, run this in a terminal:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/Harvi654/Autodesk-Inventor-for-Linux/main/get.sh)
```

It installs `git` if needed, downloads this project into `~/inventor-on-linux`
(the newest release, its signature checked) and starts the graphical
installer, which finds the download, shows every phase with a progress bar
and asks for your password in a window. [`get.sh`](get.sh) is short - read
it first if you like. Later, **Inventor on Linux - Setup** in your app menu
repairs or updates the installation. Then go on with [step 3](#3-start).

**Or step by step in a terminal** (2a-2c):

**2a. Get this project:**

```bash
git clone https://github.com/Harvi654/Autodesk-Inventor-for-Linux.git ~/inventor-on-linux
```

```bash
cd ~/inventor-on-linux
```

**2b. Run the installer** - give it the file from step 1:

```bash
bash scripts/install.sh ~/Downloads/Create_Installer_INVPROSA_2027_2_English_WIN64.exe
```

With little room in your home folder, put the download on another disk:

```bash
bash scripts/install.sh --media-dir /path/with/room ~/Downloads/Create_Installer_INVPROSA_2027_2_English_WIN64.exe
```

It goes through eight phases: `[1/8]` checking your system, `[2/8]`
system packages, `[3/8]` Wine (this project's [winum](#how-it-works),
~220 MB), `[4/8]` looking at the download (here Autodesk's download tool
runs, 10-30 minutes), `[5/8]` Autodesk's installers (15-40 minutes),
`[6/8]` updates, `[7/8]` setting up the prefix, `[8/8]` the
app launcher. Run it as your normal user; it asks for
your password when it needs `sudo` (system packages only). On Arch it
installs only the packages that are missing; Arch does not support partial
upgrades, so missing packages come with `pacman -Syu` (your system is
updated too), and pacman asks before it changes anything - the graphical
installer stops and shows the command to run instead. With everything
already installed, the system is left alone.

Before anything is installed it asks you to agree to Autodesk's terms - the
[License and Services Agreement / Terms of Use](https://www.autodesk.com/company/terms-of-use/en/general-terms)
that Autodesk's own installer shows on Windows - once per prefix (type `yes`
and press Enter; `--accept-autodesk-terms` for unattended runs; the
graphical installer has a tick box).

**2c. If it stops:** fix what it reports and run the **same command
again** - finished steps are skipped and a stopped download goes on. The
log is in `~/inventor-on-linux/logs/install-*.log`.

Options: `--no-content` (leave out Content Center), `--no-trueview` (leave
out DWG TrueView, which Autodesk's own installer adds with Inventor on
Windows), `--no-electrical` (likewise for the Electrical Catalog Browser),
`--media-dir DIR`, `--prefix DIR`, `--accept-autodesk-terms`, `--help` for
the rest. The default plan skips Autodesk Access and the ODIS installer,
including their alternate package names. For a product image, `--with NAME`
in `scripts/install-from-image.py` includes the named package.

**Or with a window** (after 2a):

```bash
bash scripts/install-gui.sh
```

The same installation with a window: it checks your system, finds
Autodesk's download in your Downloads folder, shows the eight phases with a
progress bar and the installer's output, and asks for your password in a
dialog. It needs GTK 4 for Python and installs it first if it is missing.
It lists the installed releases (each with a Start button), installs the
release of the selected download next to them - or repairs it - and can
update this project and its Wine. Uninstall removes releases one by one.

**In a virtual machine** Inventor needs a Vulkan device: without 3D
acceleration its windows stay white. The installer warns about it; for a
test install the software driver (`vulkan-swrast` on Arch,
`mesa-vulkan-drivers` on Debian/Ubuntu/Fedora) - it works, but slowly.
**A file manager from Flatpak** (e.g. Dolphin from Flathub) opens Inventor's
files, but shows their icons only with access to them - the installer
prints the command:
`flatpak override --user --filesystem=xdg-data/mime:ro --filesystem=xdg-data/icons:ro org.kde.dolphin`.

### 3. Start

Start **Autodesk Inventor 2027** (or 2026) from your app launcher - each
installed release has its own entry; `.ipt`/`.iam`/... open in the newest one,
the others are under "Open with". Or:

```bash
bash ~/inventor-on-linux/scripts/launch-inventor.sh
```

With several versions installed, choose one by its prefix - the version is
read from it:

```bash
export INV_PREFIX=~/.wine-inventor2027
```

```bash
bash ~/inventor-on-linux/scripts/launch-inventor.sh
```

The first start opens your browser for the Autodesk sign-in.

**Laptop with two GPUs:** check which one Inventor uses:

```bash
grep -hE "Creating device" -A1 ~/inventor-on-linux/logs/inventor-*.log | tail -2
```

If it is the integrated one, add part of the name of the GPU you want to
`~/inventor-on-linux/config.env`, e.g. `INV_GPU="GTX 1050"`.

### Hyprland window rules

Only on Hyprland; other desktops need nothing here. Do this once, before
or after installing. Add to `~/.config/hypr/hyprland.conf`:

```
source = ~/inventor-on-linux/config/hyprland-inventor.conf
```

With a Lua config (`hyprland.lua`, Hyprland 0.55+) copy the contents of
`config/hyprland-inventor.lua` into it instead. Then `hyprctl reload`.

### Keeping it working

- **Update:** in the Setup app, **Update project and Wine**; or in a
  terminal `bash ~/inventor-on-linux/scripts/update-project.sh`. It takes
  the newest release signed by the maintainer (on a branch such as `main`
  it does `git pull`). When a newer winum release is named, the launcher
  tells you; then run `bash ~/inventor-on-linux/scripts/get-wine.sh`.
- **Your Wine prefix follows by itself:** the launcher applies the prefix
  changes made since it was installed - numbered steps, each saved first
  and put back if it fails. By hand, with Inventor closed:
  `bash scripts/migrate-prefix.sh --status`, then
  `bash scripts/migrate-prefix.sh` (for another prefix, `export
  INV_PREFIX=...` and `export INV_YEAR=...` first).
- Inventor runs on [winum](https://github.com/Harvi654/winum), a Wine with
  the fixes for Inventor and other engineering programs, installed in
  `~/.local/share/inventor-on-linux`, so your system's Wine and other Wine
  programs are not affected. `INV_WINE=system` in `config.env` uses the
  Wine in `PATH` instead; any Wine other than winum has none of the fixes,
  and the launcher says so.

Notes for installations from v0.1 to v0.3 (this project's own Wine build,
fixes copied into Arch's Wine) are in
[docs/archive/readme-retired-2026-12-02.md](docs/archive/readme-retired-2026-12-02.md).

### Installing again

A few changes reach an installation only through a new installation, not
through the prefix updates:

- an installation from a **non-English download made with v0.1-v0.4.1**:
  those versions installed it as English, without its language packages
  (Inventor quits at start or reports a component for AutoCAD files that
  cannot be initialised);
- an installation made **before 2026-11-11**: it has no .NET Framework 4.8,
  so 3D PDF (Anark), Import CAD's Property Mapping and Shared Views do not
  work in it (the launcher says so once).

Your files in `~/Inventor` (drive `D:`) are not in the prefix and stay; you
sign in to Autodesk again. Update the project first (above), then, with
Inventor closed (for 2026 use 2026 throughout):

```bash
mv ~/.wine-inventor2027 ~/.wine-inventor2027.old
```

```bash
export INV_YEAR=2027
```

```bash
bash ~/inventor-on-linux/scripts/install.sh ~/Downloads/Create_Installer_INVPROSA_2027_2_English_WIN64.exe
```

(the Create Installer from step 1; the image it built is used again, if it
is still in the media folder). The menu
entry is written again for the new prefix. The old prefix is kept as
`.old` - the scripts ignore it - until the new one works; then
`rm -rf ~/.wine-inventor2027.old`. If `config.env` names the prefix
(`INV_PREFIX=...`), move that one and give the installer the same path
with `--prefix`.

### Uninstall

```bash
bash ~/inventor-on-linux/scripts/uninstall.sh
```

Removes the launcher entry, winum (and older builds of this project's Wine)
and, after asking, the Wine prefix. Your Inventor files in `~/Inventor` are
kept.

## NixOS

On x86_64 NixOS, a flake and module provide a declarative setup using your own
Autodesk installation media and license. See [the NixOS setup guide](docs/nixos.md)
for installation, system integration, and known limitations. The module uses
system graphics drivers and keeps sign-in and settings in persistent user state.

The Nix package has its own tagged releases in
[krokosik/Autodesk-Inventor-for-Nix](https://github.com/krokosik/Autodesk-Inventor-for-Nix/releases),
separate from the releases of the script installer here. The flake takes up
the installer's changes in batches rather than with each of its releases, so
its releases follow their own schedule.

### Quick start (NixOS)

First add your Autodesk download to the Nix store. The build never downloads
Autodesk files:

```sh
nix store add --mode flat --hash-algo sha256 ~/Downloads/Inventor/Inventor_Professional_2027_English_Win_64bit_db_002_002.7z
nix store add --mode flat --hash-algo sha256 ~/Downloads/Inventor/Inventor_2027.2_Update.exe
```

Then add the flake and enable the module:

```nix
# flake.nix inputs
inventor.url = "github:krokosik/Autodesk-Inventor-for-Nix";

# NixOS configuration
imports = [ inventor.nixosModules.default ];
programs.autodesk-inventor = {
  enable = true;
  acceptAutodeskTerms = true; # Autodesk's terms, below
  versions = [ "2027" ]; # and/or "2026"
};
```

To pin a release, add its tag to the URL:
`github:krokosik/Autodesk-Inventor-for-Nix/<tag>`. The module adds the menu
entries, the `adskidmgr://` sign-in handler for all selected releases, and
the system settings that Inventor needs (graphics, FUSE).
`acceptAutodeskTerms = true` is your agreement to Autodesk's terms - the
[License and Services Agreement / Terms of Use](https://www.autodesk.com/company/terms-of-use/en/general-terms)
that Autodesk's own installer shows before installing, as the script
installer asks; without it the module refuses to build.

### Quick start (the flake without the module)

With the same files in the store, run Inventor directly from the flake:

```sh
nix run github:krokosik/Autodesk-Inventor-for-Nix#inventor-2027
```

or put `inventor.packages.x86_64-linux.inventor-2027` into your own package
list. Without the module, the launcher registers itself as the user's
`adskidmgr://` handler at every start, and the system must provide graphics
drivers at `/run/opengl-driver` (`hardware.graphics.enable = true` on NixOS)
and FUSE (`programs.fuse.enable = true`).

## FAQ

**Which license do I need?** Your own Inventor 2026 or 2027 license - a paid
subscription or a free education license. Sign-in and licensing are Autodesk's
own, in your browser; nothing is bypassed.

**Does it need Windows or a virtual machine?** No. Autodesk's own download is
installed directly under Wine.

**Where are my files?** In `~/Inventor` (drive `D:` in Inventor). The Wine
prefix cannot see the rest of your home folder.

**Is it slow?** 3D runs through DXVK (Direct3D 11 on Vulkan) and feels like on
Windows on the tested machines. The first start after installing takes longer.

**Is it safe to run?** Read the scripts first - they are plain bash and
Python, no compiled programs are in this repository. What they do:

- `sudo` is used only for your distribution's package manager (`pacman`,
  `apt`, `dnf`; official repositories only), and it asks before it changes
  anything. Nothing outside your home folder is changed otherwise.
- Downloads: winum from [its GitHub releases](https://github.com/Harvi654/winum/releases) -
  built in public by winum's "Build Wine" workflow from Wine's source and
  winum's `patches/series`, published from a signed tag, checked against the
  SHA-256 in `wine/SHA256SUMS` (`scripts/get-wine.sh --build` says how to
  build it yourself), DXVK
  2.7.1 from its GitHub release (SHA-256 checked), vkd3d-proton
  3.0.1-winum-1 from [winum's releases](https://github.com/Harvi654/winum/releases/tag/vkd3d-proton-3.0.1-winum-1)
  (SHA-256 checked; see below),
  libarchive's signed Windows build of bsdtar 3.5.3 (`libarchive-v3.5.3-win64.zip`,
  SHA-256 checked) as `tar.exe` in the prefix - Windows 10 ships the same
  program as `System32\tar.exe`, and the Electrical Catalog Browser's
  installer unpacks with it; its license text goes to
  `<prefix>/.inventor-on-linux/doc/`,
  Microsoft's .NET Framework 4.0 installer (SHA-256 checked; installed
  before the .NET Framework 4.8 of Autodesk's image, as winetricks does)
  and Microsoft's WebView2
  runtime. Inventor itself comes only from your own Autodesk download.
- Everything else stays in your home folder: the Wine prefix
  (`~/.wine-inventor2027`), winum, the launcher entry.
  Add-ins are on as on Windows, except the Autodesk Assistant (its panel
  is drawn wrongly under Wine) - [notes/disabled-addins.md](notes/disabled-addins.md).
- `scripts/uninstall.sh` undoes it.

**Will Autodesk support it?** No - see [Disclaimer](#disclaimer). Report
problems here.

## How it works

Inventor itself is not modified. The work is in three places:

- **Wine fixes** ([winum](https://github.com/Harvi654/winum)): small patches
  for Wine bugs Inventor runs into - a missing WMI class, the file dialog's
  folder view, type libraries, MSI transforms and delta patches, COM details
  Stress Analysis needs, a sketch that only redrew on mouse movement, a home
  page that lagged behind the mouse, black boxes behind sketch inputs under
  Xwayland, a crash with some mouse devices, the symbol palette's layout.
  Since winum-11.20-1 they live in winum, shared with other engineering
  programs; every one has a Wine test that passed on real Windows 10 or a
  recorded reason why it cannot. `wine/version.env` names the release; it is
  installed in your home folder, next to - not over - the system's Wine.
  They were written with AI help, so they are not sent to Wine itself (Wine
  does not accept AI-generated code); Wine gets bug reports with test cases
  instead. This project's former Wine build and its patches (up to
  `wine-inventor-11.20-6`) are kept in
  [docs/archive/own-wine-build/](docs/archive/own-wine-build/README.md).
- **Installation** (`scripts/install-from-image.py`, `scripts/lib/odis.py`):
  reads Autodesk's install image and runs its packages in the right order
  under Wine, in place of Autodesk's Windows installer front end.
- **Prefix setup** (`scripts/finish-install.sh`): DXVK for Direct3D 11,
  vkd3d-proton for Direct3D 12 (Inventor 2027 checks for it; see below),
  WebView2 for the home page and sign-in, free fonts in place of Windows fonts,
  browser sign-in, and isolation of the Wine prefix from your home folder.

**vkd3d-proton (Direct3D 12):** the installer uses winum's build
`vkd3d-proton-3.0.1-winum-1`: upstream's 3.0.1 (same source commit) plus one
fix in its shader converter, dxil-spirv, so that ray payloads with matrices
compile - without it Inventor 2027's GPU ray tracing fails on Vulkan. The
NixOS package uses the same archive, so both run the same `d3d12.dll` and
`d3d12core.dll`. It is built in public by winum's workflow; what the patch
does, its tests and its review are in winum's
[gpu/vkd3d-proton/README.md](https://github.com/Harvi654/winum/blob/main/gpu/vkd3d-proton/README.md)
(tested in Inventor 2027 on an RX 6400, an RTX 5080 and an RX 9060 XT; open
review points P2-2, an inherited `float2x2` payload limitation of 3.0.1,
and P3, more fixtures). Existing prefixes get it through migration 0009 at
the next start (put off while offline); `INV_VKD3D=off` keeps Wine's own
d3d12.

Details, background and every problem found on the way:
[docs/arch-hyprland.md](docs/arch-hyprland.md).

## Plans

What we work on in the next weeks, roughly in this order (no promised
dates - this is a hobby project):

- **winum-11.23-1** is released and used on `main`: Wine 11.23 with the
  Content Center filter fix
  ([#45](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/45))
  and fixes for two regressions of Wine 11.23 itself, checked in Inventor,
  AutoCAD and Revit. It reaches installations with the next release here
  (v0.4.3).
- **DirectX 12 and identical parts**
  ([#59](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/59)):
  the instanced draw Inventor uses for identical parts gets a vertex shader
  without the per-instance inputs its layout declares, so every copy lands
  at the first one's place; next: why that shader is chosen, and a test on
  NVIDIA. Frame Analysis repaint on DirectX 12 is
  [#64](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/64).
- **AutoCAD 2027 from beta to supported:** a comparison with Autodesk's
  installer on Windows, its file types, the graphical installer and
  uninstall for AutoCAD; its own repository (findings, status) goes public.
- **One installer for several Autodesk products** - Inventor and AutoCAD
  (beta) now, later Revit - with one Setup application, **winum Setup**
  ([plan](docs/drafts/shared-installer-plan.md)).
- **GPU ray tracing set up by the installer**, with a check whether the
  card and driver support it.
- **HiDPI screens:** Inventor's interface scaled to the screen's DPI.
- Microsoft's Access Database Engine as an optional installer step, for
  the Electrical Catalog Browser.

Later:

- Weldments, Tube & Pipe, Cable & Harness, Inventor Studio - test in depth
  and fix (testers who use them are welcome)
- Inventor Nastran and the Autodesk Vault Basic client through the
  installer (both work when installed by hand or are in review)
- openSUSE (contribution in review)
- more testing on other hardware (NVIDIA-only, Intel-only, laptops)
- native Wayland, when Wine's Wayland driver can run Inventor's WebView2
  pages and dialogs

What is already done is in the release notes
([docs/releases/](docs/releases/)); the former Roadmap list is in
[docs/archive/readme-retired-2026-12-02.md](docs/archive/readme-retired-2026-12-02.md).

## Reporting problems

Open an [issue](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/new/choose) with:

1. what you did, step by step, and whether it happens every time,
2. a screenshot,
3. the report file from

   ```bash
   bash ~/inventor-on-linux/scripts/report.sh            # after a crash or a problem in Inventor
   bash ~/inventor-on-linux/scripts/report.sh --install  # when the installation failed
   ```

   It collects your system, GPU, Wine and Inventor versions and the end of the
   newest log into `~/inventor-report-<date>.txt`, with e-mail addresses,
   sign-in tokens and your user name removed. Read it before you send it.

How issues are handled (this is a hobby project, maintained in spare time):

- We ask **one step at a time** - please do exactly that step and paste the
  output we ask for, filtered as given, not whole logs.
- An issue that waits for your answer gets the label `needs-info`. Without a
  reply it is **closed after 14 days**; reopen it any time with the results.
- Setups we cannot reproduce or do not test (graphics drivers from PPAs or
  other third-party sources, a different Wine, changes made inside the prefix
  by hand) may need you to try the standard setup first.
- Questions that are not bugs go to
  [Discussions](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/discussions).

Want to do more than report? See [CONTRIBUTING.md](CONTRIBUTING.md).

Please report problems **here, not to WineHQ**: this project runs Wine with
its own patches, and Wine's bug tracker only takes reports from unmodified
Wine. Fixes that belong in Wine are sent there by this project.

## Disclaimer

Autodesk and Inventor are trademarks of Autodesk, Inc. This project is not
affiliated with or endorsed by Autodesk. It contains no Autodesk software and
does not change or bypass licensing: you install Autodesk's own download and
sign in with your own account and license. Running Inventor on Linux is not
supported by Autodesk; use it at your own risk, keep backups of your work, and
check that your license terms allow it.

The scripts are provided as they are, without warranty of any kind.

## About this project

The goal is a dependable way to run Autodesk Inventor on a Linux
workstation, installed from Autodesk's own download and licensed exactly
as on Windows, without a virtual machine. The project is independent and
community-maintained; it is not connected to Autodesk or to any other
company. It started as a hobby - out of enthusiasm for Linux and for the
Wine project - and it is still maintained in spare time.

It is run as an engineering project, not as a collection of tweaks:

- problems are fixed where they are caused - in Wine, through
  [winum](https://github.com/Harvi654/winum) - rather than worked around
  in the installer;
- every Wine fix comes with a test whose expected values were measured on
  real Windows 10 (where Windows has a counterpart), passes a cross review
  by a second reviewer, and is checked against Wine's existing tests and
  in the program that needed it before it goes into a release;
- the installation is compared file by file with what Autodesk's installer
  gives on Windows, and every change to an installed prefix is a numbered
  migration, so existing installations get it too;
- every finding is written down with the commands that reproduce it, so
  that others - and Wine's developers - can follow and check it
  ([docs/arch-hyprland.md](docs/arch-hyprland.md)).

Want to help - test on your hardware, compare with Windows, improve the
documentation or work on fixes? See [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

### Contributors

Thank you to the people who have put their time into this project:

- **[@krokosik](https://github.com/krokosik)** - the NixOS flake and
  module and the Nix package with its own releases
  ([Autodesk-Inventor-for-Nix](https://github.com/krokosik/Autodesk-Inventor-for-Nix));
  Import CAD into an assembly and its Property Mapping in Inventor 2027
  ([#10](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/10)),
  with .NET Framework 4.8 for the Nix package and an installer step that
  no longer hangs on a helper that does not exit; the sign-in callback
  going to the right release when 2026 and 2027 are both installed; the
  installer's test suite running in CI; and the investigation of native
  Wayland.
- **[@Lukas10999](https://github.com/Lukas10999)** - the Autodesk Vault
  Basic 2027 client: starting Vault Explorer, its drawing above 96 DPI
  (migration 0012), its menu entry, the launcher keeping the prefix while
  Inventor or Vault still runs, and its documentation.

This project began as a fork of
[cakelesscoder/inventor-on-linux](https://github.com/cakelesscoder/inventor-on-linux),
which first got Inventor 2026 running under Wine and found the
`Win32_TimeZone` fix (now winum's `wbemprox-timezone.patch`). Thanks also
to everyone who tested on their own machines and reported what worked and
what did not.

### The software it stands on

This project stands on the work of the people who build, in the open,
what Inventor runs on here:

- **[Wine](https://www.winehq.org/)** - the Wine project and its many
  contributors since 1993, led by Alexandre Julliard. **CodeWeavers** is
  Wine's principal corporate sponsor: it employs Wine's maintainer and
  many of its developers, contributes about two thirds of Wine's commits
  (by its own count), and hosts WineHQ.
- **[DXVK](https://github.com/doitsujin/dxvk)** (Direct3D 8-11 on Vulkan)
  - created by Philip Rebohle and developed with its contributors;
  sponsored by **Valve** for Proton since 2018.
- **[vkd3d](https://gitlab.winehq.org/wine/vkd3d)** (Direct3D 12 on
  Vulkan, part of the Wine project) - started by the late Józef Kucia and
  maintained by Henri Verbeet, both of CodeWeavers, with the Wine
  community.
- **[vkd3d-proton](https://github.com/HansKristian-Work/vkd3d-proton)** -
  a fork of vkd3d by Hans-Kristian Arntzen, Philip Rebohle and its
  contributors, developed as the Direct3D 12 implementation of **Valve**'s
  Proton.
- **[Mesa](https://mesa3d.org/)** and its Vulkan drivers, Arch Linux, and
  the Linux desktops it was tested on (Hyprland, KDE Plasma, GNOME).

Most of the code, the Wine patches and the documentation were written
with the help of AI assistants (Claude by Anthropic, Codex by OpenAI) and
tested by people on real machines.

## License

[MIT](LICENSE), like the original project. Wine itself and the Wine patches
are under Wine's license, the LGPL 2.1 or later: since winum-11.20-1 the Wine
Inventor runs on comes from [winum](https://github.com/Harvi654/winum), whose
every release carries its complete source next to the binary
(`winum-<version>-<build>-source.tar.xz`: vanilla Wine with the patches applied
exactly as built, `PATCHES.txt` and the build files). The binary's `BUILDINFO`
lists the patches and the versions of the bundled wine-mono and wine-gecko -
unchanged builds from the Wine project, whose sources are at
`dl.winehq.org/wine/wine-mono/` and `dl.winehq.org/wine/wine-gecko/`.

This project's former Wine releases (`wine-inventor-<version>-<build>`, up to
11.20-6) stay published with their `-source.tar.xz`; their patches and build
files (LGPL 2.1 or later) are in
[docs/archive/own-wine-build/](docs/archive/own-wine-build/README.md).
`patches/libgsf/` holds a patch for libgsf used by the Nix packaging (LGPL as
libgsf).

Autodesk Inventor and Microsoft WebView2 remain proprietary. The Nix packages
and installer sources are marked unfree; this repository's license does not
cover those applications.
