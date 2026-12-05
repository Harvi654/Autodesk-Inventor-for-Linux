#!/usr/bin/env python3
"""Product profiles: what the shared installer core does for each product.

A profile is scripts/profiles/<product>.json (schema 1). The shell asks
this module for values; it never parses JSON itself:

    profile.py shell PRODUCT     PROFILE_*=... lines, quoted for eval
    profile.py install-shell PRODUCT
                                 the install block as the shell variables
                                 common.sh uses (INV_PREFIX_STEM, ...)
    profile.py check             validates every profile (tests, CI)

Schema 1:
    schema          1
    product         the file's name without .json
    name            shown to people
    status          optional: "supported" (default), "beta" (installed and
                    started for everyone, with a note), "experimental" (only
                    with INV_EXPERIMENTAL_PRODUCTS=1)
    graphics.dxvk           true: DXVK's d3d8-11 and dxgi (INV_DXVK chooses
                            pinned/system/none); false: Wine's own Direct3D
    graphics.vkd3d_proton   true: vkd3d-proton's d3d12 (INV_VKD3D); false:
                            Wine's own d3d12 (needs DXVK's dxgi when true)
    graphics.d3dcompiler_47 "native" (the product brings the DLL) or
                            "native,builtin" (it may not: Wine's own is the
                            fallback)
    create_installer  optional: which Autodesk Create Installer downloads
                    belong to this product, by the code after
                    "Create_Installer_" (maintainer's list, 2026-12-05):
        product     {CODE: app} - the product itself; app = its
                    manifest/app.<app>.xml
        add_ons     {CODE: {"app": ..., "name": ...}} - companion products
                    of the same release installed into this product's
                    prefix (AGENTS.md: Vault, Nastran, Tolerance Analysis)
    install         optional: where the installer finds and puts the
                    product (read by the installer from its next step on;
                    shared-installer-plan.md, "Work items", AutoCAD):
        prefix      the default prefix's name without the release:
                    ~/.<prefix><release> (e.g. wine-inventor)
        app         the image's application, manifest/app.<app>.xml;
                    "{lang}" stands for the install language (AutoCAD:
                    acad.{lang} -> app.acad.en-US.xml)
        update      file name pattern (shell glob, case ignored) of an
                    update the image carries in a folder at its top; the
                    folder's name changes from build to build (WF5/, Q1S/,
                    1A2/), so only the file is named
        exe         the main program under drive_c, "{year}" for the
                    release; tells an installed release in a prefix
    notes           free text, why (not read by the scripts)

Standard library only (shared-installer-plan.md, "Python and product
profiles")."""
import json
import os
import re
import shlex
import sys

SCHEMA = 1
HERE = os.path.dirname(os.path.abspath(__file__))
PROFILES = os.environ.get("INV_PROFILES_DIR") or os.path.join(os.path.dirname(HERE), "profiles")
D3DCOMPILER = ("native", "native,builtin")
STATUSES = ("supported", "beta", "experimental")


class ProfileError(Exception):
    pass


def path_of(product):
    if not re.fullmatch(r"[a-z][a-z0-9-]*", product or ""):
        raise ProfileError("not a product name: %r" % product)
    return os.path.join(PROFILES, product + ".json")


def validate(product, data):
    def need(cond, what):
        if not cond:
            raise ProfileError("%s: %s" % (path_of(product), what))
    need(isinstance(data, dict), "not a JSON object")
    need(data.get("schema") == SCHEMA, "schema must be %d" % SCHEMA)
    need(data.get("product") == product, "product must be %r (the file name)" % product)
    need(isinstance(data.get("name"), str) and data["name"], "name missing")
    need(data.get("status", "supported") in STATUSES, "status: one of %s" % ", ".join(STATUSES))
    g = data.get("graphics")
    need(isinstance(g, dict), "graphics missing")
    need(set(g) == {"dxvk", "vkd3d_proton", "d3dcompiler_47"},
         "graphics needs exactly dxvk, vkd3d_proton, d3dcompiler_47")
    need(isinstance(g["dxvk"], bool) and isinstance(g["vkd3d_proton"], bool), "dxvk, vkd3d_proton: true or false")
    need(g["dxvk"] or not g["vkd3d_proton"], "vkd3d_proton needs dxvk (it uses DXVK's dxgi)")
    need(g["d3dcompiler_47"] in D3DCOMPILER, "d3dcompiler_47: one of %s" % ", ".join(D3DCOMPILER))
    ci = data.get("create_installer", {})
    need(isinstance(ci, dict) and set(ci) <= {"product", "add_ons"}, "create_installer: product, add_ons")
    code = re.compile(r"[A-Z0-9]+")
    for c, app in ci.get("product", {}).items():
        need(code.fullmatch(c) and isinstance(app, str) and app, "create_installer.product: CODE -> app")
    for c, a in ci.get("add_ons", {}).items():
        need(code.fullmatch(c) and isinstance(a, dict) and set(a) == {"app", "name"}
             and all(isinstance(v, str) and v for v in a.values()),
             "create_installer.add_ons: CODE -> {app, name}")
    inst = data.get("install", {})
    need(isinstance(inst, dict) and set(inst) <= {"prefix", "app", "update", "exe"},
         "install: prefix, app, update, exe")
    for k, v in inst.items():
        need(isinstance(v, str) and v, "install.%s: a non-empty string" % k)
    if "prefix" in inst:
        need(re.fullmatch(r"[a-z][a-z0-9.-]*", inst["prefix"]), "install.prefix: a plain folder name, e.g. wine-inventor")
    if "exe" in inst:
        need("{year}" in inst["exe"] and not inst["exe"].startswith("/") and ".." not in inst["exe"].split("/"),
             "install.exe: a path under drive_c with {year}")
    if "update" in inst:
        need("/" not in inst["update"], "install.update: a file name pattern, no folder")
    unknown = set(data) - {"schema", "product", "name", "status", "graphics", "create_installer", "install", "notes"}
    need(not unknown, "unknown keys: %s" % ", ".join(sorted(unknown)))
    return data


