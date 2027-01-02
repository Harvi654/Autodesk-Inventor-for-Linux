# What works: full list

Everything tested in Inventor on Linux, with notes. The short overview is in the
[README](../README.md#what-works). Nothing here is guaranteed; see
[Disclaimer](../README.md#disclaimer). Found something that does not work? See
[Reporting problems](../README.md#reporting-problems).

| Status | Meaning |
|---|---|
| <img src="images/status/verified.svg" width="16" alt="">&nbsp;Verified | matches Windows: compared side by side with Autodesk's installer or Inventor on Windows |
| <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | everyday use, no known issue |
| <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | works in our tests, but not verified in depth, or in the development setup and coming with the next release - testers welcome |
| <img src="images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | works, with a known issue, a workaround or a limit (see Notes) |
| <img src="images/status/broken.svg" width="16" alt="">&nbsp;Not working | does not work yet |
| <img src="images/status/planned.svg" width="16" alt="">&nbsp;Planned | not supported yet, on the plan |

## Features

| Feature | Status | Notes |
|---|---|---|
| Installation from Autodesk's download | <img src="images/status/verified.svg" width="16" alt="">&nbsp;Verified | Autodesk's own installers run under Wine; no Windows needed |
| Updates (e.g. 2026.4) | <img src="images/status/verified.svg" width="16" alt="">&nbsp;Verified | |
| Sign-in and licensing | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | in your normal web browser |
| Other languages than English | <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | installed in the language of the download since v0.4.2: Spanish confirmed ([#53](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/53)), Korean being tested ([#60](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/60)) |
| Home page, New / Open | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | |
| Sketch, dimensions, constraints | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | |
| Part modelling (extrude, hole, ...) | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | |
| Assemblies | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | |
| Content Center (screws, nuts, profiles, ...) | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | about 7.5 GB (2027), installed by default. Changing a filter can close Inventor: fixed in the next winum release ([#45](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/45)) |
| DWG TrueView | <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | installed by default since 2026-11-16, as on Windows (installer completeness review); not tested in use yet |
| Electrical Catalog Browser | <img src="images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | as on Windows: needs Microsoft 365 Access Runtime (64-bit, not in Autodesk's image - Windows asks for it too, the user installs it there). It works on AutoCAD Electrical's catalog database; without AutoCAD Electrical it is empty on Windows too. Installed by default like on Windows (`--no-electrical` leaves it out). Tested: with Microsoft Access Database Engine 2016 (its `aceredist.msi`, installed by hand) the Browser opens and reads a catalog database; an optional installer step for it is planned |
| Design Accelerator (shafts, ...) | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | |
| Materials and appearances | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | |
| 3D view (Direct3D 11 via DXVK) | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | |
| Inventor 2027 (2027.2) | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | install, sign-in, parts, assemblies, drawings, Stress Analysis; the installer picks the version from the download names or, for an unpacked image, from its manifests; the 2027.2 Update installs (tested on Arch and in an Ubuntu 26.04 VM) |
| 3D view in 2027: Direct3D 12 via vkd3d-proton | <img src="images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | Inventor 2027 picks DirectX 12 when it works (Application Options > Hardware); without vkd3d-proton it falls back to DirectX 11 and warns once. Known issue: after an assembly is opened from a file, several identical parts (e.g. 26 of the same bolt) are drawn as one; with Graphics Driver = DirectX 11 all are drawn, but GPU ray tracing needs DirectX 12 ([#59](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/issues/59)) |
| CPU ray tracing (View > Ray Tracing) | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | runs on the processor - fans spin up, that is expected |
| GPU ray tracing (Inventor 2027) | <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | renders on the graphics card (Low/Draft/High) on an AMD RX 6400 and RX 9060 XT and an NVIDIA RTX 5080. Needs Inventor 2027 with **Application Options > Hardware > Graphics Driver = DirectX 12** (then the viewport and ray tracing run on Direct3D 12, i.e. vkd3d-proton), a card with hardware ray tracing and a Vulkan driver that supports it; a Wine fix and a vkd3d-proton fix (both in winum's builds the installer uses) and three settings, partly by hand for now. Expect: without the status bar workaround the status text overlaps; after ray tracing, Restore Down and maximising can leave the window drawn shifted until you minimise and restore it. [Details](arch-hyprland.md#gpu-ray-tracing-inventor-2027-works-in-testing) |
| Drawings (views, sections) | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | |
| Dimension text editor in drawings | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | symbols, GD&T and the symbol palette as on Windows |
| Export STEP, STL, PDF | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | samples in [docs/examples](examples) |
| iLogic | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | rules, parameters driving the model |
| Stress Analysis (mesh, simulate, results, animation) | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | |
| Sheet metal (face, flange, flat pattern, DXF export) | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | |
| Dynamic Simulation | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | joints, gravity, run and replay; the Simulation Player panel can end up behind the main window (Alt+Tab) |
| Frame Generator | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | Insert Frame with Content Center profiles |
| Frame Analysis | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | study, constraints, loads, Simulate and results, Inventor 2026 and 2027; in 2027 the iLogic pane sometimes stays on the left showing an old picture - View → User Interface → toggle iLogic clears it |
| 3D PDF (Anark) | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | the installer puts .NET Framework 4.0 (Microsoft's, pinned) and the install image's 4.8 into the prefix and turns 3D PDF on; with winum's typelib cache fix a part exports in about 15 s, an assembly in about 20 s. Publish confirmed on a clean Inventor 2027.2 installation. An installation from before 2026-11-11 has no .NET 4.8: [install again](../README.md#installing-again). Off without .NET 4.8 (Publish crashes on wine-mono). Needs testing by others. [Details](arch-hyprland.md#net-framework-48-in-the-prefix-installer-step) |
| Weldments | <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | a weld is created; not verified in depth |
| Tube & Pipe | <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | a tube route is created; not verified in depth - testers who use Tube & Pipe are welcome |
| Cable & Harness | <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | wires connect; not verified in depth - testers who use Cable & Harness are welcome |
| Inventor Studio | <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | starts, its ribbon and commands open; animations and renderings not verified |
| Shared Views (share, Autodesk Viewer) | <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | works with .NET Framework 4.8 (installed by default), on since 2026-11-16; off without it ([add-ins](../notes/disabled-addins.md)) |
| Interactive Tutorial | <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | the tutorial downloads and runs; its window opens at the far right and has to be moved by hand (WebView placement, open) |
| Autodesk Assistant panel | <img src="images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | its panel is drawn wrongly (WebView2): the only add-in off by default; `bash scripts/addins.sh enable assistant` turns it on |
| Open dialog: clicking quickly through folders | <img src="images/status/works.svg" width="16" alt="">&nbsp;Works | 2027: no previews yet, folder names missing in the path bar |
| GPU ray tracing in Inventor 2026 | <img src="images/status/broken.svg" width="16" alt="">&nbsp;Not working | not supported: 2026 has no DirectX 12 graphics driver, and its Direct3D 11 viewport would need Direct3D 12 → 11 shared textures, which DXVK and Wine don't have (krokosik's PR #3 got 2026.4 working with patches we don't carry). Clicking it hung Inventor 2026 once; untick GPU ray tracing - CPU ray tracing works. [Details](arch-hyprland.md#gpu-ray-tracing-inventor-2027-works-in-testing) |
| Status bar text after GPU ray tracing | <img src="images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | in a maximised window old text stays under new text; workaround: `ClientSideWithRender=N` for Inventor ([how](arch-hyprland.md#status-bar-old-text-stays-after-gpu-ray-tracing-workaround)) |
| Home page after closing Application Options | <img src="images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | can show an old picture until clicked |
| "Non-Unique Project File Names" dialog | <img src="images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | drawn white with only its Other button; Escape and Other work. Fixed by a winum candidate, not in a release yet ([details](arch-hyprland.md#non-unique-project-file-names-drawn-blank-winum-candidate)) |
| Emoji in file names | <img src="images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | shown as boxes in the Open dialog, the Recent list and the document tabs; needs Wine changes and an emoji font ([details](arch-hyprland.md#emoji-in-file-names-show-as-boxes-open)) |
| First start of Inventor 2027: "projects could not be found" | <img src="images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | a message about `...\guided-tutorial-plugin\INVNTOR\2027\TutorialData.ipj`: the Interactive Tutorial add-in points at its project before any tutorial is downloaded. OK dismisses it. Not compared with Windows yet - likely the same there |
| Small "Default" window at the top left (2027) | <img src="images/status/known-issue.svg" width="16" alt="">&nbsp;Known issue | cosmetic, no effect on work |
| Native Wayland | <img src="images/status/broken.svg" width="16" alt="">&nbsp;Not working | Does not work yet: Inventor runs through XWayland (retested 2026-11-07: WebView2 pages, dialogs and typing values still broken) |


## Add-ons for Inventor

Autodesk products that work inside Inventor. Each goes into the Inventor
prefix of the same year, next to Inventor.

| Add-on | Status | Notes |
|---|---|---|
| Inventor Nastran | <img src="images/status/testing.svg" width="16" alt="">&nbsp;Testing | works with Inventor 2027.2 and Nastran 2027 on winum-11.22-3 (mesh, solve and results, no 0x80040154 dialog) when Nastran is installed by hand into the Inventor prefix (`scripts/install-from-image.py` with its Create Installer image); the installer path for add-ons comes later. Inside a Wine virtual desktop (`INV_VDESKTOP`) the dialog remains |
| Vault Basic client | <img src="images/status/planned.svg" width="16" alt="">&nbsp;Planned | contribution in review ([#8](https://github.com/Harvi654/Autodesk-Inventor-for-Linux/pull/8)); moves onto the new installer |
| Tolerance Analysis | <img src="images/status/planned.svg" width="16" alt="">&nbsp;Planned | |
