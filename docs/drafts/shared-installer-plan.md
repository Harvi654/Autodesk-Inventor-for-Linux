# One installer for several Autodesk products (plan, 2026-11-22)

The installer in this repository (`install-from-image.py`, `odis.py`, the
migration runner, the prefix setup) installs Inventor as Autodesk's own
installer does on Windows (`docs/installer-completeness-review.md`).
AutoCAD 2027 already installs with it (Autodesk-AutoCAD-for-Linux,
`docs/autocad-experiment-2026-11.md`, 2026-11-17) and Revit is next. This
plan keeps one installer instead of a copy per product, and adds the checks
that stop a change for one product, or one release, from breaking another.

## Decision

- **One shared core, thin product repositories.** The core (installation
  from the image, the migration runner, the common prefix setup: Wine,
  DXVK and vkd3d-proton, fonts, WebView2, isolation, licensing and the
  sign-in callback) stays in this repository for now. Each product gets a
  **profile**: default prefix, the executable, which setup steps it needs,
  extra skipped packages, default add-ins, its own migrations. What only
  Inventor needs (add-ins, Content Center, COM registration) lives in
  Inventor's profile.
- **The AutoCAD and Revit repositories pin a release of the core**, as the
  products pin a winum release, and hold only their profile, migrations,
  tools and docs. A new core is taken after that product's own test.
- The core moves to its own repository only once two products are stable
  on it. *Changed 2026-12-05: the core stays in this repository (section
  "One Setup and one launcher for every product").*
- Not chosen: a copy of the scripts per product. Every fix of the last
  weeks (INSTALLDIR from `setup.xml`, ODIS MSI properties, bsdtar, the
  Access/ODIS names, migration 0012) would have had to be ported by hand,
  and a bug like 0010's would repeat in each copy.

## Architecture (decided 2026-11-23)

