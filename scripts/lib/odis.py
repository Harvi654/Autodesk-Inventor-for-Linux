#!/usr/bin/env python3
"""Read an Autodesk ODIS install image and work out the install plan.

An ODIS image is what Autodesk's "Browser download" unpacks to (the folder
with Setup.exe, setup.xml, manifest/, x64/, 3rdParty/ ...). Its manifests
describe every package: the file to run (MSI/EXE/ZIP/7Z/ADIX), the
parameters ODIS passes, where it goes, and the packages it depends on.
plan() walks them the way ODIS does - dependencies first - so the packages
can be installed under Wine without Autodesk's installer UI
(scripts/install-from-image.py does that).

Run directly to print the plan:
  odis.py IMAGE_DIR [--app inventor] [--all] [--lang en-US] [--json]

  IMAGE_DIR  the image folder (contains manifest/app.*.xml). A copy of
             ProgramData/Autodesk/ODIS/metadata also works for planning:
             manifests are then looked up across its {GUID} folders.
  --app      application manifest(s) to install (default: inventor)
  --with N   also install optional package N (see "skipped"; repeatable)
  --all      include packages this project skips (telemetry, Genuine
             Service, Autodesk Access, the ODIS installer itself)
  --json     machine-readable plan
"""
import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

NS = {"m": "https://emsfs.autodesk.com/schema/manifest/1/0"}

# Packages left out by default, by manifest name (case-insensitive): they
# phone home, watch for "non-genuine" installs, or are Autodesk's own
# installer/updater - none of them are needed to run Inventor. A name given
# with --with is installed all the same.
# Autodesk Genuine Service: the maintainer wanted it installed as Windows
# does, but its installer's killBeacon action needs Windows PowerShell,
# which Wine does not have (1603 on a prefix copy, 2026-11-16); it stays
# here, --with ags still tries it (docs/installer-completeness-review.md,
# "On purpose").
SKIP = {
    "ags": "Autodesk Genuine Service (licence-compliance watcher)",
    "cer": "Customer Error Reporting (crash upload)",
    "access": "Autodesk Access (updater app)",
    "acc_connector": "Autodesk Access connector",
    "accessconnector": "Autodesk Access connector",
    "odis": "Autodesk installer (ODIS) itself",
}

# Product manifests can use different names for the same installer.
SKIP_INSTALLERS = {
    "adaccess-installer.exe": SKIP["access"],
    "adodis-installer.exe": SKIP["odis"],
}


LOCALE = re.compile(r"^[a-z]{2}-[A-Z]{2}$")


def media_stamp(paths):
    """Fingerprint the ordered inputs by filename, size and nanosecond mtime."""
    entries = []
    for path in paths:
        st = os.stat(path)
        entries.append((os.path.basename(path), st.st_size, st.st_mtime_ns))
    return json.dumps(entries, separators=(",", ":"))


def bundle_manifest(root):
    """Name of the Bundle manifest at the top of an image: bundleManifest.xml
    (ODIS metadata copy) or setup.xml (a downloaded update), or None."""
    for name in ("bundleManifest.xml", "setup.xml"):
        p = os.path.join(root, name)
        if os.path.isfile(p):
            try:
                if ET.parse(p).getroot().tag == "{%s}Bundle" % NS["m"]:
                    return name
            except ET.ParseError:
                pass
    return None


def image_kind(root):
    """'product' (full install image), 'update' (update bundle) or None."""
    mdir = os.path.join(root, "manifest")
    if os.path.isdir(mdir) and any(f.startswith("app.") for f in os.listdir(mdir)):
        return "product"
    if bundle_manifest(root):
        return "update"
    return None


