# Script review: findings to work through (2026-12-04)

Status: **findings, not decisions.** An outside static review of the
installer scripts (ChatGPT, without project context) was checked claim by
claim against `main` at `a37dca5` (2026-12-04). This page keeps what holds,
with the place in the code and a proposed fix, so the items can be done one
by one later. It is separate from
[shared-installer-plan.md](shared-installer-plan.md),
[prefix-migrations.md](prefix-migrations.md) and
[review-2026-11-29.md](review-2026-11-29.md) and changes none of them.

Line numbers are those of `a37dca5`; search for the quoted code if they
have moved. Each fix gets a test (fake prefixes and images in a temporary
`HOME`, `tests/shell_fixture.py`), and a change to what a prefix gets is a
new migration as always.

Order: items 1-5 first (reliability), then 6-9.

---

## To do

### 1. Two base images of the same release: the last one wins silently

`scripts/install.sh`, from line 224 (`PRODUCT="" UPDATES=() EXES=()`):
every argument or download group that is a product image does
`PRODUCT="$img"` (lines 230 and 252). Two base images of the same year
(two downloads, or a download and its unpacked folder) leave only one, and
for downloads the order comes from an associative array (`DLGROUPS`), so
which one is effectively random. Several *years* are already refused
(line 101); the same year is not.

Fix: when `PRODUCT` is already set and the new image is a different one,
stop - "two Inventor <year> install images given: <a>, <b> - give one".
The same image twice (download and its own unpacked folder) is not an
error; compare by real path or by the image's identity, as
`image_updates_to_add` already does for updates.

Test: two fake product images of one year -> error naming both; the same
image twice -> installs once.

### 2. `--dry-run` of the migrations writes the state file

`scripts/lib/migrations.sh`, `run_migrations` (from line 227): before the
loop that prints "would run ...", it calls `mig_adopt` and
`mig_state_set schema 1` (around lines 246-247). A dry run on a prefix
installed before migrations therefore records `0001-base-setup` as adopted
and writes `schema`.

Fix: with `--dry-run`, do no writes at all - only report what adoption and
which migrations would happen.

Test: dry run on a fake prefix without a state file -> no state file and no
`.inventor-on-linux/` contents afterwards; output lists adoption and the
migrations.

### 3. Two migration runs at the same time

`mig_state_set` (line 42) takes a `flock` only for the write of the state
file. `run_migrations` itself is not locked: `mig_prefix_busy` (line 90)
refuses while Inventor runs in the prefix, but two runs of the migrations
(the launcher's automatic one and `migrate-prefix.sh` by hand, or two
launchers) can overlap, both applying and backing up the same migration.

Fix: one lock for the whole run, e.g.
`<prefix>/.inventor-on-linux/migrations.lock` with `flock -n`; if it is
held: "migrations are already running for this prefix - wait for them or
close the other window", exit non-zero. The launcher then waits briefly or
starts without migrating, as it does when a migration is deferred.

Test: hold the lock from the test, run migrations -> refused with that
message; state unchanged.

### 4. A deferred migration whose backup cannot be restored

`scripts/lib/migrations.sh` around line 206: when a migration returns
`MIG_DEFER`, the prefix is restored from its backup with
`mig_restore "$id" >/dev/null || true`, and the migration is recorded as
deferred either way. If the restore fails, the prefix may be left half
changed while the state says "put off, nothing changed".

