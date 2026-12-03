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