def find_image(path, product_depth=4, update_depth=3):
    """The install image or update in PATH or a few folders below it (the same
    search scripts/install.sh does), or None."""
    path = os.path.abspath(path)
    if image_kind(path):
        return path
    if not os.path.isdir(path):
        return None
    base = path.rstrip(os.sep).count(os.sep)
    found_inventor, found_product, found_update = [], [], []
    for d, dirs, files in os.walk(path):
        depth = d.rstrip(os.sep).count(os.sep) - base
        if depth >= product_depth:
            dirs[:] = []
        dirs.sort()
        if os.path.basename(d) == "manifest":
            if "app.inventor.xml" in files:
                found_inventor.append(os.path.dirname(d))
            elif any(f.startswith("app.") for f in files):
                found_product.append(os.path.dirname(d))
        if depth < update_depth and ("setup.xml" in files or "bundleManifest.xml" in files):
            found_update.append(d)
    for d in found_inventor + found_product + found_update:
        if image_kind(d):
            return d
    return None


# Release year from download names: Inventor_Professional_2027_..., Inventor_2027.1_Update.exe
YEAR_NAME = re.compile(r"^(?:Inventor(?:_Professional)?|Create_Installer_INV[A-Z]*)_(20\d\d)", re.I)
# ... and from manifest display names: "Inventor Core 2027", "Inventor 2027.1 Update"
YEAR_TEXT = re.compile(r"^(?:Autodesk\s+)?Inventor\b.*?\b(20\d\d)\b", re.I)


def _identity(path):
    """(DisplayName, BuildNumber) of a manifest file; ("", "") if unreadable."""
    try:
        r = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return "", ""
    return _text(r, "m:Identity/m:DisplayName"), _text(r, "m:Identity/m:BuildNumber")


def _year_from_build(build):
    """2027 for Inventor's build number 31.x (release = major + 1996, as INV_REGMAJOR)."""
    m = re.match(r"^(\d+)\.", build or "")
    if m and 25 <= int(m.group(1)) <= 60:
        return str(int(m.group(1)) + 1996)
    return None


def image_release(root):
    """Inventor release ('2027') of an install image or update, from its
    manifests; None when it cannot be told or the manifests disagree."""
    kind = image_kind(root)
    years = set()
    if kind == "update":
        name, _ = _identity(os.path.join(root, bundle_manifest(root)))
        m = YEAR_TEXT.match(name)
        return m.group(1) if m else None
    if kind != "product":
        return None
    img = Image(root)
    mdir = os.path.join(img.root, "manifest")
    apps = ["app.inventor.xml"] if os.path.isfile(os.path.join(mdir, "app.inventor.xml")) else \
        sorted(f for f in os.listdir(mdir) if f.startswith("app.") and f.endswith(".xml"))
    pending, seen = [], set()
    for app in apps:
        name, _ = _identity(os.path.join(mdir, app))
        m = YEAR_TEXT.match(name)
        if m:
            years.add(m.group(1))
        try:
            pending += [p.get("path") for p in ET.parse(os.path.join(mdir, app)).getroot()
                        .iter("{%s}Package" % NS["m"]) if p.get("path")]
        except (ET.ParseError, OSError):
            pass
    # Inventor's own packages (Inventor Core 2027, Inventor Pro 2027, ...) and
    # what they depend on; other products (RealDWG, VC++) are left out by name.
    while pending:
        rel = pending.pop()
        if rel.lower() in seen:
            continue
        seen.add(rel.lower())
        p = img.find(rel)
        if not p:
            continue
        name, build = _identity(p)
        if re.match(r"^(?:Autodesk\s+)?Inventor\b", name, re.I):
            m = YEAR_TEXT.match(name)
            y = m.group(1) if m else _year_from_build(build)
            if y:
                years.add(y)
        try:
            pending += [d.get("path") for d in ET.parse(p).getroot()
                        .findall("m:Dependencies/m:Package", NS) if d.get("path")]
        except (ET.ParseError, OSError):
            pass
    return years.pop() if len(years) == 1 else None


