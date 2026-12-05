#!/usr/bin/env python3
"""What an installation run is for, and whether its prefix may take it
(shared-installer-plan.md, "Work items" 3, step 3: the first piece of the
installer's decisions moved from Bash to Python).

One program per Wine prefix (AGENTS.md). The product of a download comes
from the product profiles (scripts/profiles/*.json): a Create Installer by
the code in its name, an unpacked image by its manifest/app.<app>.xml,
Inventor's Browser download by its file names. The products in a prefix
come from the record this installer writes
(<prefix>/.inventor-on-linux/product) and from each profile's main
program (install.exe), so a prefix made before the record, or by hand,
is still recognised.

    target.py product PATH...           product<TAB>release (release may be
                                        empty); exit 1 when no download names
                                        a product, 2 when they name several
    target.py prefix PREFIX             product<TAB>release per program found
    target.py check PREFIX PRODUCT RELEASE
                                        exit 1 with the reason when PREFIX
                                        holds another program or release
    target.py record PREFIX PRODUCT RELEASE

An add-on's Create Installer (Vault, ...) counts as the product whose
prefix it goes into. Inventor's update downloads (Inventor_2027.3_Update.exe)
count as Inventor, as the release detection always read them; other
products' update names and unpacked update bundles name no product.

Standard library only."""
import fnmatch
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import create_installer  # noqa: E402
import odis  # noqa: E402
import profile as prof  # noqa: E402

RECORD = os.path.join(".inventor-on-linux", "product")


def _profiles():
    return {p: prof.load(p) for p in prof.products()}


def _app_matches(pattern, app):
    """install.app ("acad.{lang}") against an image's application name."""
    rx = re.escape(pattern).replace(re.escape("{lang}"), r"[A-Za-z]{2,3}-[A-Za-z]{2,4}")
    return re.fullmatch(rx, app, re.I) is not None


def image_product(root, profiles=None):
    """Product of an unpacked install image, by its manifest/app.*.xml."""
    profiles = profiles or _profiles()
    mdir = os.path.join(root, "manifest")
    try:
        apps = [f[4:-4] for f in os.listdir(mdir) if f.startswith("app.") and f.endswith(".xml")]
    except OSError:
        return None
    found = {p for p, d in profiles.items() if "install" in d
             for a in apps if _app_matches(d["install"]["app"], a)}
    return found.pop() if len(found) == 1 else None


def download_product(path, profiles=None):
    """(product, release) of one download, image or folder; None when unknown."""
    profiles = profiles or _profiles()
    path = os.path.abspath(path)
    if os.path.isfile(path):
        c = create_installer.classify(path)
        if c:
            return c["product"], c["release"]
        m = odis.YEAR_NAME.match(os.path.basename(path))
        if m and not create_installer.NAME.match(os.path.basename(path)):
            return "inventor", m.group(1)
        return None
    if not os.path.isdir(path):
        return None
    img = odis.find_image(path)
    if img and odis.image_kind(img) == "product":
        p = image_product(img, profiles)
        if p:
            return p, (odis.image_release(img) if p == "inventor" else None) or ""
        return None
    if img:
        return None
    found = set()
    for f in sorted(os.listdir(path)):
        full = os.path.join(path, f)
        if os.path.isfile(full) and f.lower().endswith((".exe", ".7z")):
            r = download_product(full, profiles)
            if r:
                found.add(r)
    products = {p for p, _ in found}
    if len(products) == 1:
        releases = {r for _, r in found if r}
        return products.pop(), (releases.pop() if len(releases) == 1 else "")
    return None


def downloads_product(paths, profiles=None):
    """(product, release) of all downloads together; None when none names a
    product; ValueError when they name several."""
    profiles = profiles or _profiles()
    found = [r for r in (download_product(p, profiles) for p in paths) if r]
    products = sorted({p for p, _ in found})
    if not products:
        return None
    if len(products) > 1:
        raise ValueError("downloads of several products: %s"
                         % ", ".join(profiles[p]["name"] for p in products))
    releases = {r for _, r in found if r}
    return products[0], (releases.pop() if len(releases) == 1 else "")


def prefix_products(prefix, profiles=None):
    """{(product, release)} in PREFIX: the record and every profile's main
    program found under drive_c."""
    profiles = profiles or _profiles()
    out = set()
    try:
        with open(os.path.join(prefix, RECORD)) as f:
            parts = f.read().split()
        if len(parts) == 2:
            out.add((parts[0], parts[1]))
    except OSError:
        pass
    c = os.path.join(prefix, "drive_c")
    for p, d in profiles.items():
        exe = d.get("install", {}).get("exe")
        if not exe:
            continue
        pattern = os.path.join(glob.escape(c), glob.escape(exe).replace("{year}", "20[0-9][0-9]"))
        for hit in glob.glob(pattern):
            rel = os.path.relpath(hit, c)
            for year in re.findall(r"20[0-9]{2}", rel):
                if fnmatch.fnmatch(rel, exe.replace("{year}", year)):
                    out.add((p, year))
                    break
    return out


def check(prefix, product, release, profiles=None):
    """None when PREFIX may take PRODUCT RELEASE, else the reason."""
    profiles = profiles or _profiles()
    for p, r in sorted(prefix_products(prefix, profiles)):
        if p != product:
            return ("%s already holds %s %s - one program per prefix; %s gets a prefix of its own"
                    % (prefix, profiles.get(p, {}).get("name", p), r, profiles[product]["name"]))
        if release and r != release:
            return ("%s already holds %s %s - one release per prefix; %s %s gets a prefix of its own"
                    % (prefix, profiles[p]["name"], r, profiles[product]["name"], release))
    return None


def record(prefix, product, release):
    path = os.path.join(prefix, RECORD)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write("%s %s\n" % (product, release))
    os.replace(tmp, path)


def main(argv):
    try:
        if len(argv) >= 3 and argv[1] == "product":
            try:
                r = downloads_product(argv[2:])
            except ValueError as e:
                sys.stderr.write("%s\n" % e)
                return 2
            if not r:
                return 1
            print("%s\t%s" % r)
            return 0
        if len(argv) == 3 and argv[1] == "prefix":
            for p, r in sorted(prefix_products(argv[2])):
                print("%s\t%s" % (p, r))
            return 0
        if len(argv) == 5 and argv[1] == "check":
            why = check(argv[2], argv[3], argv[4])
            if why:
                sys.stderr.write(why + "\n")
                return 1
            return 0
        if len(argv) == 5 and argv[1] == "record":
            record(argv[2], argv[3], argv[4])
            return 0
    except prof.ProfileError as e:
        sys.stderr.write("profile: %s\n" % e)
        return 3
    sys.stderr.write(__doc__.split("\n\n")[2] + "\n")
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv))
