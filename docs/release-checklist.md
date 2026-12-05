# Release checklist (Inventor)

What is checked before the maintainer creates a signed tag `v*`
(shared-installer-plan.md, "Safety net"). Fixes on `main` reach users only
through a tag (`get.sh` and `update-project.sh` take the newest verified
`v*` tag), so a release is the moment they meet real prefixes.

Each run records the date, the commit, the Wine release and **Inventor's
graphics driver** (Application Options > Hardware: DirectX 11 or 12,
Quality or Performance); two runs are compared only with the same driver.
Commands for the maintainer use `export` lines; output is shared filtered,
never whole logs.

## 1. Repository

- [ ] CI green on `main` (tests, Nix check).
- [ ] Locally: `bash -n scripts/*.sh scripts/lib/*.sh`,
      `python3 -m py_compile scripts/*.py scripts/lib/*.py tools/*.py`,
      `python3 -m unittest discover -s tests`.
- [ ] Golden plans against the images they were made from
      (`tests/golden/README.md`): every difference explained, the saved
      plan updated in the same pull request as the change that caused it.
- [ ] New migrations listed in `scripts/lib/migrations/SHA256SUMS`, none of
      the old ones edited (`tests/test_migrations.py`).
- [ ] New downloads named in their pull request ("new download: ...") and
      pinned with SHA-256; the Nix side noted for the next batch.
- [ ] Release notes `docs/releases/vX.Y.Z.md`, started from
      `docs/releases/next.md` (which is then emptied); one line per
      paragraph or list item (GitHub shows line breaks); the "Checked"
      section filled from this list.
- [ ] README status table and `docs/compatibility.md` where something
      changed.

## 2. Fresh install (maintainer's machine)

Into a new prefix on a disk with room (~20 GB), from the newest full
image (Create Installer, with its update in `WF5/`), with `main` checked
out:

```bash
export INV_YEAR=2027
```
```bash
cd ~/inventor-on-linux && bash scripts/install.sh --prefix /mnt/nvme/inv-release-fresh --skip-packages --no-desktop ~/nvme/images/inventor-2027.2 2>&1 | grep -E '^\[[0-9]/8\]|^\[ *[0-9]+/13\]|update in the image|terms|language:|OK \(|FAILED|manifest allows|Stopped at|Prefix ready|Inventor is installed'
```

- [ ] The terms question shows, also through the `grep`; `yes` is recorded.
- [ ] `update in the image: <folder>/Inventor_..._Update.exe` (the folder's name changes); `language: ... (from the download)`.
- [ ] No `FAILED` other than steps the manifest allows; steps numbered
      `[1/13]`, `[2/13]`, ... once each.
- [ ] Launch (`export INV_PREFIX=...`, `scripts/launch-inventor.sh`):
      "Licensing Service answering after X s" with X a few seconds; About
      shows the expected build; sign-in; a part saved, Inventor closed and
      the part reopened; graphics driver recorded.

## 3. Upgrade of a copy of the previous release's prefix

The case that would have caught 0010 before v0.4.0. Keep one prefix
installed with the previous tag as a fixture (e.g.
`/mnt/nvme/fixtures/inv2027-v0.4.3`, made once with
`git checkout v0.4.3` and a fresh install, never started with newer code
afterwards). Work on a copy, same filesystem so the copy is instant:

```bash
cp -a --reflink=always -- /mnt/nvme/fixtures/inv2027-v0.4.3 /mnt/nvme/inv-release-upgrade
```
```bash
export INV_PREFIX=/mnt/nvme/inv-release-upgrade
```
```bash
cd ~/inventor-on-linux && bash scripts/migrate-prefix.sh --dry-run && bash scripts/launch-inventor.sh 2>&1 | grep -E 'migration|Licensing|ERROR|\[[0-9]/4\]'
```

- [ ] The dry run lists the new migrations and changes nothing (no new
      files under `.inventor-on-linux/`).
- [ ] The launcher applies them once, without errors; a second start
      applies nothing.
- [ ] Inventor starts; an existing part opens; save and reopen.
- [ ] `install.sh` on the copy with the same image: every step
      "already done", nothing installed twice.

## 4. Old prefix without .NET Framework 4.8

A fixture made before the .NET 4.8 step (v0.3.x), kept as it is; on a copy:

- [ ] The launcher's migrations run without errors and the .NET notice
      points to "Installing again" in the README, as designed.

## 5. Interrupted install

- [ ] A fresh install stopped with Ctrl+C in step 5/8 continues when the
      same command is run again (no "not made by this installer").

## 5b. AutoCAD (beta since v0.5.0)

Shared code changes reach AutoCAD too ("One core, many products", rule 3).
From the AutoCAD Create Installer, into a new prefix:

```bash
python3 tools/golden-plan.py ~/nvme/images/Create_Installer_ACD_2027_1_1_English_WIN64/image --check tests/golden/autocad-2027-full.txt
```
```bash
cd ~/inventor-on-linux && bash scripts/install.sh --prefix /mnt/nvme/acad-release-fresh --media-dir ~/nvme/images --skip-packages --no-desktop ~/Downloads/Create_Installer_ACD_2027_1_1_English_WIN64.exe 2>&1 | grep -E '^\[[0-9]/8\]|^\[ *[0-9]+/10\]|beta|update in the image|language:|FAILED|ERROR|is installed'
```

- [ ] The golden plan is unchanged (or every difference explained).
- [ ] "AutoCAD is in beta here"; the `Q1S/` update found; no `FAILED`;
      `[1/10]`-`[10/10]` once each (0015).
- [ ] Start (`export INV_PREFIX=...`,
      `scripts/launch.sh --product autocad --year 2027`): About shows the
      expected release, sign-in, a new drawing saved, AutoCAD closed and
      the drawing reopened; the prefix is shut down after closing.
- [ ] When there is no time for this run, "Checked" says it was deferred,
      and the AutoCAD golden plan must then be unchanged.

## 6. After the tag (maintainer)

- [ ] `git tag -s vX.Y.Z`, `git push origin vX.Y.Z`,
      `gh release create vX.Y.Z --verify-tag --notes-file docs/releases/vX.Y.Z.md`.
- [ ] In a clean `HOME`: `get.sh` checks out `vX.Y.Z` and verifies its
      signature.
- [ ] From a checkout of the previous tag: `scripts/update-project.sh`
      moves to `vX.Y.Z`.
- [ ] The release page renders (links, line breaks).

## Fixtures

| Fixture | Made with | Used in |
|---|---|---|
| Full image `inventor-2027.2` (2027.0 + `WF5/` 2027.2 update) | Create Installer, Windows, 2026-12-03; identical to the one made under Wine | 2, golden plan `inventor-2027-full.txt` |
| Update bundle 2027.2 | Autodesk account download | golden plan `inventor-2027.2.txt` |
| Prefix of the previous release | the previous tag, fresh install | 3 |
| Prefix without .NET 4.8 | v0.3.x | 4 |
| AutoCAD image `Create_Installer_ACD_2027_1_1_English_WIN64` (2027 + `Q1S/` 2027.1.1 update) | Create Installer under Wine, 2026-12-05 | 5b, golden plan `autocad-2027-full.txt` |