def release_of(path):
    """Inventor release of a download, an unpacked image or update, or a folder
    holding one of them; None when unknown or ambiguous."""
    m = YEAR_NAME.match(os.path.basename(os.path.abspath(path)))
    if m:
        return m.group(1)
    if not os.path.isdir(path):
        return None
    img = find_image(path)
    if img:
        return image_release(img)
    years = set()
    for f in os.listdir(path):
        m = YEAR_NAME.match(f)
        if m and f.lower().endswith((".exe", ".7z")):
            years.add(m.group(1))
    return years.pop() if len(years) == 1 else None


def bundle_id(root):
    """UPI2 + display name of an image's Bundle manifest (or None, None)."""
    name = bundle_manifest(root)
    if not name:
        return None, None
    r = ET.parse(os.path.join(root, name)).getroot()
    return _text(r, "m:Identity/m:UPI2"), _text(r, "m:Identity/m:DisplayName")


class Image:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self._index = None

    def index(self):
        """lower-case file name -> paths of all files of the image"""
        if self._index is None:
            self._index = {}
            for d, _, files in os.walk(self.root):
                for f in files:
                    self._index.setdefault(f.lower(), []).append(os.path.join(d, f))
        return self._index

    def find(self, rel):
        """Path of a manifest-relative file, or None."""
        if not rel:
            return None
        p = os.path.join(self.root, *rel.replace("\\", "/").split("/"))
        if os.path.exists(p):
            return p
        # metadata copy: same relative path below one of the {GUID} folders
        want = rel.replace("\\", "/").lower()
        for cand in self.index().get(os.path.basename(want), []):
            if cand.replace("\\", "/").lower().endswith("/" + want):
                return cand
        return None


def _text(el, path):
    x = el.find(path, NS)
    return x.text.strip() if x is not None and x.text else ""


def _step(root, name, install_as, rel, img, lang):
    cfg = root.find("m:Configuration", NS)
    inst = cfg.find("m:InstallFile", NS) if cfg is not None else None
    if inst is None:
        return None
    info = cfg.find("m:AdditionalPackageInfo", NS)
    attrs = cfg.find("m:Attributes", NS)
    props, mappings = {}, {}
    if info is not None:
        for p in info.findall("m:MsiTransform/m:MsiProperties/m:MsiProperty", NS):
            props[p.get("name")] = p.get("value", "")
        for m in info.findall("m:Customizations/m:InstallPathMappings/m:InstallPathMapping", NS):
            mappings[m.get("source")] = m.get("target")
    # <Property property="X" defaultValue="..."/> - ODIS variables the
    # manifest uses in paths and actions (searches for installed versions
    # are left out: we start from an empty prefix)
    properties = {pr.get("property"): pr.get("defaultValue", "")
                  for pr in cfg.findall("m:Properties/m:Property", NS) if pr.get("property")}
    actions = [{"type": a.get("type"), "path": a.get("path"), "params": a.get("params", "")}
               for a in cfg.findall("m:CustomCommands/m:Action", NS)]
    return {
        "name": name,
        "display": _text(root, "m:Identity/m:DisplayName"),
        "version": _text(root, "m:Identity/m:BuildNumber"),
        "installAs": install_as,
        "type": (inst.get("type") or "").upper(),
        "file": inst.get("file"),
        "params": (inst.get("installParams") or "").replace("%INV_LOCALE%", lang),
        "installLocation": info.get("installLocation") if info is not None else None,
        "msiProperties": props,
        "properties": properties,
        "pathMappings": mappings,
        "actions": actions,
        "ignoreFailure": attrs is not None and attrs.get("ignoreFailure") == "true",
        "successCodes": [int(c.text) for c in inst.findall("m:InstallSuccessCodes/m:SuccessCode", NS)
                         if c.text and c.text.strip().lstrip("-").isdigit()],
        "manifest": rel,
        "present": bool(img.find(inst.get("file"))),
    }


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _attr(el, *names):
    """First of these attributes (case-insensitive), or None."""
    low = {k.lower(): v for k, v in el.attrib.items()}
    for n in names:
        if n.lower() in low:
            return low[n.lower()]
    return None