Not a rewrite: the installation core is proven (the Create Installer image
is identical to Windows' and installs to Inventor 2027.2, below). What
changes is the shape around it - five layers, each with a defined input and
output, so each can be tested and replaced on its own, and the same layers
serve every product through its profile:

1. **Get the image.** Input: `Create_Installer_<product>_<ver>_<lang>_WIN64.exe`
   (recommended: it brings the latest update and is verified against
   Windows), the parts of a Browser download, or an unpacked image. The
   Create Installer runs under winum in a small throwaway download prefix,
   never in the product's prefix, and writes the image to a folder the user
   chooses (any disk). Output: the image folder and its file list
   (`tools/image-manifest.py`), so it can be checked again later.
2. **Plan.** From the image's manifests (`odis.py`): applications,
   packages, options, what is skipped and why. Shown before installing;
   kept as golden plans.
3. **Install.** `install-from-image.py` as it is: runs the plan into the
   prefix, state per step.
4. **Set up the prefix.** The migrations, as now.
5. **Update.** The same path with a newer image: a reflink copy of the
   prefix, the update part (`WF5\`), the check, back to the copy if it
   fails. Create Installer fits this: for a new update it downloads the
   image with the update in it.

**Components.** The Electrical Catalog Browser (`aceinvaddin`) and Nastran
(`InvNastran`, part of `app.inventor`) are in Inventor's image and install
with it; the browser stays optional and on by default as on Windows,
Nastran needs a feature test (study, solve, results), not an installer
step. **Vault** is the one separate product: its own download and image,
installed as a companion product into the Inventor prefix of the same year
(AGENTS.md exception, 2026-11-23) through the same layers; whether its
Create Installer works like Inventor's is to be checked. PR #8 moves to
this path.

**GUI.** GTK 4 and Python stay. The installer emits machine-readable
events (JSON lines: step, state, progress, error) instead of the GUI
parsing `@@phase` lines, and the GUI only shows them: the source (Create
Installer, image, Browser download) and the disks for image and prefix,
the plan with components to tick (Content Center, TrueView, Electrical
Catalog Browser, Vault), install / repair / update / roll back, and a
Start button per release. The same GUI serves AutoCAD and Revit through
their profiles.

**README:** Create Installer ("Download" method in Autodesk Account)
becomes the recommended way to get the files; Browser download stays as
the fallback (maintainer, 2026-11-23).

**Order (decided 2026-11-24, replaces the six-step list of 2026-11-23 in
c9d6712).** Bottom up: harden the core, then add components, then the
GUI. The GUI only shows what the command line can already do; built
first, it would sit on parts that are still changing.

- **Phase 0 - close what is running.** L4 of the combined winum test-run
  (`test-run/next-release-1`: token integrity, combase, kernelbase,
  wbemdisp, msado15, win32u), release winum-11.22-3, then one commit here
  switching `wine/version.env` and `wine/SHA256SUMS`; README: Nastran
  works. No new Wine investigations until phase 1 is done.
- **Phase 1 - harden the installer core, no new features.** The items of
  "Work items, in order", step 1, below: ODIS under other manifest names
  (#32); atomic state, stamped unpack cache, the licensing service's
  address (#34); the full exit code of Autodesk's installers (`.cmd`
  wrapper and `%ERRORLEVEL%`), so .NET's "newer version already
  installed" is not logged as FAILED; the sign-in callback with the
  running session's Wine; DXVK and vkd3d-proton as a common step;
  Autodesk's terms before installing; the image's language detected
  when `--lang` is not given (one language besides English: use it and
  say so; several: stop and list them; a `--lang` the image lacks: an
  error) - a Czech Revit 2027.4 image installed with the default
  `en-US` would get the English transform and miss its Czech packages
  without a warning. With them the safety net (section
  below): golden plans for Inventor, an upgrade of a copy of the previous
  release's prefix, the release checklist. Every later phase relies on it.
- **Phase 2 - Create Installer as the input.** `install.sh` takes
  `Create_Installer_*.exe` directly: gets the image into a folder the user
  chooses, checks it against its manifest (`tools/image-manifest.py`),
  installs; the update is unpacked next to the image, not into
  `~/.cache`.
  Research for phase 2 (2026-12-03, `Create_Installer_NINCAD_2027_English_WIN64.exe`,
  winum-11.23-1, a throwaway download prefix): the Create Installer is a
  7-Zip self-extractor around Autodesk's `AdOdisDeployTool` 2.22.0.5,
  whose `-h` lists `-q`/`--quiet` (silent mode), `-p` (log folder),
  `-l` (log level), `-r` (retry) and `-m` (collection.xml). The archive
  carries the image's manifests (`setup.xml`, `manifest/`, `pkg.*.xml`)
  and a `collection.xml` with `<DeploymentImagePath>C:\Autodesk\</DeploymentImagePath>`.
  `wine Create_Installer_....exe -q -l 2 -p 'C:\odis-quiet.log'` showed no
  window and returned exit 0 when its log said "The deployment image is
  created successfully" (60 s here); the packages are downloaded into
  `C:\Autodesk\WI\<number>\` (with ODIS `.info` files, which may hold
  session data and are never published), and the finished image (2.4 GB,
  `setup.xml` at its top) is written to
  `%USERPROFILE%\Downloads\Autodesk\<product name>\` of the download
  prefix. So phase 2 needs no window handling: run the tool with `-q` in
  the download prefix, point that prefix's `Downloads` (image) and
  `C:\Autodesk` (download cache) at folders the user chose, wait for the
  command, check the image against its manifest, then install from it.
  **Interrupted downloads** (maintainer's question, 2026-12-04). Known:
  `AdOdisDeployTool` keeps what it downloaded in the download prefix's
  `C:\Autodesk\WI\`, and a second run reuses it (2026-12-03: 9.7 GB not
  downloaded again, the run took about 20 s instead of 4 min). Not
  measured: what it does with a package cut off halfway, and what an
  interruption during the last step ("Copy manifest files", writing the
  image to `Downloads\Autodesk\`) leaves behind. So phase 2 does not trust
  the tool's exit alone:
  1. after an interruption the download prefix and `C:\Autodesk\WI` stay;
     running the installer again runs the same tool again, which goes on
     from its cache;
  2. an image counts as finished only when the tool exited 0 **and** the
     image passes its own manifest check (`tools/image-manifest.py`: every
     file, size and hash); only then a "complete" mark is written next to
     it;
  3. an image folder without that mark is moved aside (not deleted, so it
     can be looked at) and made again;
  4. the download prefix, with its `.info` files (session data), is removed
     only after success;
  5. before writing the code, measure both cases: stop the tool while a
     package downloads and while it writes the image, run it again, and
     record what it does (manifest check of the result).

  **Measured 2026-12-04** (Inventor Professional 2027 Create Installer,
  winum-11.23-1, a new download prefix on the same disk; stopped with
  `wineserver -k`, as a power cut would; each result compared file by
  file with the image made on Windows, `tools/image-manifest.py`):
  - `wine Create_Installer_....exe -q -l 2 -p <log folder>` returns exit 0
    after about 2 minutes while the download goes on in the background:
    the self-extractor starts `AdOdisDeployTool` and does not wait. The
    installer has to wait for the prefix's processes (`wineserver -w`),
    or run `AdOdisDeployTool.exe` itself with the **full path** of
    `collection.xml` in `-m` (that call waits; with a bare file name it
    fails at the end, see above). The exit code of the self-extractor
    says nothing.
  - The tool creates the target folder (`Downloads\Autodesk\<product
    name>\`) at its start and builds the image there while it downloads,
    first under `image\<image id>\` inside it. After an interruption
    that folder stays half full (5.3 GB of 9.8 GB stopped while
    downloading, 3.1 GB stopped while building) with the staging layout.
  - Run again, it reuses its download cache (`C:\Autodesk\WI`; files
    that were being written when it was stopped were not downloaded
    again) and writes a **new** folder `<product name> (1)`, leaving the
    half one as it is. Both times the new image was identical to the
    Windows one (261 files), 7.5 min (download rest + build) and 6 min
    (build only).
  So phase 2 takes the folder this run created (the newest, compared with
  a list made before the run), not the one with the expected name;
  moves half folders aside; and counts an image as finished when the
  run's own log says "The deployment image is created successfully",
  `setup.xml` is at the image's top (no `image\` staging folder left), and
  the installer's planner finds every package the manifests name (no
  "missing" entry, as `tools/golden-plan.py` reports them). A hash check
  needs a reference list, which users do not have; the planner check and
  the log line are what a user's machine can do.
  *First version 2026-12-04:* `scripts/lib/create_installer.py` (`is`,
  `make`), called by `install.sh` for a `Create_Installer_*.exe` given
  directly or found in a download folder; the work folder is
  `<cache>/<download name>/` (`prefix/`, `image/`, `incomplete/`,
  `.complete`). Not yet: the graphical installer's download list, a
  chosen folder for the image (now `--media-dir`), the disk
  check counting the download cache and the image together.
  Maintainer's test 2026-12-04 (Inventor Professional 2027 Create
  Installer, `--media-dir` on another disk, stopped with Ctrl+C and run
  again): the half image moved aside, the image finished, Inventor 2027.2
  installed with its `WF5/` update. The `Autodesk Inventor Nastran 2027 -
  (EN)` folder seen under `C:\users\Default\Downloads\Autodesk\` was not
  built by that run: `Default\Downloads` in a new prefix is a link to the
  user's own `~/Downloads`, which still held the NINCAD image from the
  quiet-mode research of 2026-12-03 (found 2026-12-05, when it showed up
  in a fresh prefix for Vault too). The installer follows no links there,
  so it neither used nor removed it.
- **Phase 3 - components, also added to an existing prefix.** First on
  the command line:
  - The prefix records what it holds (product, year, components,
    versions) in `<prefix>/.inventor-on-linux/`.
  - A component is either part of the product's image (Nastran,
    Electrical Catalog Browser, Content Center) or a companion product
    with its own image (Vault; later others, under the AGENTS.md
    exception). Both go through the same layers: image, plan, install,
    migrations.
  - Adding one later, e.g.
    `install.sh --prefix ~/.wine-inventor2027 --add vault --source Create_Installer_<Vault>.exe`,
    takes a reflink snapshot of the prefix first and returns to it if the
    step fails.
  - **Vault PR #8 moves onto this path** as the first companion
    component (its install and its Inventor add-in); its migrations are
    renumbered (0014 Vault, 0015 TrueView #28). It is not merged before,
    so the work is not done twice.
- **Phase 4 - JSON events and the GUI.** The installer emits events
  (step, state, progress, error); the GUI only shows them. Screens: the
  product (Inventor, AutoCAD, Revit, ... through their profiles) and the
  source (Create Installer, image, Browser download); the plan with
  components to tick and the terms checkbox; after installing, **Manage
  prefix**: what is installed, *Add component*, Repair, Update, Roll
  back, Start.
- **Phase 5 - more products.** AutoCAD as a profile (comparison with
  Windows, gaps closed, an AutoCAD release); Revit after that (Wine work
  on DataIntegrity first); the core in its own repository once AutoCAD
  uses it. The update service with the snapshot (step 2 of "Downloads and
  updates" below) builds on phases 2 and 3.

Split of the work: Codex takes isolated, well-testable items of phase 1
(#32, #34, exit codes, golden plans); a Claude session takes the parts
that need the whole picture (phase 3: prefix state, the component model,
Vault on the new path; then the JSON events). Each reviews the other's
changes, as with the winum candidates.

**Fonts and text rendering** are a separate workstream (section "Fonts"
below), as they concern every product.

## Create Installer is the way to install (decided 2026-12-04)

After the first real install from a Create Installer (phase 2), the
maintainer decided:

- **One way, documented:** README and GUI describe only Autodesk's
  Download (Products and Services → the product → arrow next to Install →
  Download; not "Custom Install", corrected by the maintainer 2026-12-05),
  which gives a Create Installer (`Create_Installer_*.exe`); the GUI
  lists it first and prefers it over a Browser download of the same
  release. The older inputs (Browser download, an unpacked image) keep
  working and stay in the README under "Older ways", not removed.
- **Updates both ways:** a new Create Installer with the update (taken from
  a folder at the image's top whose name changes: `WF5/`, `GWB/`) or Autodesk's separate `*_Update.exe`.
- **Add-ons of the same release into Inventor's prefix:** Vault, Nastran,
  Tolerance Analysis and other Inventor add-ons (AGENTS.md, one release per
  prefix, widened exception). A deployment that holds them builds several
  images; until phase 3 installs them, the installer installs Inventor and
  keeps the other complete images in `<work>/other-images/`.
- **AutoCAD, Revit and others** the same way, each from its own Create
  Installer into its own prefix, through the product profiles (phase 5).

Each product has its own Download and so its own Create Installer
(maintainer's list, 2026-12-05; the code after `Create_Installer_` names
the product, then release and update):

| Product | Create Installer |
|---|---|
| Inventor Professional | `Create_Installer_INVPROSA_2027_2_English_WIN64.exe` |
| Vault (client) | `Create_Installer_PLC0000006_2027_1_English_WIN64.exe` |
| Inventor Nastran | `Create_Installer_NINCAD_2027_English_WIN64.exe` |
| Inventor Tolerance Analysis | `Create_Installer_INVTOL_2027_English_WIN64.exe` |
| AutoCAD | `Create_Installer_ACD_2027_1_1_English_WIN64.exe` |
| Revit | `Create_Installer_RVT_2027_4_English_WIN64.exe` |

So the product codes go into the product profiles (which Create Installer
is which product, which prefix it goes to: INVPROSA/PLC0000006/NINCAD/
INVTOL into Inventor's, ACD and RVT into their own). Vault's code says
nothing about Vault, so the profile, not a name pattern, decides. Inventor
Nastran is also offered for Linux in the account (its solver; not used
here). Inventor's own image already holds Nastran (`InvNastran`, part of
`app.inventor`); what NINCAD's image adds to it is to be compared.

Next, in this order: phase 3 installs an add-on's Create Installer
(Vault first, PR #8) into the Inventor prefix of its release; the profiles
learn the codes; then the AutoCAD profile with its own Create Installer.

*Phase 3, first step (2026-12-05):* Vault's Create Installer builds
"Vault Basic 2027 (Client) - (EN)" with `manifest/app.vbc.xml` (5.8 GB,
measured). The Inventor profile maps `PLC0000006` to that add-on;
`create_installer.py classify` names a download's product and role, `make`
takes the image of the app asked for; `install.sh` installs an add-on
with `install-from-image.py --app vbc` into Inventor's prefix after the
updates, and refuses it without an Inventor there; the GUI lists it as an
add-on, not preselected. Vault's launcher, menu entry and DPI migration
come from PR #8 (rebased, its migration renumbered).

**Updates without Autodesk Access** (maintainer, 2026-12-05): Access is
not run - it is ODIS's own update mechanism, starts with Inventor, and
would need research and lasting maintenance. Updates come from a newer
Create Installer: the update it carries is installed, finished packages
are skipped. Whether a newer image's newer component packages (licensing,
Identity Manager, ...) are installed over the older ones, or skipped as
done, is to be checked with the next image that brings one. Separate component
installers (e.g. the Licensing Service update) may be accepted the same
way as `*_Update.exe` later.

Open (2026-12-05): Autodesk offers a Licensing Service update,
17.2.0.17154 ("Autodesk Licensing Service Update - December 2026", a
critical fix; an automatic update follows in the coming weeks), newer than
the 17.1.0.16893 in the 2027 images. Check it in a copy of a prefix (the
service starts, sign-in, licence) before the automatic update reaches
users' prefixes; Autodesk Access is skipped here, so how that automatic
update arrives under Wine is also open.

## One Setup and one launcher for every product (decided 2026-12-05)

The maintainer's decisions (2026-12-05):

- **One Setup application for every product**, not one per product: one
  window lists every installed product and release (Inventor 2027,
  AutoCAD 2027, ...) with Start, Repair and Update, and finds the Create
  Installer of every product a profile knows.
- **Its name is "winum Setup"** - one name for the Wine and the installer
  around it. Autodesk's name is not used for the tool (a trademark; the
  project is not Autodesk's); the products keep their own names in their
  menu entries ("Autodesk AutoCAD 2027"), as now.
- **The core stays in this repository.** The AutoCAD, Revit and later
  product repositories use it and hold their findings, docs and tools;
  what the installer needs of a product (its profile, its setup steps,
  its migrations) is in this repository, so one checkout installs every
  product. This replaces "the core moves to its own repository once two
  products are stable on it" in "Decision" above; a split can be decided
  again later.

How it fits together:

| Part | Now (Inventor only) | Then (every product) |
|---|---|---|
| Product data | `scripts/profiles/<product>.json` | the same, plus the product's setup steps and migrations |
| Launcher | `scripts/launch-inventor.sh` (`INV_APP=vault` for Vault Explorer) | `scripts/launch.sh --product <product> [--year Y]`; `launch-inventor.sh` stays as a two-line wrapper, so old menu entries and commands work |
| Menu entries | `autodesk-inventor-<year>.desktop` | `autodesk-<product>-<year>.desktop`, each calling `launch.sh` with its product and prefix |
| Setup | `io.github.harvi654.InventorInstaller.desktop`, "Inventor on Linux - Setup" | `io.github.harvi654.WinumSetup.desktop`, "winum Setup"; the old entry is removed when the new one is written |
| GUI | Inventor's releases, Inventor's downloads | every product of the profiles: installed releases per product, downloads per product, the product's name and icon from its profile |
| Wine | `~/.local/share/inventor-on-linux/winum-<release>-x86_64` | `~/.local/share/winum/<release>-x86_64`; the old folder becomes a link, `INV_WINE_HOME` still wins |
| Settings | `~/.config/inventor-on-linux/config.env` | `~/.config/winum/config.env` (read first), the old file still read; per-product values named by product |
| Logs | `<checkout>/logs/install-*.log`, `inventor-*.log` | `<checkout>/logs/<product>/...` |
| Prefixes | `~/.wine-inventor<year>` | `~/.wine-<product><year>` (profile `install.prefix`), unchanged for Inventor |
| Checkout | `~/inventor-on-linux` (`get.sh`) | unchanged: the repository keeps its name; `get.sh` and the Setup update it as now |
| Variables | `INV_*` | stay `INV_*` (every script, config.env and the AutoCAD and Revit repositories use them); a rename would be its own decision |

Rules for the change:

- **Nothing an installation has stops working**: every old command, path
  and menu entry keeps working through a wrapper or a link, until a
  release says it is retired (then into `docs/archive/`).
- Each step is its own pull request with the release checklist's runs
  (fresh install, upgrade of a prefix copy), as the steps of the AutoCAD
  path above.
- Changes to the user's desktop (menu entries, Setup, Wine's folder) are
  made by the installer and `update-project.sh`, not by prefix
  migrations: they are not in a prefix.

Order (after the AutoCAD path's step 3, whose values from the profile
these steps use):

1. `launch.sh --product`, with `launch-inventor.sh` as its wrapper; the
   menu entries call it.
2. "winum Setup": the new desktop entry and window title, the old entry
   removed; README and screenshots.
3. The GUI over every product's profile (installed releases, downloads,
   names).
4. winum's own folder (`~/.local/share/winum/`), with the link from the
   old one.
5. `~/.config/winum/config.env` and logs per product.

## One core, many products (agreed 2026-12-05)

From the outside review in [one-core-many-products.md](one-core-many-products.md)
(PR #100), taken over by the maintainer and the installer's assistant on
2026-12-05:

- **Which repository holds what:** this repository is the core for every
  product - installer, launcher, Setup, migrations, each product's
  profile, setup steps and migrations, and the releases (one version for
  every product). A product repository (AutoCAD, Revit) holds status,
  findings, measurements, docs and research tools, and links to the
  installation; no copies of scripts, no submodule. Issues: installation,
  launcher and Setup problems here, labelled `product: <product>`; how
  the program behaves under Wine in the product's repository.
- **Rule 1 - every migration names its products**, in a separate list
  `scripts/lib/migrations/PRODUCTS` (maintainer's choice, 2026-12-05: the
  step files and `SHA256SUMS` stay untouched, "never edit an old
  migration" keeps no exception). *Done 2026-12-05.*
- **Rule 2 - shared code does not name products:** what differs is a
  profile value or a script under `scripts/products/<product>/` (a new
  folder: `nix/inventor.nix`'s filesets name it when a Nix-run script
  uses it). A test counts product names in `scripts/lib/` outside an
  allow-list and fails when the count goes up.
- **Rule 3 - a core release checks every product:** the release
  checklist gets an AutoCAD section (fresh install from its Create
  Installer, its golden plan); a skipped AutoCAD run is recorded as
  deferred, and AutoCAD's golden plan must then be unchanged.
- **The largest item before a first AutoCAD install** (added by the
  installer's assistant): `0001-base-setup` and `finish-install.sh`'s 13
  steps mix what every product needs (Windows version, fonts, isolation,
  WebView2, the Wine runtime) with Inventor's (add-ins, Content Center,
  RealDWG, project files, registration). They are split into a common
  base and Inventor's part - new steps, listed in `PRODUCTS` - before
  AutoCAD's prefix is set up by the core; AutoCAD's own steps
  (`setup-prefix.sh`, `fix-acadprivate.sh` in its repository) become its
  steps here. *Done 2026-12-05:* Inventor's 0001 stays as it is (its
  prefixes get no new step); `0015-base-setup-common` is the common part
  for AutoCAD and Revit (`PRODUCTS`), the same as the AutoCAD project's
  `setup-prefix.sh`; 0002 (the Wine runtime) and 0011 (Wine's menu builder
  off) are for every product; `finish-install.sh --with-base` runs the
  product's own base setup again; `install.sh` sets up another product's
  prefix through them (still `INV_EXPERIMENTAL_PRODUCTS=1`, no menu entry
  yet). `fix-acadprivate.sh` is not needed any more: the installer expands
  `%ACAD_INSTALL_PATH%` from `setup.xml` (maintainer, 2026-12-05:
  `AcJab.dll` is in `AutoCAD 2027\`, none in `Program Files\`); it moves to
  the AutoCAD repository's archive. Maintainer's run the same evening
  (winum-11.23-1, AMD RX 9060 XT, KDE Plasma 6 on Wayland; AutoCAD on
  Wine's own Direct3D by its profile): the prefix from the first core
  install set up by 0002, 0011 and 0015 (`[1/10]`-`[10/10]`), started with
  `launch.sh --product autocad`; About shows AutoCAD 2027.1.1, the Start
  page (WebView2) draws, sign-in, drawing, orbit, save, open and the
  sample drawings work; AutoCAD exited with code 96 when closed (not yet
  compared with Windows).
- **Order to an AutoCAD beta:** (1) `PRODUCTS` with its test; (2) release,
  prefix and image values from the profile, `--product` to override
  `target.py` (*done 2026-12-05:* common.sh chooses release and prefix by
  the product's main program and prefix name - Inventor's values written
  in common.sh, compared with its profile by a test; `install.sh` restarts
  itself for the downloads' product; for users it still installs only
  Inventor, `INV_EXPERIMENTAL_PRODUCTS=1` installs another product's image
  into its own prefix and stops before the setup); (3) `launch.sh --product` (*done 2026-12-05:* `launch-inventor.sh` became
  `launch.sh`, with `--product`, `--year`, `--app`; the old name is a
  one-line wrapper with `--product inventor`; other products start only
  with `INV_EXPERIMENTAL_PRODUCTS=1` and skip Inventor's add-in, .NET and
  file-icon steps. The first AutoCAD install through the core, the same
  day: `Create_Installer_ACD_2027_1_1_English_WIN64.exe` with
  `INV_EXPERIMENTAL_PRODUCTS=1` into a new prefix - product detected,
  release 2027, the `Q1S/` update installed, language en-US, no failed
  step, the prefix recorded as `autocad 2027`); (4) the common/Inventor split
  above and AutoCAD's own steps; (5) AutoCAD's golden plan and checklist
  section; (6) the AutoCAD repository's README (install through the core,
  a works / partly / does not work table); (7) a core release that says it
  installs AutoCAD (e.g. v0.5.0, "AutoCAD beta"), after which the AutoCAD
  repository can become public.
- *v0.5.0 (2026-12-05):* AutoCAD becomes "beta" in its profile (`status`): installed and started without `INV_EXPERIMENTAL_PRODUCTS`, with its own menu entry (`launch.sh --product autocad`); Revit stays experimental. Golden plan and checklist section 5b for AutoCAD.
- Steps 4 and 5 of "One Setup and one launcher" (winum's own folder,
  `~/.config/winum/`, logs per product) wait until something needs them.
  Renaming this repository is decided once AutoCAD is stable.

## Python and product profiles (decided 2026-12-04)

The maintainer takes items 1, 3 and 4 of section 5 of
[review-2026-11-29.md](review-2026-11-29.md) into this plan, in this form:

- **Gradual, not a rewrite.** The installation core was just proven end to
  end (phase-1 test, 2026-12-03: clean install, upgrade of a copy of an old
  prefix, the image's own update); a rewrite in one go would throw that
  away, and the golden plans and upgrade tests could no longer say what
  broke. New core code is written in Python; Bash code moves when it is
  touched anyway.
- **Order:**
  1. **Product profiles as data** (phase 1, now): `scripts/profiles/<product>.json`
     with a schema version, read by a small Python module; the shell asks
     it for values. JSON, not TOML: Python's `tomllib` is missing before
     3.11 (Ubuntu 22.04), and the installer adds no pip packages. The
     first user is the graphics step (DXVK, vkd3d-proton, `d3dcompiler_47`
     per product).
  2. **One orchestrator in Python** (with phase 2): a new entry point takes
     over the eight steps of `install.sh` one at a time, starting with the
     new layer "get the image" (Create Installer); `install.sh` stays as a
     thin entry point with the same options. Each step that moves passes
     the golden plans, a clean install, the upgrade of a prefix copy and
     an update, as in the phase-1 test.
  3. **JSON events** (phase 4) come from that orchestrator; the GUI only
     shows them.
- **Stays in Bash** until it is touched: the numbered migrations (each a
  proven file, never edited), the launchers, `finish-install.sh`.
- **Standard library only**: no pip dependencies (Nix build, distribution
  packages).
- **Directory split** (`core/`, `products/<product>/`, review item 1) waits
  for phase 5, when AutoCAD uses the core: done now it would move paths
  that the Nix filesets (`nix/inventor.nix`), the AutoCAD and Revit
  repositories (`INVENTOR_DIR`) and the docs refer to. New files are
  placed so that the split stays a `git mv`: profiles in
  `scripts/profiles/`, product-neutral Python in `scripts/lib/`.
- **Interfaces** (review item 2): the profile schema is versioned from
  the start (`"schema": 1`); the CLI and the event schema get versions
  when the orchestrator and the events exist.

## Safety net

1. **Release checklist per product:** a fresh install from the image; an
   **upgrade of a copy of the previous release's prefix** (this would have
   caught 0010 before v0.4.0); an old prefix without .NET Framework 4.8
   kept as a test fixture.
2. **Golden plans:** the `odis-plan.py` output for each product image
   (package names, versions, INSTALLDIR values, what is skipped and why)
   kept as text in the repository and compared before a release; every
   difference is explained. Names only, no Autodesk files.
3. **Comparison with Windows** (`tools/compare-reference.py`) for the
   newest release of each product: done for Inventor 2027 and 2027.2,
   AutoCAD 2027 next.
4. **Every migration is tested with and without .NET Framework 4.8** and on
   an old prefix.

## Work items, in order

1. Shared fixes in the core:
   - Access/ODIS under other manifest names (#32);
   - robustness: atomic state, stamped unpack cache, the licensing
     service's address from its `.data` file (#34);
   - the sign-in callback uses the running session's Wine, not
     `select_wine`'s (AutoCAD notes 2026-11-17, finding 2);
   - DXVK and vkd3d-proton as a common setup step, not only in Inventor's
     `finish-install.sh` (finding 3) - but switched on per product
     profile: AutoCAD keeps Wine's own Direct3D (DXVK hides its
     overlays, vkd3d-proton crashes orbit), Revit cannot use DXVK
     (no D3D11 class linkage, no WARP). And `install_dxvk` sets
     `d3dcompiler_47` to `native`, which only Inventor can have: Revit
     and AutoCAD bring no `d3dcompiler_47.dll` and need
     `native,builtin`, otherwise Revit does not start at all (`c0000135`,
     Revit notes 2026-11-26);
     *done 2026-12-04:* `scripts/profiles/{inventor,autocad,revit}.json`
     (schema 1), `scripts/lib/profile.py`, `cfg_graphics` in
     `configure.sh`; Inventor's prefix gets the same registry writes as
     before (tests), its base migration is unchanged; the AutoCAD and
     Revit `setup-prefix.sh` call `cfg_graphics` with `INV_PRODUCT` set;
   - **Autodesk's terms before installing** (below); *done 2026-12-03/04*
     (#71, the question on the terminal itself #76);
   - the image's language (*done 2026-12-04*, #80): package languages
     first, else the languages `setup.xml` declares (Revit lists 14 and
     keeps no trace of the download's language, so it asks); an explicit
     `--lang` must be one of them;
   - release checklist and golden plans for Inventor: golden plans #74,
     checklist `docs/release-checklist.md` (2026-12-04).
2. Product profiles, without changing what Inventor gets (proved by its
   golden plan and the tests).
3. AutoCAD: profile, comparison with Windows in the offline VM, the gaps
   closed, then an AutoCAD release.
   *2026-12-05, the installer's path for AutoCAD (maintainer: no add-ons
   now, the whole install path ready for AutoCAD first):*
   1. the AutoCAD Create Installer measured (below);
   2. the profiles name where the installer finds and puts each product
      (`install`: default prefix, the image's application, the update's
      file pattern, the main program) and the Create Installer codes of
      AutoCAD (`ACD`) and Revit (`RVT`) - data only, Inventor's values
      are exactly what the installer assumed;
   3. `install.sh` takes the product from the download and its values
      from the profile; the prefix records its product and refuses
      another one; this decision moves to Python (first piece of the
      orchestrator). *First part 2026-12-05:* `scripts/lib/target.py`
      tells the product of the downloads (Create Installer code, the
      image's `manifest/app.*.xml`, Inventor's file names) and the
      programs in a prefix (its record `.inventor-on-linux/product`, or
      each profile's main program); `install.sh` stops for another
      product's download before anything is installed (an unpacked
      AutoCAD image used to be installed into an Inventor prefix), refuses
      a prefix holding another program, and records `inventor <year>`.
      Still to do: the release, prefix and image values from the profile
      instead of Inventor's, so the stop for other products can go;
   4. the prefix setup per product: the 13 steps split into common and
      Inventor-only ones; AutoCAD's `setup-prefix.sh` and
      `fix-acadprivate.sh` become steps of its profile;
   5. launcher and menu entry from the profile; then a first AutoCAD
      install through `install.sh` into a new prefix.
   Measured 2026-12-05 (`Create_Installer_ACD_2027_1_1_English_WIN64.exe`,
   `create_installer.py make ... acad.en-US`, winum-11.23-1, image only, no
   install): the image has `manifest/app.acad.en-US.xml` (the language is
   part of the application's name, unlike Inventor's `app.inventor.xml`),
   its update in `Q1S/AutoCAD_2027.1.1_Update.exe` (Inventor: `WF5/`,
   Revit: `1A2/`), `setup.xml` names `en-US` only; top level `3rdParty/`,
   `Content/`, `manifest/`, `ODIS/`, `Q1S/`, `SetupRes/`, `x64/`, `x86/`,
   `Setup.exe`, `setup.xml`, `setup_ext.xml`.
4. Revit after that: it stops in DataIntegrity, which is Wine work first.
   Found for its profile (2026-12-04, Czech Revit 2027 image): the image
   carries its update in `1A2/Revit_2027_4_0.exe` (with `1A2/setup.xml`),
   where an Inventor image has `WF5/Inventor_<release>_Update.exe`;
   `image_updates` looks for `Inventor_*_Update.exe` in any folder at the
   image's top (the folder's name changes from build to build: `WF5/`,
   `GWB/`, `1A2/`), so only the file pattern belongs in the product profile.

## Autodesk's terms before installing

Done 2026-12-03 (`scripts/lib/autodesk-terms.sh`, `install.sh`, the GUI's
tick box, `tests/test_autodesk_terms.py`). The images carry no text of the
agreement (only `ODIS/7z-license.txt`; `setup.xml` names none), so the
installer links the page that ODIS's "Terms of Use" link opens (checked by
the maintainer on Windows); the acceptance is recorded once per prefix in
`<prefix>/.inventor-on-linux/autodesk-terms` (date, link, how). Nix: the
flag at @krokosik's next batch update.

On Windows, Autodesk's installer (ODIS) shows the terms and goes on only
after the user agrees. Our installer runs the packages directly; the
manifests themselves pass `ADSK_EULA_STATUS=#1` to the MSI packages (the
project's code does not set it), so the terms are never shown. Autodesk's
general terms are also accepted at account registration and by using the
products, but the website's terms say software that comes with a licence
agreement may not be installed before agreeing to it. The project does
what ODIS does:

- `install.sh` says, before anything is installed, that Autodesk software
  is installed under Autodesk's terms, links them
  (`https://www.autodesk.com/company/terms-of-use/en/general-terms`) and
  asks for `yes`; `--accept-autodesk-terms` for unattended runs.
- The GUI installer: a checkbox with the link; Install stays off until it
  is ticked.
- README: one sentence in the installation section.
- The terms' text is not copied into the repository, only linked.
- Nix: the flag in its configuration, at @krokosik's next batch update.

## Downloads and updates without manual steps (decided 2026-11-22)

Two questions are kept apart: **who installs** (the project's installer,
which follows the ODIS manifests and is checked against Windows) and
**where the files and updates come from** (today: the user downloads the
image and each update by hand). The installer stays the base; ODIS is
not made the base, because it updates itself and changes under the
project, it can only be observed from outside (clean room), it needs
Wine gaps closed first (the signing timestamp of Autodesk's packages,
services in session 0, WebView2), some of its custom actions need
Windows PowerShell 5.1 (part of Windows, not redistributable; PowerShell 7
is no drop-in for InstallShield's actions), and it does not fit the Nix
build. In steps, each time-boxed (three rounds):

1. **Research: ODIS only for downloading.** Can Autodesk's web installer
   (or Autodesk Access) under Wine fetch the image and its updates without
   installing, so the project's installer installs from what it fetched?
   First test 2026-11-22: what the web installer downloads, where, and
   whether the latest update comes with it.

   Result of the first test (2026-11-23, Inventor Professional 2027.2
   web installer, "Install" method, throwaway prefix, winum-11.22-1):
   - The web installer is a 7-Zip self-extractor. It unpacks `Setup.exe`
     (the ODIS bootstrap) to `%TEMP%\7zD...\` and runs it.
   - Under Wine `Setup.exe` does not start: its private side-by-side
     assemblies `odis.bs.win` and `odis.bs.wx` (wxWidgets, `AdHttpLib.dll`)
     sit in `ODIS\odis.bs.win\` and `ODIS\odis.bs.wx\`, found on Windows
     through `<probing privatePath="ODIS"/>` in `Setup.exe.config`. Wine's
     `lookup_assembly` (ntdll `actctx.c`) never reads the application
     configuration file, so `+actctx` shows "Could not find dependent
     assembly odis.bs.win" and the loader fails with c0000135. This is a
     fourth Wine gap. Known upstream: bug 56648 (DWG TrueView), bug 58527
     (AutoCAD Electrical 2026), merge request 10753 under review. If it
     is merged by Wine 11.23 we get it with the rebase; otherwise it is a
     winum fix of our own (MEASURE first, then a test in `ntdll/tests`).
   - For the test only (not for the installer), the layout was arranged so
     Wine's existing lookup finds the assemblies (`Setup.exe` moved into
     `ODIS\`, a copy of `ODIS\` under it). Then the bootstrap window
     ("Preparing for installation...") works: it downloads one package,
     `%TEMP%\odis_download_dest\<GUID>\pkg.odis.tar` (430 MB, containing only
     `ODIS/AdODIS-installer.exe`), i.e. ODIS itself, and then opens the
     ODIS window. It was cancelled there; nothing was installed.
   - ODIS's own log names "Inventor Professional 2027.2": the web
     installer targets the latest update directly, it is not 2027.0 plus
     a separate update.
   - Autodesk Account offers a separate "Download" method that downloads
     the installer without running it and, according to Autodesk's
     download-method pages, includes the latest updates like "Install"
     does ("Direct download" mostly does not). That is the method to test
     next for download-only: what it produces (an image like the one the
     project installs from today?) and whether it needs ODIS installed.

   Result of the second test (2026-11-23, same prefix): **download-only
   works.** The "Download" method gives `Create_Installer_<product>_<ver>_
   <lang>_WIN64.exe` (32 MB, a 7-Zip self-extractor holding
   `AdOdisDeployTool.exe`, a Qt tool with its own downloader, plus the
   image's `setup.xml` and manifests). Under winum-11.22-1 it runs with no
   Wine errors, asks for no sign-in, downloads the packages into
   `C:\Autodesk\WI\<id>\pkg.*.tar(.xz)` (9.7 GB, a work cache) and writes
   an ordinary unpacked image to `Downloads\Autodesk\Inventor Professional
   2027 - (EN)\` (9.8 GB: `Setup.exe`, `setup.xml`, `manifest\`, `x64\`,
   `x86\`, `3rdParty\`, `Content\`). The latest update comes with it:
   `WF5\Inventor_2027.2_Update.exe` (3.5 GB) with its own `WF5\setup.xml`,
   linked by a `setup_ext.xml` in the image root ("Inventor Professional
   2027.2 Update", depending on the product). Nothing was installed.
   Checked the same night: a dry run of `install-from-image.py` on that
   image passes all 34 steps. The download was repeated from scratch in
   a new prefix on another disk and, from the same `Create_Installer`
   file (SHA-256 compared), in an online Windows 10 VM snapshot;
   `tools/image-manifest.py compare` against `tools/image-manifest.ps1`'s
   list: 261 files, 9.78 GB on both sides, all 261 identical (SHA-256,
   size, path), nothing missing or extra. Wine downloads exactly what
   Windows does.
   Installed the same night (2026-11-23) from that image into a fresh
   prefix on another disk: `scripts/install.sh IMAGE UPDATE --prefix ...
   --skip-packages --no-desktop`, with `WF5\Inventor_2027.2_Update.exe`
   unpacked by hand first (the installer would unpack it into `~/.cache`).
   Product 34 steps, update 19 steps, migrations to 0012; Inventor starts,
   signs in, and About shows Release 2027.2, Build 334. Two update steps
   fail and are allowed by the manifest: the WebView2 runtime installer
   (known; `finish-install` installs WebView2) and ".NET Windows Desktop
   Runtime 10.0.0". The latter is explained: the product image already
   installed 10.0.9, and the update's 10.0.0 bundle detects the newer
   related bundle, skips its plan as a downgrade and exits with 0x666
   (1638, ERROR_PRODUCT_VERSION; its own log in `%TEMP%`, "Plan skipped
   due to related bundle of plan type Downgrade"). Windows does the same,
   which is why the manifest allows the failure. The installer sees 102
   because a process's exit status on Linux keeps only the low byte
   (0x666 & 0xff = 0x66); reading the full code (through a `.cmd`
   wrapper and `%ERRORLEVEL%`) would let the log say "already newer"
   instead of FAILED. An older prefix has 10.0.0 because the earlier
   Browser-download image carried 10.0.0. The uninstall entries say
   31.0.19200 in both this and an updated prefix: Autodesk does not change
   them with an update, so the release is read from About.
   Quiet mode (2026-12-03, winum-11.23-1): the self-extractor unpacked with
   `7z x`, then `AdOdisDeployTool.exe -q -m <collection.xml> -p <log
   folder>` in a throwaway prefix downloads and writes the same image
   without a window and exits 0 - but only with a **full Windows path**
   for `-m` (`Z:\...\collection.xml`). With the bare name
   `collection.xml` it downloads everything (9.7 GB in `C:\Autodesk\WI`)
   and then stops at "Copy manifest files" with "File not found:
   NVPROSA_2027_en-US\setup_ext.xml" and exit 1: the tool cuts the
   length of the `-m` folder plus one separator off the image's relative
   file names, so an empty folder cuts the first letter of
   `INVPROSA_...`. Not a Wine problem (same with a trailing backslash in
   `DeploymentImagePath` or without, and from a path without symlinks);
   phase 2 always passes the full path. The image keeps the base release
   (2027.0, build 192) and the update in `WF5\`; `install.sh` installs
   that update after the product since PR #75.
   Open: whether the
   work cache can be removed once the image is written; and whether the
   download link inside `Create_Installer_*.exe` expires (re-running it
   later would then need a new download from Autodesk Account).
2. **The project's own update service**, shared by all products: a timer
   (monthly by default) that says updates are available and, on the
   user's yes, takes a reflink copy of the prefix, gets the update (step 1
   or files the user downloaded), installs it with the project's
   installer, checks it (golden plan, a start of the program), goes back
   to the copy if anything fails, and then rests until the next window.
   Updates come in batches, never in the middle of work. Part of the
   check can be a small .NET smoke test built on Linux (a WinForms and a
   WPF window, a COM call, an exception crossing native and .NET code),
   run before the program itself: it does not find more than the program
   would, but it fails earlier and names the area (2026-11-23).
3. **The three Wine gaps as proper winum fixes** (tests, L1); they also
   help licensing and WebView2 (sign-in, Assistant).
4. **Only then: ODIS as an optional full path**, run on a copy of the
   prefix with the project's GUI watching it and comparing the result with
   what the project's installer does; actions that cannot run under Wine
   (PowerShell) are skipped and listed. It becomes the default only if
   that comparison holds over several releases.

If step 1 does not work, step 2 still works with files the user
downloads, so no step is wasted.

Maintainer, 2026-11-26: **stability first, updates are not a priority.**
A user who downloads a `Create_Installer_*.exe` gets the latest release
with its update already in it, so most users never need an update path.
Autodesk's release notes decide when a new release is worth installing.
Autodesk Access (Autodesk's own updater) inside the prefix is an
experiment for later, not part of the plan. Updates within a release year
stay what step 2 describes: the project's installer on a reflink copy of
the prefix, never a downgrade, a new release year always a new prefix.

What is known about `Create_Installer_*.exe` (tests of 2026-11-23): it
carries the image's `setup.xml` and manifests and its own downloader, and
the product version is in its name and its manifests (Inventor 2027.2,
Revit 2027.4). That points to a fixed version, but it is not tested.
Test to run once Autodesk publishes the next update of a product we have
an older `Create_Installer` for (the Inventor 2027.2 file of 2026-11-23,
SHA-256 recorded):

1. Run the old file again in a throwaway prefix (download only, as in the
   second test) and record whether it still downloads at all (the open
   question of an expiring link above).
2. Compare the new image with the one of 2026-11-23 with
   `tools/image-manifest.py compare`: identical (the file is pinned to
   its version), or the newer update (it asks the server for the latest).
3. Download a fresh `Create_Installer` from Autodesk Account for the same
   product and compare file names and sizes with the old one: does
   Autodesk publish a new file per update?

The answer decides what the README tells users: "keep your installer
file, it reinstalls the same version" or "download a fresh one when you
reinstall". The launchers already take the newest licensing service
folder installed in the prefix (`detect_prefix_versions`,
`latest_version_dir` in `scripts/lib/common.sh`), so an update of the
service needs no launcher change; the test still starts the program
once after the update to confirm it.

## Fonts (2026-11-23)

What is known: Wine ships its own Tahoma (LGPL) and maps the classic
Win32 UI font (`MS Shell Dlg`) to it; WPF and newer UI ask for Segoe UI,
which may not be distributed. The installer's default
(`scripts/linux-fonts.sh`) copies Liberation, Noto and DejaVu into the
prefix and maps Windows family names (Arial -> Liberation Sans, Segoe UI
-> Noto Sans, ...); `INV_FONTS=windows` copies fonts from the user's own
Windows installation. Without any Windows fonts WPF's fallback fails fast
(`docs/arch-hyprland.md`, "Windows fonts are required"). Autodesk brings
its own engineering fonts (AIGDT/AMGDT in Inventor; AutoCAD its SHX fonts
and a few TrueType fonts) - to be listed per product from the prefix and
the Windows reference, not assumed. @krokosik found (#13, #18, Nix only)
that small Tahoma text is jagged because Wine takes anti-aliasing from
fontconfig first: with `rgba` none it never reaches ClearType, while
Windows uses ClearType by default (`FontSmoothingType=2`).

Order:
1. **Inventory, measured:** which families Inventor and AutoCAD ask for
   and what Wine gives them (a `+font` trace summary), and which fonts the
   Windows reference install puts into `C:\Windows\Fonts`
   (`compare-reference.py` already lists the files).
2. **Wine first:** whether Wine should follow the registry's ClearType
   setting over fontconfig is a winum candidate (test measured in the
   offline VM; krokosik's probe ran on a networked machine, so it is
   re-run there).
3. **Project settings like Windows:** `FontSmoothingType=2` and the
   family mappings as a migration, after step 2 decides what the Wine
   side covers; krokosik's Nix logic ported to `scripts/` where still
   needed, so both paths render the same.
4. Segoe UI stays the user's own (their Windows fonts); the free mapping
   remains the default.

## Not part of the installer

- **Autodesk Genuine Service** stays optional (`--with ags`): AutoCAD 2027
  started on Windows with its folder moved away and reported nothing
  (maintainer, 2026-11-22), and its installer fails under Wine (its custom
  action needs Windows PowerShell).
- **Licensing service and Identity Manager updates** come on Windows
  through Autodesk Access, not with the product updates (Inventor 2027.2
  had neither; the AutoCAD VM had Identity Manager 1.19.2.0 where the
  prefix has 1.16.5.1). Open: an optional step that installs Autodesk's
  standalone installers the user downloads (the project never downloads
  Autodesk files itself).
