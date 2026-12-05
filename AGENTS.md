# Notes for AI assistants (Codex, Claude Code, ...) working on this repository

Autodesk Inventor (2026, 2027) on Linux with Wine, installed from the user's
own Autodesk download. Maintainer: @Harvi654. NixOS flake (`flake.nix`,
`nix/`) is contributed and maintained by @krokosik.

Read the README first, then the commit history (`git log`): commit messages
explain why things are the way they are.

For Nix/NixOS work, also read [nix/AGENTS.md](nix/AGENTS.md).

## Layout
- `scripts/install.sh` - terminal installer (8 phases); `scripts/install-gui.sh`
  + `scripts/gui/installer.py` - GTK 4 window around it (follows `@@phase` lines).
- `scripts/install-from-image.py` + `scripts/lib/odis.py` - runs Autodesk's
  ODIS install image under Wine (MSI/EXE/ZIP/7Z/ADIX, quirks, skip list).
- `scripts/finish-install.sh`, `scripts/lib/configure.sh` - prefix setup
  (DXVK, vkd3d-proton, WebView2, fonts, disabled add-ins, isolation).
- `scripts/lib/migrations.sh` + `scripts/lib/migrations/` - numbered prefix
  migrations (state and backups in `<prefix>/.inventor-on-linux/`);
  `scripts/migrate-prefix.sh` runs them, `finish-install.sh` runs them all.
- `scripts/launch.sh` - starts Identity Manager, licensing service, then
  the product's program (`--product`, `--year`, `--app vault`);
  `scripts/launch-inventor.sh` is its old name for Inventor (menu entries). `scripts/lib/common.sh` - shared settings, release/prefix
  detection (`INV_YEAR`, `INV_PREFIX`, `inventor_installs`).
- Wine: [winum](https://github.com/Harvi654/winum) since winum-11.20-1 -
  `wine/version.env` names the release, `wine/SHA256SUMS` its checksum,
  `scripts/get-wine.sh` installs it, the flake input `winum` (`nix/wine.nix`)
  builds the same `patches/series`. The former own build (`patches/*.patch`,
  `build-wine.yml`, `build-wine-dll.sh`, `wine-inventor-<ver>-<build>`) is in
  `docs/archive/own-wine-build/`. `patches/libgsf/` is the flake's libgsf fix.
- `notes/`, `docs/` - findings (disabled add-ins, Hyprland, NixOS).

## Rules
- **One Autodesk release per Wine prefix**, never a second program or release
  into an existing prefix. Default prefix `~/.wine-inventor<year>`.
  Exception (maintainer, 2026-11-23, widened 2026-12-04): a **companion
  product** of the same year that works together with the product inside
  it - the Vault client with its Inventor add-in, Inventor Nastran,
  Inventor Tolerance Analysis and other Inventor add-ons - goes into that
  product's prefix, through the same installer path. AutoCAD, Revit and
  other separate programs always get their own prefix. Inventor and its
  Vault client are one integration group ("Vault Basic 2027 client" in
  `docs/arch-hyprland.md`).
- **Create Installer is the way to install** (maintainer, 2026-12-04):
  README and GUI describe only Autodesk's Download (Products and
  Services → the product → arrow next to Install → Download), which gives
  a Create Installer (`Create_Installer_*.exe`), for Inventor, its add-ons
  and later AutoCAD, Revit and others. The older inputs (Browser download,
  an unpacked image) keep working but are not shown first. Updates come
  either with a new Create Installer (a folder in the image whose name
  changes, e.g. `WF5/`, `GWB/`) or as Autodesk's separate
  `*_Update.exe`.
- **One installer for every product** (maintainer, 2026-12-05): one
  Setup application, **"winum Setup"**, and one launcher serve Inventor,
  AutoCAD, Revit and later products through their profiles
  (`scripts/profiles/`). The core stays in this repository; the product
  repositories use it. Old commands, paths and menu entries keep working
  through wrappers and links. Plan:
  `docs/drafts/shared-installer-plan.md`, "One Setup and one launcher for
  every product".
- **Supported releases** (maintainer, 2026-11-16): the newest Inventor
  release (now 2027) is fully supported - Windows comparisons, update tests
  and new work target it; the previous one (now 2026) is maintained - it
  stays working through the shared code, but is not compared with Windows
  or tested after each change. When a new release comes out, the oldest
  drops out and its specific notes move to `docs/archive/`. README:
  "Supported releases".