HIVES = {"hklm": "HKLM", "hkey_local_machine": "HKLM", "hkcu": "HKCU", "hkey_current_user": "HKCU"}


def _registry_search(el):
    """A <RegistrySearch> element -> {"root", "key", "name", "win64", "attrs"}.
    The attribute names are not documented; the usual spellings are tried,
    and a root given as the first part of the key (HKLM\\SOFTWARE\\...) is
    split off. "root"/"key" stay None when they cannot be told; "attrs"
    lists the attribute names as found, for the log."""
    root = _attr(el, "root", "hive", "rootKey", "registryRoot")
    key = _attr(el, "key", "path", "subKey", "keyPath", "registryKey")
    name = _attr(el, "name", "valueName", "value", "entry")
    if key:
        key = key.replace("/", "\\").strip("\\")
        first = key.split("\\", 1)[0].lower()
        if first in HIVES:
            root = root or first
            key = key.split("\\", 1)[1] if "\\" in key else ""
    root = HIVES.get((root or "").lower())
    bits = (_attr(el, "win64", "is64", "x64", "bitness", "view", "registryView") or "").lower()
    win64 = not (bits in ("false", "no", "0", "32", "x86", "registry32", "wow64"))
    return {"root": root, "key": key or None, "name": name or "", "win64": win64,
            "attrs": sorted(el.attrib)}


def setup_properties(root):
    """<Properties><Property property="X" defaultValue="..."> of an image's
    setup.xml (or bundleManifest.xml): ODIS variables of the whole image,
    e.g. INV_INSTALL_PATH = %INSTALL_DEST%\\Inventor 2027\\, which package
    manifests use in action parameters and install locations. Each
    property: {"name", "default", "searches": [_registry_search(...)]}.
    Read without the namespace (setup.xml of a product image is not a
    Bundle). Empty list when there is no such file."""
    out, seen = [], set()
    for fn in ("setup.xml", "bundleManifest.xml"):
        path = os.path.join(root, fn)
        if not os.path.isfile(path):
            continue
        try:
            tree = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        for props in tree.iter():
            if _local(props.tag) != "properties":
                continue
            for pr in props:
                name = _attr(pr, "property") if _local(pr.tag) == "property" else None
                if not name or name.lower() in seen:
                    continue
                seen.add(name.lower())
                out.append({"name": name, "default": _attr(pr, "defaultValue") or "",
                            "searches": [_registry_search(x) for x in pr.iter()
                                         if _local(x.tag) == "registrysearch"]})
    return out


VARNAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


UI_NAME_ATTRS = ("property", "name", "id", "variable", "var", "key", "propertyName")


def ui_settings_of(path):
    """([(name, default)], [unnamed element tags]) of one setup UI file:
    every element with a defaultVal; the name is the first attribute (or
    the tag) that looks like an ODIS variable. A file the XML parser
    rejects is read with a plain pattern instead (Inventor 2027's
    <Setting name="CONTENT_PATH" defaultVal="%PROGRAMDATA%\\Autodesk" ...>
    was in the image but not found by the first version)."""
    found, unnamed = [], []
    try:
        tree = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError:
            return found, unnamed
        text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")
        for m in re.finditer(r"<([A-Za-z_][\w.-]*)\b([^>]*?)\bdefaultVal\s*=\s*\"([^\"]*)\"([^>]*)>", text):
            attrs = dict((k.lower(), v) for k, v in re.findall(r"([\w.-]+)\s*=\s*\"([^\"]*)\"", m.group(2) + m.group(4)))
            names = [attrs.get(n.lower()) for n in UI_NAME_ATTRS] + [m.group(1)]
            name = next((n for n in names if n and VARNAME.match(n)), None)
            (found.append((name, m.group(3))) if name else unnamed.append(m.group(1)))
        return found, unnamed
    for el in tree.iter():
        default = _attr(el, "defaultVal")
        if default is None:
            continue
        names = [_attr(el, n) for n in UI_NAME_ATTRS]
        name = next((n for n in names + [el.tag.rsplit("}", 1)[-1]] if n and VARNAME.match(n)), None)
        if name:
            found.append((name, default))
        else:
            unnamed.append(el.tag.rsplit("}", 1)[-1])
    return found, unnamed


