# One core, many products: proposal (2026-12-05)

Status: **proposal for review**, not a decision. Written from an outside
review after the decision "One Setup and one launcher for every product"
(2026-12-05, [shared-installer-plan.md](shared-installer-plan.md)). It
does not change that plan; it proposes how the decision stays maintainable
once AutoCAD, and later Revit, are installed by this repository. The
assistant working on the installer is asked to read it, say what it
agrees with, and take the agreed parts into the plan.

State at writing: `main` at `0de7699`. Product profiles exist
(`scripts/profiles/{inventor,autocad,revit}.json`); `scripts/lib/target.py`
decides the product of a download and of a prefix, and the installer
writes `<prefix>/.inventor-on-linux/product` (`5a8b490`). Migrations have
`MIG_DESC`, `MIG_BACKUP` and `MIG_OPTIONAL`, no product field. There is no
`scripts/products/` yet.

## Which repository holds what

| | This repository (the core) | AutoCAD repository (Revit alike) |
|---|---|---|
| Installer, launcher, Setup, migrations | yes, for every product | no |
| The product's profile (`scripts/profiles/autocad.json`) | yes | no |
| Steps and migrations only the product needs | yes (see rule 2) | no |
| Findings, measurements, status, docs, research tools | no | yes |
| Releases | yes, one version for every product | none; docs only |

A user of AutoCAD gets the core only (`get.sh`) and runs
`install.sh Create_Installer_ACD_...exe` (or the Setup window); the product
comes from the Create Installer's code through the profile. The AutoCAD
repository is the product's home page: status, known issues, findings,
and a link to the installation. No copies of scripts, no submodule, no
separate Setup repository.

Where issues go: installation, launcher and Setup problems of every
product to this repository, labelled `product: autocad` (`product: revit`,
...); how AutoCAD behaves under Wine (drawing, commands, add-ins) to the
AutoCAD repository. Both READMEs say so in one sentence.

## Three rules that keep it maintainable

### 1. Every migration names its products

A new header field, e.g. `MIG_PRODUCTS="all"`, `"inventor"` or
`"autocad"` (space-separated for several). One numbering for every
product stays, `SHA256SUMS` stays one file, and `run_migrations` runs a
migration only when the prefix's product (the `product` record) is in its
list. Adoption of an old prefix records as done only what applies to its
product.

- Existing migrations get the field in one change - a new field, not an
  edit of what the migration does; `SHA256SUMS` is regenerated in the
  same commit, and its rule ("never an edit of an old one") should say
  that metadata fields are the exception, or the field is read from a
  side list (`scripts/lib/migrations/PRODUCTS`) so the files stay
  untouched. The second keeps the rule as it is; the first is simpler to
  read. Decide one.
- A test in `tests/test_migrations.py`: every migration has a product
  list, every product in it has a profile, and a migration for another
  product is skipped in a fake prefix of each product.

### 2. Shared code does not name products

What differs between products is a value in the profile, or a script in
`scripts/products/<product>/` (setup steps that cannot be expressed as
data: Inventor's add-in switches and Vault, AutoCAD's own steps). Code in
`scripts/lib/` and the entry scripts asks the profile instead of testing
`INV_PRODUCT` against a name.

`scripts/lib/` mentions "inventor" in about 150 lines today, mostly
messages, paths and variable names that predate the profiles. So the test
is a ratchet, not a ban: it counts product names in `scripts/lib/` outside
an allow-list of files and fails when the count goes **up**. New code
follows the rule; old code moves when it is touched.

### 3. A core release checks every product

The same rule as winum's L4 for a shared DLL: when a release changes
shared code, its checklist ([release-checklist.md](../release-checklist.md))
also runs a fresh AutoCAD install from its Create Installer and the
AutoCAD golden plan. When there is no time for the AutoCAD run, it is
recorded as deferred in the release notes' "Checked", and the change must
not alter what AutoCAD's install does (its golden plan unchanged).

## Order of work to an AutoCAD beta

1. `MIG_PRODUCTS` (or the side list) with its test. Small, and every later
   AutoCAD migration needs it.
2. The installer takes release, prefix and image values from the profile
   (the second part of `5a8b490`'s step 3), `--product` to override what
   `target.py` decides.
3. `launch.sh --product`, `launch-inventor.sh` as its wrapper (step 1 of
   "One Setup and one launcher").
4. AutoCAD's own steps from the AutoCAD repository (e.g.
   `fix-acadprivate.sh`, if new installs still need any of them) into
   AutoCAD migrations or `scripts/products/autocad/`; the originals in the
   AutoCAD repository move to its `docs/archive/`.
5. A golden plan for `Create_Installer_ACD_2027_1_1_English_WIN64.exe`,
   and an AutoCAD section in the release checklist.
6. AutoCAD repository README: install through the core, a works / partly /
   does not work table, known limits.
7. A core release that says it installs AutoCAD (e.g. v0.5.0, "AutoCAD
   beta"); then the AutoCAD repository can become public.

Steps 4 and 5 of "One Setup and one launcher" (winum's own folder under
`~/.local/share/winum/`, `~/.config/winum/`, logs per product) can wait
until something needs them: they move paths in every installation and
give users nothing new.

## Later, not now

The repository name `Autodesk-Inventor-for-Linux` and the checkout
`~/inventor-on-linux` will read oddly to AutoCAD users. Renaming the
existing repository is not a new repository (GitHub redirects the old
URLs, `get.sh` and `update-project.sh` keep working if they accept both
URLs); it can be decided once AutoCAD is stable.
