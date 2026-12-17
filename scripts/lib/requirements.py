#!/usr/bin/env python3
"""Disk space and memory checks of the interactive front ends (install.sh,
check-system.sh, the graphical installer). The numbers are in
requirements.env next to this file.

Disk: what goes where - the prefix (its parent folder, --prefix or the
GUI's choice), the unpacked downloads (XDG_CACHE_HOME), winum
(XDG_DATA_HOME) and the small downloads (the project's downloads/) - is
added up per filesystem (st_dev) and compared with that filesystem's free
space, plus REQ_MARGIN.

Memory: MemTotal of /proc/meminfo (INV_MEMINFO: another file, for tests).
Only a warning, never a stop. Not used by what the Nix build runs
(install-from-image.py, finish-install.sh).

    requirements.py disk --prefix P [--cache C] [--wine-dir W] [--downloads D]
                         [--no-content] [--no-media] [--no-wine] [--repair]
                         [--create-installer]
        one line per filesystem: ok|short<TAB>text; exit code 1 if short
    requirements.py mem
        ok|warn|low<TAB>text
    requirements.py glibc
        ok|bad|unknown<TAB>text; exit code 1 if bad
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(HERE, "requirements.env")
GB = 1024 ** 3     # as du -h / df -h count; the measurements were made with du


def product_name(env=None):
    """The product the messages are about, without "Autodesk ": Inventor,
    unless INV_PRODUCT names another product (install.sh sets it from the
    download); its name comes from scripts/profiles/<product>.json."""
    env = os.environ if env is None else env
    product = env.get("INV_PRODUCT") or "inventor"
    if product == "inventor":
        return "Inventor"
    import json
    try:
        with open(os.path.join(HERE, "..", "profiles", product + ".json")) as f:
            name = json.load(f)["name"]
    except (OSError, ValueError, KeyError, TypeError):
        return product
    return name[len("Autodesk "):] if name.startswith("Autodesk ") else name


def load(path=ENV_FILE):
    """NAME=value lines of requirements.env -> {NAME: float}."""
    req = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            req[k.strip()] = float(v.strip())
    return req


def default_paths(prefix):
    """Where an installation puts things, as common.sh and install.sh do."""
    home = os.path.expanduser("~")
    cache = os.environ.get("INV_MEDIA_DIR") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.join(home, ".cache"), "inventor-on-linux", "media")
    wine = os.environ.get("INV_WINE_HOME") or os.path.join(
        os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "inventor-on-linux")
    downloads = os.environ.get("DOWNLOAD_DIR") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "downloads")
    return {"prefix": prefix, "cache": cache, "wine": wine, "downloads": downloads}


def winum_present(wine_dir=None):
    """True when the winum release of wine/version.env is unpacked already."""
    vals = {}
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(HERE)), "wine", "version.env")) as f:
            for line in f:
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.strip().split("=", 1)
                    vals[k] = v
    except OSError:
        return False
    if "WINUM_VERSION" not in vals or "WINUM_BUILD" not in vals:
        return False
    wine_dir = wine_dir or default_paths("")["wine"]
    return os.path.isdir(os.path.join(wine_dir, "winum-%s-%s-x86_64" % (vals["WINUM_VERSION"], vals["WINUM_BUILD"])))


def existing(path):
    """The path itself or its nearest existing parent (a prefix or cache
    folder that is not made yet lands where its parent is)."""
    p = os.path.abspath(os.path.expanduser(path))
    while not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return p


def mount_point(path, stat=os.stat):
    """The top folder of the filesystem PATH is on (for the message)."""
    p = existing(path)
    dev = stat(p).st_dev
    while True:
        parent = os.path.dirname(p)
        if parent == p or stat(parent).st_dev != dev:
            return p
        p = parent


LABELS = {"prefix": "prefix", "cache": "unpacked downloads", "wine": "Wine", "downloads": "small downloads"}


def needs(req, content=True, media=True, wine=True, repair=False, create_installer=False):
    """GB per kind of place, before the margin. A Create Installer holds its
    download cache and the image it builds at the same time: twice the
    unpacked image (measured 2026-12-04: 9.7 + 9.8 GB for Inventor 2027)."""
    if repair:
        return {"prefix": req["REQ_REPAIR_GB"]}
    n = {"prefix": req["REQ_PREFIX_GB"] if content else req["REQ_PREFIX_NO_CONTENT_GB"],
         "downloads": req["REQ_DOWNLOADS_GB"]}
    if media:
        n["cache"] = req["REQ_MEDIA_GB"] * (2 if create_installer else 1)
    if wine:
        n["wine"] = req["REQ_WINE_GB"]
    return n


def disk_plan(paths, req, content=True, media=True, wine=True, repair=False,
              stat=os.stat, statvfs=os.statvfs, create_installer=False):
    """[{mount, kinds, needed, free, ok}] - one per filesystem, in GB."""
    fs = {}
    for kind, gb in needs(req, content, media, wine, repair, create_installer).items():
        p = existing(paths[kind])
        dev = stat(p).st_dev
        e = fs.setdefault(dev, {"path": p, "kinds": [], "raw": 0.0})
        e["kinds"].append(kind)
        e["raw"] += gb
    plan = []
    for dev, e in fs.items():
        st = statvfs(e["path"])
        free = st.f_bavail * st.f_frsize / GB
        needed = e["raw"] * (1 + req["REQ_MARGIN"])
        plan.append({"mount": mount_point(e["path"], stat), "kinds": e["kinds"], "needed": needed,
                     "free": free, "ok": free >= needed})
    order = ["prefix", "cache", "wine", "downloads"]
    for d in plan:
        d["kinds"].sort(key=order.index)
    return sorted(plan, key=lambda d: order.index(d["kinds"][0]))


def describe(d):
    """'prefix disk /mnt/nvme: 22 GB needed, 15 GB free'"""
    what = " + ".join(LABELS[k] for k in d["kinds"])
    return "%s disk %s: %.0f GB needed, %.0f GB free" % (what, d["mount"], d["needed"], d["free"])


def mem_total_gib(path=None):
    """MemTotal in GiB; None when it cannot be read."""
    path = path or os.environ.get("INV_MEMINFO") or "/proc/meminfo"
    try:
        with open(path) as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / 1024 / 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def mem_check(req=None, path=None):
    """(level, text): level 'ok', 'warn' (below 16 GB) or 'low' (about 8 GB or less)."""
    req = req or load()
    g = mem_total_gib(path)
    if g is None:
        return "ok", "memory: unknown (no MemTotal in /proc/meminfo)"
    shown = "%.1f GiB" % g
    name = product_name()
    # 16 GB is Autodesk's minimum for Inventor; for the other products it is
    # this project's recommendation
    below = "far below Autodesk's minimum of 16 GB" if name == "Inventor" else "far below the recommended 16 GB"
    if g < req["REQ_RAM_LOW_GIB"]:
        return "low", ("memory: %s - %s; %s may not even start properly, and it is not usable for work"
                       % (shown, below, name))
    if g < req["REQ_RAM_GIB"]:
        return "warn", ("memory: %s - 16 GB or more recommended; with 8 GB %s starts but is not "
                        "usable for work" % (shown, name))
    return "ok", "memory: %s" % shown


# The newest glibc symbol version winum needs: GLIBC_2.38 (__isoc23_strtol
# and others, in ntdll.so, winex11.so and wineserver), measured with
# objdump -T on winum-11.23-1-x86_64 (2026-12-05). winum is built on Arch,
# so this follows Arch's glibc; raise it when a release needs more.
GLIBC_MIN = (2, 38)


def glibc_version(confstr=os.confstr):
    """(major, minor) of the C library, None when it is not glibc."""
    try:
        name, _, ver = (confstr("CS_GNU_LIBC_VERSION") or "").partition(" ")
        if name != "glibc":
            return None
        return tuple(int(x) for x in ver.split(".")[:2])
    except (OSError, ValueError):
        return None


def glibc_check(version=None):
    """(level, text): 'bad' when winum cannot run (issue #93: Debian 12 /
    MX Linux 23 have glibc 2.36), 'unknown' when it cannot be read."""
    v = version if version is not None else glibc_version()
    want = "%d.%d" % GLIBC_MIN
    if v is None:
        return "unknown", "C library: not glibc or not readable - winum needs glibc %s or newer" % want
    have = "%d.%d" % v
    if tuple(v) < GLIBC_MIN:
        return "bad", ("C library: glibc %s - this project's Wine (winum) needs glibc %s or newer. "
                       "Too old: Debian 12 and what is built on it (MX Linux 23, LMDE 6), Ubuntu 22.04. "
                       "Debian 13, MX Linux 25, Ubuntu 24.04 or newer, Fedora and Arch are new enough"
                       % (have, want))
    return "ok", "C library: glibc %s" % have


def vulkan_check(run=subprocess.run):
    """(level, text) about the Vulkan devices Wine's DXVK and vkd3d-proton
    would draw with: 'ok', 'warn' (only a software device such as llvmpipe:
    very slow), 'bad' (none: Inventor's windows stay white - seen in a
    virtual machine without 3D acceleration, 2026-12-05) or 'unknown'
    (vulkaninfo missing; the system packages bring it)."""
    try:
        out = run(["vulkaninfo", "--summary"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return "unknown", "Vulkan: not checked (vulkaninfo is installed with the system packages)"
    # one "GPU<n>:" block per device; deviceType comes before deviceName
    devices, cur = [], None
    for line in out.splitlines():
        stripped = line.strip()
        if stripped.startswith("GPU") and stripped.endswith(":"):
            cur = {}
            devices.append(cur)
            continue
        key, _, value = stripped.partition("=")
        if cur is not None and key.strip() in ("deviceName", "deviceType"):
            cur[key.strip()] = value.strip()
    devices = [(d.get("deviceName", "?"), d.get("deviceType", "")) for d in devices if d]
    if not devices:
        return "bad", ("Vulkan: no device - %s cannot draw its windows (they stay white). In a virtual "
                       "machine turn on 3D acceleration, or install the software Vulkan driver (Arch: "
                       "vulkan-swrast; Debian/Ubuntu, Fedora: mesa-vulkan-drivers) - very slow, for tests only"
                       % product_name())
    names = ", ".join(n for n, _ in devices)
    if all(t.endswith("_CPU") for _, t in devices):
        return "warn", "Vulkan: only a software device (%s) - %s runs, but very slowly" % (names, product_name())
    return "ok", "Vulkan: %s" % names


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("disk")
    d.add_argument("--prefix", required=True)
    d.add_argument("--cache")
    d.add_argument("--wine-dir")
    d.add_argument("--downloads")
    d.add_argument("--no-content", action="store_true")
    d.add_argument("--no-media", action="store_true")
    d.add_argument("--no-wine", action="store_true")
    d.add_argument("--repair", action="store_true")
    d.add_argument("--create-installer", action="store_true",
                   help="the media folder holds a Create Installer's download cache and image")
    sub.add_parser("mem")
    sub.add_parser("vulkan")
    sub.add_parser("glibc")
    a = ap.parse_args(argv)
    req = load()
    if a.cmd == "glibc":
        level, text = glibc_check()
        print("%s\t%s" % (level, text))
        return 1 if level == "bad" else 0
    if a.cmd == "vulkan":
        level, text = vulkan_check()
        print("%s\t%s" % (level, text))
        return 0
    if a.cmd == "mem":
        level, text = mem_check(req)
        print("%s\t%s" % (level, text))
        return 0
    paths = default_paths(a.prefix)
    for k, v in (("cache", a.cache), ("wine", a.wine_dir), ("downloads", a.downloads)):
        if v:
            paths[k] = v
    plan = disk_plan(paths, req, content=not a.no_content, media=not a.no_media, wine=not a.no_wine,
                     repair=a.repair, create_installer=a.create_installer)
    for e in plan:
        print("%s\t%s" % ("ok" if e["ok"] else "short", describe(e)))
    return 0 if all(e["ok"] for e in plan) else 1


if __name__ == "__main__":
    sys.exit(main())