def setup_ui_settings(img, app, lang="en-US"):
    """Settings of the setup UI for one application,
    SetupRes/locale/<lang>/<app>.xml (en-US when the language has none),
    e.g. CONTENT_PATH = %PROGRAMDATA%\\Autodesk for dclibrary - the folder
    the user could change in ODIS's dialog. Returns (file or None,
    [(name, default)], [unnamed element tags])."""
    for lg in dict.fromkeys((lang, "en-US")):
        path = img.find("SetupRes/locale/%s/%s.xml" % (lg, app))
        if path:
            return (path,) + ui_settings_of(path)
    return None, [], []


def setup_ui_files(img, lang="en-US"):
    """Every .xml in the image's SetupRes/locale/<lang>/ folders (en-US
    when the language has none), wherever they are in the image."""
    for lg in dict.fromkeys((lang, "en-US")):
        want = "/setupres/locale/%s/" % lg.lower()
        out = sorted(p for paths in img.index().values() for p in paths
                     if p.lower().endswith(".xml") and want in p.replace(os.sep, "/").lower())
        if out:
            return out
    return []


# ADIX/MSIX folder tokens and VFS folder names -> Windows folders
FOLDER_TOKENS = {
    "programfilesx64": r"C:\Program Files", "programfilesx86": r"C:\Program Files (x86)",
    "programfilescommonx64": r"C:\Program Files\Common Files",
    "programfilescommonx86": r"C:\Program Files (x86)\Common Files",
    "common appdata": r"C:\ProgramData", "common documents": r"C:\users\Public\Documents",
    "systemx64": r"C:\windows\system32", "systemx86": r"C:\windows\syswow64", "system": r"C:\windows\system32",
    "windows": r"C:\windows", "fonts": r"C:\windows\Fonts",
}


def mapping_source_path(source):
    """The Windows folder an InstallPathMapping source names: a folder token
    ([{ProgramFilesX64}]\\Autodesk\\AutoCAD 2027), a VFS path
    (VFS\\ProgramFilesX64\\...) or a plain C:\\ path; None when not
    understood."""
    s = source.replace("/", "\\").strip().rstrip("\\")
    m = re.match(r"^\[\{([^}]+)\}\]\\?(.*)$", s)
    if m and m.group(1).lower() in FOLDER_TOKENS:
        return FOLDER_TOKENS[m.group(1).lower()] + ("\\" + m.group(2) if m.group(2) else "")
    m = re.match(r"^(?i:vfs)\\([^\\]+)\\?(.*)$", s)
    if m and m.group(1).lower() in FOLDER_TOKENS:
        return FOLDER_TOKENS[m.group(1).lower()] + ("\\" + m.group(2) if m.group(2) else "")
    if re.match(r"^[A-Za-z]:\\", s):
        return s
    return None


class PathMapper:
    """The InstallPathMappings of a package applied to Windows paths:
    a file the package's VFS puts below a mapping's source goes below its
    target instead (ODIS does this; AceInvAddIn's VFS folder is
    Program Files\\Autodesk\\AutoCAD 2027, its files belong in Inventor's
    folder). expand: fills in the target's %VARIABLES%."""

    def __init__(self, mappings, expand):
        self.rules, self.unread, self.used = [], [], {}
        for src, dst in (mappings or {}).items():
            path = mapping_source_path(src or "")
            target = (expand(dst or "") or "").replace("/", "\\").rstrip("\\")
            if not path or not target or "%" in target:
                self.unread.append((src, dst))
                continue
            self.rules.append((path.lower(), src, target))
        self.rules.sort(key=lambda r: -len(r[0]))

    def map(self, winpath):
        low = winpath.lower()
        for prefix, src, target in self.rules:
            if low == prefix or low.startswith(prefix + "\\"):
                self.used[src] = self.used.get(src, 0) + 1
                return target + winpath[len(prefix):]
        return winpath