def load(product):
    path = path_of(product)
    try:
        with open(path) as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ProfileError("no profile for %r (%s)" % (product, path))
    except ValueError as e:
        raise ProfileError("%s: %s" % (path, e))
    return validate(product, data)


def shell(data):
    g = data["graphics"]
    values = [
        ("PROFILE_PRODUCT", data["product"]),
        ("PROFILE_NAME", data["name"]),
        ("PROFILE_DXVK", "1" if g["dxvk"] else "0"),
        ("PROFILE_VKD3D", "1" if g["vkd3d_proton"] else "0"),
        ("PROFILE_D3DCOMPILER", g["d3dcompiler_47"]),
    ]
    return "".join("%s=%s\n" % (k, shlex.quote(v)) for k, v in values)


def image_app(data, lang="en-US"):
    """The image's application for LANG: install.app with {lang} filled in."""
    return data["install"]["app"].replace("{lang}", lang)


def app_matches(pattern, app):
    """install.app ("acad.{lang}") against an image's application name
    ("acad.en-US"), case ignored."""
    rx = re.escape(pattern).replace(re.escape("{lang}"), r"[A-Za-z]{2,3}-[A-Za-z]{2,4}")
    return re.fullmatch(rx, app, re.I) is not None


def install_shell(data):
    """common.sh's per-product values (Inventor's are also written in
    common.sh itself; tests compare the two)."""
    i = data["install"]
    values = [
        ("INV_PRODUCT_NAME", data["name"]),
        ("INV_PRODUCT_STATUS", data.get("status", "supported")),
        ("INV_PREFIX_STEM", i["prefix"]),
        ("INV_PRODUCT_EXE", i["exe"]),
        ("INV_UPDATE_GLOB", i["update"]),
        ("INV_IMAGE_APP", i["app"]),
    ]
    return "".join("%s=%s\n" % (k, shlex.quote(v)) for k, v in values)


def exe_path(data, year):
    """The main program of release YEAR, relative to the prefix's drive_c."""
    return data["install"]["exe"].replace("{year}", str(year))


def create_installer_codes():
    """{CODE: (product, app, role, name)} over all profiles; role is
    "product" or "add_on"."""
    out = {}
    for p in products():
        data = load(p)
        ci = data.get("create_installer", {})
        for c, app in ci.get("product", {}).items():
            out[c] = (p, app, "product", data["name"])
        for c, a in ci.get("add_ons", {}).items():
            out[c] = (p, a["app"], "add_on", a["name"])
    return out


def products():
    return sorted(f[:-5] for f in os.listdir(PROFILES) if f.endswith(".json"))


def main(argv):
    try:
        if len(argv) == 3 and argv[1] == "shell":
            sys.stdout.write(shell(load(argv[2])))
        elif len(argv) == 3 and argv[1] == "install-shell":
            data = load(argv[2])
            if "install" not in data:
                raise ProfileError("%s has no install block" % argv[2])
            sys.stdout.write(install_shell(data))
        elif len(argv) == 2 and argv[1] == "check":
            for p in products():
                load(p)
                print("ok %s" % p)
        else:
            sys.stderr.write("usage: profile.py shell PRODUCT | install-shell PRODUCT | check\n")
            return 2
    except ProfileError as e:
        sys.stderr.write("profile: %s\n" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
