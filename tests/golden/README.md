# Golden installer plans

The reports list package names, versions, the effective MSI `INSTALLDIR`
when passed, and the skipped entries with their reasons. The planner uses
fresh-prefix defaults and reads the image's manifests without running Wine.

Generate the full Inventor 2027 product plan from the unpacked Create
Installer image. Point to the directory containing `manifest/app.inventor.xml`.
The full-image reference covers Inventor 2027.0 build 192. The bundled
2027.2 update has a separate reference.

```bash
export INV_PRODUCT_IMAGE="/path/to/unpacked/Inventor-2027"
python3 tools/golden-plan.py "$INV_PRODUCT_IMAGE" > tests/golden/inventor-2027-full.txt
```

Generate the Inventor 2027.2 update plan separately from the unpacked update
bundle.

```bash
export INV_UPDATE_IMAGE="/path/to/unpacked/Inventor_2027.2_Update"
python3 tools/golden-plan.py "$INV_UPDATE_IMAGE" > tests/golden/inventor-2027.2.txt
```

Before release, run each comparison against the same source and language
used to generate its reference. The command exits with status 1 when the
plan differs and prints a unified diff. Explain each deliberate change
before updating the saved plan.

```bash
export INV_PRODUCT_IMAGE="/path/to/unpacked/Inventor-2027"
export INV_UPDATE_IMAGE="/path/to/unpacked/Inventor_2027.2_Update"
python3 tools/golden-plan.py "$INV_PRODUCT_IMAGE" --check tests/golden/inventor-2027-full.txt
python3 tools/golden-plan.py "$INV_UPDATE_IMAGE" --check tests/golden/inventor-2027.2.txt
```

## AutoCAD 2027 (beta, since v0.5.0)

From the image AutoCAD's Create Installer builds
(`Create_Installer_ACD_2027_1_1_English_WIN64.exe`, the base 2027 release
26.0.60.0 with its 2027.1.1 update in `Q1S/`), made by the maintainer on
2026-12-05 under winum-11.23-1:

```bash
export ACAD_IMAGE="$HOME/nvme/images/Create_Installer_ACD_2027_1_1_English_WIN64/image"
python3 tools/golden-plan.py "$ACAD_IMAGE" > tests/golden/autocad-2027-full.txt
python3 tools/golden-plan.py "$ACAD_IMAGE" --check tests/golden/autocad-2027-full.txt
```

The update (`Q1S/AutoCAD_2027.1.1_Update.exe`) has no saved plan yet.