def find_package(img, display_name, lang="en-US"):
    """A package that no application manifest of the image names - on
    Windows a prerequisite such as the .NET Framework 4.8, which Setup
    installs when its <Conditions> say it is missing. Found by
    Identity/DisplayName among the image's pkg.*.xml files (so its folder is
    not hard-coded); returns the same step dict as plan(), plus "condition"
    (the INSTALLED test), or None."""
    for name, paths in sorted(img.index().items()):
        if not (name.startswith("pkg.") and name.endswith(".xml")):
            continue
        for path in sorted(paths):
            try:
                root = ET.parse(path).getroot()
            except ET.ParseError:
                continue
            if _text(root, "m:Identity/m:DisplayName") != display_name:
                continue
            rel = os.path.relpath(path, img.root).replace(os.sep, "/")
            s = _step(root, os.path.splitext(name)[0][4:], "prerequisite", rel, img, lang)
            if s is None:
                continue
            cond = root.find("m:Configuration/m:Conditions/m:Condition", NS)
            s["condition"] = cond.text.strip() if cond is not None and cond.text else ""
            return s
    return None


def plan(img, apps=("inventor",), lang="en-US", include_all=False, extra=()):
    """Return (steps, skipped, missing) for the given application manifests.
    extra: names of optional packages to install too (e.g. Content Center
    libraries)."""
    return _plan(img, ["manifest/app.%s.xml" % a for a in apps], lang, include_all, extra)


def plan_bundle(img, manifest, lang="en-US", include_all=False):
    """Plan for a nested bundle (e.g. Shared Components) given its manifest
    file; falls back to the bundle's manifest/app.*.xml files."""
    roots = [manifest]
    p = img.find(manifest)
    if p is None or not any(e.get("path") for e in ET.parse(p).getroot().iter("{%s}Package" % NS["m"])):
        mdir = os.path.join(img.root, "manifest")
        roots = ["manifest/" + f for f in sorted(os.listdir(mdir))
                 if f.startswith("app.") and f.endswith(".xml")] if os.path.isdir(mdir) else []
    return _plan(img, roots, lang, include_all, extra=None)


def _plan(img, roots, lang, include_all, extra=()):
    steps, seen, skipped, missing = [], set(), [], []
    allow_selection = extra is not None
    extra = {e.lower() for e in extra or ()}

    def skip_updater(name, reason):
        if allow_selection:
            reason += " - install it with --with %s" % name
        skipped.append((name, reason))

    def visit(name, rel, install_as, chain):
        key = rel.lower()
        if key in seen:
            return
        seen.add(key)
        skip_optional = not include_all and name.lower() not in extra
        if skip_optional and name.lower() in SKIP:
            skip_updater(name, SKIP[name.lower()])
            return
        # language-specific packages (x64/de-DE/...) only for the chosen language
        other = [p for p in rel.replace("\\", "/").split("/") if LOCALE.match(p) and p != lang]
        if other:
            skipped.append((name, "language %s" % other[0]))
            return
        mpath = img.find(rel)
        if not mpath:
            missing.append((name, rel, " <- ".join(chain)))
            return
        root = ET.parse(mpath).getroot()
        if skip_optional:
            install = root.find("m:Configuration/m:InstallFile", NS)
            if install is not None:
                filename = os.path.basename(install.get("file", "").replace("\\", "/")).lower()
                reason = SKIP_INSTALLERS.get(filename)
                if reason:
                    skip_updater(name, reason)
                    return
        for dep in root.findall("m:Dependencies/m:Package", NS):
            visit(dep.get("name", "?"), dep.get("path"), dep.get("installAs", ""), chain + [name])
        s = _step(root, name, install_as, rel, img, lang)
        if s:
            steps.append(s)

    for rel in roots:
        apath = img.find(rel)
        if not apath:
            raise SystemExit("no %s in %s" % (rel, img.root))
        for pkg in ET.parse(apath).getroot().iter("{%s}Package" % NS["m"]):
            if not pkg.get("path"):
                continue
            if (pkg.get("installAs") == "optional" and not include_all
                    and pkg.get("name", "").lower() not in extra):
                skipped.append((pkg.get("name"), "optional in %s" % rel))
                seen.add(pkg.get("path").lower())
                continue
            visit(pkg.get("name", "?"), pkg.get("path"), pkg.get("installAs", ""), [os.path.basename(rel)])
    return steps, skipped, missing