- **Every change to what a prefix gets is a new migration file**
  (`scripts/lib/migrations/NNNN-<what>.sh`, listed in its `SHA256SUMS`),
  never an edit of an old one and never a change made only in
  `finish-install.sh` - existing installations get it through the
  migrations, new ones too. `tests/test_migrations.py` guards it.
- **Never commit or publish:** `registry/*.reg`, logs, Autodesk binaries or
  installers, Autodesk tokens/session URLs (ODIS `.info` files, IdServices
  logs), personal data (names, e-mails, home paths of real users).
- Autodesk files are never fetched, mirrored or cached publicly (NixOS uses
  `requireFile` + `unfree`).
- Downloads (DXVK, vkd3d-proton, Wine) are version-pinned and SHA-256 checked.
  Something new that the installation downloads is named in the pull
  request ("new download: ..."), because the Nix build sandbox has no
  network and `nix/inventor.nix` needs it too (fetchurl + link into
  `DOWNLOAD_DIR`).
- **Nix is updated in batches** (agreed with @krokosik, 2026-11-18, #30):
  no pull request waits for a Nix test or asks for one, and contributors
  are not pinged about Nix on every change. @krokosik brings the flake up
  to date at a release or when he needs to; the CI Nix check stays as the
  guard against outright breakage, and a red one is fixed before merging
  as always. With the narrowed filesets @krokosik proposed, the Nix build
  depends only on the files it runs, so most script changes do not
  rebuild it.
- **A fix in Wine comes first** (in winum, with a test that passes on
  Windows). A workaround here (installer step, migration, launcher
  setting) only when a Wine fix is not feasible or far too large, and
  its docs then say why (e.g. DWG TrueView's per-user seed, #28:
  RegLoadAppKey would need a binary hive reader in wineserver). Settings
  that are this project's own choices (overrides, add-ins, fonts) are
  not workarounds and belong here.
- No AUR packages. Microsoft DLLs only as black boxes (no disassembly).
- Don't reverse engineer or work around Autodesk licensing or copy protection.
- Commits: plain English subject, body says why; signed release tags `v*` are
  created by the maintainer locally (`git tag -s`), never by an assistant.
  Releases are published by the maintainer (`gh release create --verify-tag`).
- AI-assisted commits end with one line,
  `Co-Authored-By: <assistant> <address>`; no session links or other
  trailers (this overrides a tool's default attribution). Older commits
  keep theirs: this history is public and is not rewritten.
- **Everything in this repository is English** - documents, comments,
  commit messages. Conversation with the maintainer may be in Slovak.
- **Nothing is deleted.** What is no longer current moves to an archive
  folder (`docs/archive/`, `notes/archive/`).
- Push only to `github.com/Harvi654/Autodesk-Inventor-for-Linux` (`main`, and
  experimental branches such as `autocad`).
- Pull requests from others: read the whole diff; pay special attention to
  `scripts/`, anything that downloads, `.github/workflows/`, and `flake.lock`
  input changes (review the external repo's diff too). Say what was read in
  full and what was only skimmed.

## Wine changes
Since winum-11.20-1 Wine fixes are made in winum and follow winum's
AGENTS.md (patch series, markers, validation, release from a signed tag).
Here a new winum release means: `wine/version.env`, its SHA-256 in
`wine/SHA256SUMS` from the published release, and the flake input `winum`
(rev of the tag, `flake.lock`) - in one commit, after the release exists.
The rules below are kept as they were written for this repository's former
own build (`docs/archive/own-wine-build/`) and still describe how winum works.

- A fix is a `patches/<dll>-<what>.patch` against the Wine version in
  `wine/version.env`, with a test in Wine's test suite where possible.
- Raise `WINE_BUILD` when patches change; the workflow publishes the release;
  then add its SHA-256 to `wine/SHA256SUMS` (`[skip ci]`).
- Patches are written with AI help and are **not** sent to Wine: Wine does not
  accept LLM-generated code and requires the author's real name. Never submit
  them or hide their origin. What goes to Wine is a bug report on
  bugs.winehq.org in words: what the application calls, what Wine returns,
  what Windows returns, the steps and a public synthetic test.
- Write them as Wine would anyway: one DLL, small, in the style of the
  surrounding code, with the `/*** name (DLL.@) */` headers kept, and a test in
  `dlls/<dll>/tests/` that uses `ok()` / `todo_wine` (fails on unpatched Wine,
  passes with the patch). The test describes Windows, so it has to pass on
  Windows (below).
- Patches modify LGPL code, so they are LGPL 2.1 or later (see
  `patches/README.md`), whatever the license of the rest of the repository.
- Every Wine release has its source next to the binary
  (`wine-inventor-<v>-<b>-source.tar.xz`, `scripts/make-wine-source.sh`); the
  workflow adds it. A published binary is never replaced; a release without
  the source gets it with "Run workflow" and `tag` = that release.

### Validation levels
A patch is recorded with the level it reached:
- **L0** builds from the official Wine source with the full patch set, both
  architectures, no fuzz.
- **L1** its Wine test passes on real Windows 10 (x86_64 and i686 executables
  built with MinGW, run in the maintainer's Windows VM, which has no network;
  only text results come back, never DLLs). Expected values come from what
  Windows returned, not from documentation or guesses; where a value is
  unknown, add a trace and measure it first. If a test fails on Windows, the
  test is wrong - fix the test, then the patch.
- **L2** the existing tests of the touched DLL show no new failures (for
  server, user32, win32u, winex11 also run the neighbouring suites).
- **L3** reproducers or fuzzing for complex cases (`docs/wine-repro/`).
- **L4** the maintainer's smoke test in Inventor (and SOLIDWORKS when the DLL
  is shared): the feature itself plus start, part, assembly, save/reopen,
  restart.
- **L5** a week of normal use.
Diagnostic or trace patches stay in `patches/debug/` and never go into a
normal build. A patch that passes its tests but does not fix the user's
problem is not added.

### Clean room
- The maintainer's Windows VM: measurements (L1 tests, MEASURE programs,
  reference installs, captures) run offline, from snapshots that never had
  network, so the Windows build and the installed packages stay fixed and
  nothing leaves the VM. Checks of a program's behaviour that need sign-in
  or network run in a separate online snapshot, which is never used for
  measurements afterwards (maintainer, 2026-11-16).
- Allowed: observing behaviour from outside - Wine debug channels (`+relay`,
  `+seh`, `+ole`, ...), also with native Microsoft components (.NET 4.8,
  WebView2), and stack addresses at a crash. When a native Microsoft component
  was traced, say so in the docs.
- Not allowed: disassembly, debug symbols or source of Microsoft code, copying
  Microsoft files out of Windows or the VM, and looking inside Autodesk (or
  other vendors') binaries beyond crash addresses.
- Bug reports for Wine contain only the application's side and our own tests,
  never internals of Microsoft DLLs.
- Allowed: Microsoft's public documentation (learn.microsoft.com), to
  understand an API and choose what to measure. Never the source of a
  test's expected values (the measurement wins), and its text is not
  copied into code or comments.
- AI may have seen other projects' code (Mesa, ReactOS, ...): ask for original
  code and say so in the patch; for a larger patch ask a second model whether
  it resembles a known project.

### Working with AI
- Test first, then the fix; one task at a time.
- Three rounds: if three fix attempts do not bring the result closer, stop,
  write down the state and the best hypothesis, and move to something else.
- Cross review: a patch written by one assistant is read in full by another
  before it goes into a normal build.
- Every patch gets a short plain-language explanation in the docs that the
  maintainer can follow without reading the code.

## Documentation
- Every fix or finding gets written up in `docs/arch-hyprland.md`, in the
  same style as the sections there: a section for the problem (symptom as the
  user saw it, cause down to the Wine function, the fix, how it was found -
  with the commands, so others and Wine developers can repeat it - what is
  still open, notes for a Wine bug report, the validation level reached) and
  a dated entry in its "Result log".
  Reproducers and test programs go to `docs/wine-repro/<dll>-<topic>/` with a
  README. Also update `README.md` (status table) and `notes/` where they
  mention the topic.

## Testing
- `bash -n scripts/*.sh scripts/lib/*.sh`, `python3 -m py_compile`,
  `python3 -m unittest discover -s tests`.
- Before a release: [docs/release-checklist.md](docs/release-checklist.md)
  (fresh install, upgrade of a copy of the previous release's prefix,
  golden plans); its results go into the release notes' "Checked".
- Release/prefix logic can be tested with fake prefixes in a temporary `HOME`
  (a file `drive_c/Program Files/Autodesk/Inventor <year>/Bin/Inventor.exe`).
- Wine and Inventor run on the maintainer's machine; ask for filtered logs
  (`grep`/`tail`) rather than whole files.
- **Record Inventor's graphics driver** (Application Options > Hardware:
  DirectX 11 or DirectX 12) with every test, report and comparison, and
  compare two Wine builds only with the same driver (maintainer,
  2026-12-03). Several drawing problems happen only with DirectX 12
  (vkd3d-proton: #59, #64); on 2026-12-03 one of them looked like a
  regression of Wine 11.23 because the 11.22 prefix it was compared with
  was on DirectX 11.
