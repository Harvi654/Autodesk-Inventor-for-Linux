# Golden installer plans

Generate the Inventor 2027.2 plan from the unpacked 2027.2 update bundle.
The report lists package names, versions, the effective MSI `INSTALLDIR`
when passed, and the skipped entries with their reasons. The planner uses
fresh-prefix defaults.
It reads the image's manifests without running Wine.

```bash
export INV_IMAGE="/path/to/unpacked/Inventor_2027.2_Update"
python3 tools/golden-plan.py "$INV_IMAGE" > tests/golden/inventor-2027.2.txt
```

Before release, run the comparison against the same image and language.
The command exits with status 1 when the plan differs and prints a unified
diff. Explain each deliberate change before updating the saved plan.

```bash
export INV_IMAGE="/path/to/unpacked/Inventor_2027.2_Update"
python3 tools/golden-plan.py "$INV_IMAGE" --check tests/golden/inventor-2027.2.txt
```