Fix: if the restore fails, treat it as a failed migration (error, the
backup's location in the message, not recorded as deferred), the same path
as a migration that fails outright.

Test: a fake migration that changes a file and returns `MIG_DEFER`, with
`mig_restore` made to fail -> non-zero exit, not recorded as deferred,
message names the backup.

Related wording: rollback restores **what the migration backed up**, not
the whole prefix. Check that docs and messages do not promise more
(`prefix-migrations.md`, `migrate-prefix.sh --help`).

### 5. `get.sh` runs the update script of whatever is in the folder

`get.sh`, from line 44: if `$DIR/.git` exists (default
`~/inventor-on-linux`, or `INV_DIR`), it runs
`bash "$DIR/scripts/update-project.sh"` without checking that the checkout
is this project. A different repository in that folder would have its own
script run.

Fix: before running anything from `$DIR`, compare
`git -C "$DIR" config --get remote.origin.url` with `REPO_URL` (ignore case
and a trailing `.git`; accept the old URL forms the project used). On a
mismatch: "$DIR is a git checkout of <url>, not of this project - move it
away or set INV_DIR", exit.

Test: fake checkout with another origin -> refused, its script not run.

### 6. Manifest file lookup: first match of several

`scripts/lib/odis.py`, `find()` (line 237): when the file is not at the
manifest-relative path, it is looked up by name in the index and the first
candidate whose path ends with the relative path is returned. With several
`{GUID}` metadata copies (an image with updates inside, Create Installer),
the same relative path can exist more than once with different content.

Fix: collect all matches. One -> use it. Several with identical content
(size + SHA-256) -> any. Several that differ -> an error naming them,
unless a rule is measured and written down (e.g. prefer the copy under the
manifest's own `{GUID}`). The golden plans show whether a real image hits
this.

Test: fake image with the same relative path under two GUIDs, different
content -> error; same content -> resolves.

### 7. Paths built from manifests are not kept inside their root

`scripts/install-from-image.py`, `unix()` (line 397), and
`scripts/lib/odis.py`, `find()` (line 241): Windows paths from a manifest
are joined to the prefix's `drive_c` or to the image root without checking
the result stays inside it, so `..` in a manifest path leads outside.

Risk is low - a tampered image could run its own `.exe` anyway - but the
check costs little and also catches mistakes in manifest handling.

Fix: after joining, `os.path.realpath` both, and refuse with
`os.path.commonpath([root, p]) != root` ("manifest path leaves the
prefix/image: ...").

Test: a manifest path with `..\..\` -> refused; normal paths unchanged
(golden plans stay identical).

### 8. GPU detection needs `lspci`, which is not a dependency

`scripts/phase0-setup.sh`, lines 55 and 85: the GPU and the NVIDIA checks
read `lspci`; `pciutils` is not in the package lists, and without it the
detection finds nothing, silently (`2>/dev/null`), so the Vulkan driver
hints are missing.

Fix: add `pciutils` to the packages of all three families, or read the
vendor IDs from `/sys/class/drm/card*/device/vendor` (0x10de NVIDIA,
0x1002 AMD, 0x8086 Intel), which needs nothing installed. Say so when
neither works.

### 9. `--prefix` without a value

`scripts/install.sh` line 56: `--prefix) PREFIX="$2"` - with `set -u`, a
missing value ends with `$2: unbound variable`.

Fix: `[ $# -ge 2 ] || die "--prefix needs a folder"`; the same check for
any other option that takes a value.

---

## Checked and not needing work

- *"get.sh does not verify the tag on the first install"* - outdated:
  `get.sh` checks out only the newest `v*` tag that verifies against the
  pinned signing key (lines 55-69), and refuses if none does.
- *Checksum fallback to the release's own `.sha256`* - removed;
  `get-wine.sh` refuses it on purpose (comment at line 72).
- *`|| true` hides errors in `install.sh`* - three uses (lines 80, 86,
  195), each where "nothing found" is a normal outcome.
- *`win_split()` does not follow Windows command-line escaping* - on
  purpose and documented in its docstring: `msiexec` and the Autodesk
  setup programs parse their own command lines, and keeping backslashes is
  what makes `"C:\Dir\"` work. Only `\"` inside a manifest value is not
  handled; change it only if a real manifest needs it.
- *`eval` in `common.sh`* - line 36 evaluates `declare -px` output (bash's
  own quoting), line 694 the output of `profile.py`, which quotes every
  value with `shlex.quote` (`scripts/lib/profile.py` line 88).
- *A rollback does not restore the whole prefix* - by design (only what the
  migration backed up); see the wording note under item 4.

## Low priority, already planned or a choice

- `common.sh` is about 985 lines with many globals: the plan to move the
  logic to Python gradually and the product profiles as data
  (`dea3d6c`, `53dfc94`) address it.
- `config.env` is read with `source`: it is the user's own file in their
  own home; it stays.
- `--noconfirm` / `-y` when installing git or the system packages: the user
  started the installer and gets the sudo prompt; listing the packages
  before installing would still be friendlier
  (see also review-2026-11-29, item 2.3).
- `get-wine.sh` accepts an existing winum by the presence of `bin/wine`
  (line 51): the archive is unpacked into a temporary folder and moved in
  whole, so a half install is unlikely; a `--verify` that re-checks the
  installed tree would be a nicety.
