#!/usr/bin/env python3
"""Print or check an Autodesk image's package plan using fresh-prefix defaults."""

import argparse
import difflib
import importlib.util
import re
import shlex
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


INSTALLER = Path(__file__).resolve().parents[1] / "scripts" / "install-from-image.py"
spec = importlib.util.spec_from_file_location("install_from_image", INSTALLER)
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)
odis = installer.odis


class PlanInstaller(installer.Installer):
    """Use the ordinary MSI dry run and keep only its argv."""

    def log(self, message):
        pass

    def run(self, argv, logname, timeout=None, show=None):
        self.command = shlex.split(show) if show else argv
        return 0

    def install_dir(self, step):
        self.command = []
        self.do_msi(step, "golden.log")
        dirs = [arg.split("=", 1)[1] for arg in self.command[8:] if arg.upper().startswith("INSTALLDIR=")]
        return dirs[-1] if dirs else ""


class PlanError(ValueError):
    """A validation error whose message is safe to show."""


def safe_field(value, *, install_dir=False):
    """Keep local paths, private files and record delimiters out of shareable plans."""
    if not value:
        return ""
    if not value.isprintable() or value.lower().endswith(".info"):
        raise PlanError("the plan contains a private or invalid field")
    if install_dir:
        if (not re.fullmatch(r"[Cc]:\\[^:/]*", value) or
                re.search(r"(?i)\\(?:users|documents and settings|home)(?:\\(?!public(?:\\|$))|$)", value) or
                ".." in value.split("\\")):
            raise PlanError("the plan contains a nonportable INSTALLDIR")
    elif any(c in value for c in "/\\:"):
        raise PlanError("the plan contains a path in a package field")
    return value


def plan_text(root, lang):
    img = odis.Image(root)
    kind = odis.image_kind(root)
    with tempfile.TemporaryDirectory(prefix="odis-plan-") as prefix:
        args = argparse.Namespace(image=root, prefix=prefix, lang=lang, dry_run=True,
                                  app=None, no_app=[], no_content=False)
        inst = PlanInstaller(args)
        inst.load_setup_properties(root)
        skipped_apps = []
        if kind == "update":
            steps, skipped, missing = odis.plan_bundle(img, odis.bundle_manifest(root), lang)
        else:
            apps, skipped_apps = inst.choose_apps(img)
            inst.load_setup_ui_settings(img, apps)
            steps, skipped, missing = odis.plan(img, apps, lang)
        if missing or not steps:
            raise PlanError("the image plan has missing manifests or no installable packages")
        lines = []
        for step in steps:
            install_dir = inst.install_dir(step) if step["type"] == "MSI" else ""
            lines.append("\t".join(("package", safe_field(step["name"]), safe_field(step["version"]),
                                    safe_field(install_dir, install_dir=True))))
    for kind, entries in (("skip-app", skipped_apps), ("skip", skipped)):
        for name, why in entries:
            if why.startswith("optional in "):
                why = "optional in " + Path(why.removeprefix("optional in ")).stem.removeprefix("app.")
            lines.append("\t".join((kind, safe_field(name), safe_field(why))))
    return "\n".join(lines) + "\n"


def read_baseline(path):
    baseline = path.read_text(encoding="utf-8")
    if not baseline:
        raise PlanError("the golden plan is empty")
    for line in baseline.splitlines():
        fields = line.split("\t")
        if fields[0] == "package" and len(fields) == 4:
            safe_field(fields[1])
            safe_field(fields[2])
            safe_field(fields[3], install_dir=True)
        elif fields[0] in ("skip-app", "skip") and len(fields) == 3:
            safe_field(fields[1])
            safe_field(fields[2])
        else:
            raise PlanError("the golden plan contains an invalid row")
    return baseline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="unpacked product image or update bundle")
    parser.add_argument("--lang", help="installation language when the image offers several")
    parser.add_argument("--check", type=Path, metavar="GOLDEN", help="compare against a saved plan")
    args = parser.parse_args()
    try:
        root = odis.find_image(args.image)
        if root is None:
            raise PlanError("no unpacked product image or update bundle found")
        languages = odis.image_languages(root)
        lang = args.lang or odis.choose_language(languages) or ("en-US" if "en-US" in languages else None)
        if lang is None or (languages and lang not in languages):
            raise PlanError("specify an installation language available in the image with --lang")
        current = plan_text(root, lang)
        baseline = read_baseline(args.check) if args.check else None
    except PlanError as exc:
        parser.error(str(exc))
    except (OSError, ET.ParseError, ValueError, SystemExit):
        parser.error("could not read the image manifests or golden plan")
    if baseline is None:
        sys.stdout.write(current)
        return 0
    if baseline != current:
        changes = difflib.unified_diff(baseline.splitlines(keepends=True),
                                       current.splitlines(keepends=True),
                                       fromfile="golden", tofile="current")
        for line in changes:
            sys.stdout.write(line)
            if not line.endswith("\n"):
                sys.stdout.write("\n\\ No newline at end of file\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