def image_languages(root):
    """The languages of the language-specific packages (x64/<lang>/...) of
    the install image or update at ROOT, sorted. A download carries the
    language-specific packages of the one language it was downloaded in
    (Spanish: InvPrivateLoc under es-ES, issue #53), next to setup screens
    in many languages, which are not packages and do not count."""
    img = Image(root)
    mdir = os.path.join(root, "manifest")
    if image_kind(root) == "product":
        if not os.path.isdir(mdir):
            return []
        roots = ["manifest/" + f for f in sorted(os.listdir(mdir)) if f.startswith("app.") and f.endswith(".xml")]
    else:
        manifest = bundle_manifest(root)
        if not manifest:
            return []
        p = img.find(manifest)
        roots = [manifest]
        if p is None or not any(e.get("path") for e in ET.parse(p).getroot().iter("{%s}Package" % NS["m"])):
            roots = ["manifest/" + f for f in sorted(os.listdir(mdir))
                     if f.startswith("app.") and f.endswith(".xml")] if os.path.isdir(mdir) else []
    # an empty language matches none: every language-specific package is
    # reported as skipped, with its language
    _, skipped, _ = _plan(img, roots, "", True)
    return sorted({why.split()[1] for _, why in skipped if why.startswith("language ")})


def setup_languages(root):
    """Language IDs declared by the product image's top-level setup.xml."""
    try:
        tree = ET.parse(os.path.join(root, "setup.xml"))
    except (OSError, ET.ParseError):
        return []
    langs = set()
    for element in tree.iter():
        if _local(element.tag) == "language":
            lang = _attr(element, "langId")
            if lang and LOCALE.fullmatch(lang):
                langs.add(lang)
    return sorted(langs)


def choose_language(langs):
    """The installation language for these package languages: the only one,
    en-US when there are none, None when there are several (then the user
    has to say, INV_LANG / --lang)."""
    if not langs:
        return "en-US"
    if len(langs) == 1:
        return langs[0]
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("image")
    ap.add_argument("--app", action="append")
    ap.add_argument("--lang", default=None, help="installation language (default: the download's)")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--with", dest="extra", action="append", default=[],
                    help="also install this optional package (name as listed under skipped)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--release", action="store_true",
                    help="only print the Inventor release of IMAGE (a download, image or folder)")
    a = ap.parse_args()
    if a.release:
        print(release_of(a.image) or "")
        return
    if a.lang is None:
        a.lang = choose_language(image_languages(a.image)) or "en-US"
    steps, skipped, missing = plan(Image(a.image), a.app or ["inventor"], a.lang, a.all, a.extra)
    if a.json:
        json.dump({"steps": steps, "skipped": skipped, "missing": missing}, sys.stdout, indent=1)
        return
    for i, s in enumerate(steps, 1):
        flag = "" if s["present"] else "   [file not in image]"
        print("%2d. %-5s %-55s %s%s" % (i, s["type"], s["display"][:55], s["version"], flag))
        print("        %s %s" % (s["file"], s["params"]))
    if skipped:
        print("\nskipped:")
        for n, why in skipped:
            print("   %-16s %s" % (n, why))
    if missing:
        print("\nmanifest not found:")
        for n, rel, chain in missing:
            print("   %-16s %s  (needed by %s)" % (n, rel, chain))


if __name__ == "__main__":
    main()
