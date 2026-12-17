#!/usr/bin/env python3
"""Install Inventor into a Wine prefix straight from Autodesk's install image.

Does what Autodesk's installer (ODIS) would do, without its UI: reads the
image's manifests (scripts/lib/odis.py), then installs every package in
dependency order - MSI via msiexec /qn, EXE with the silent parameters from
the manifest, ZIP/7Z/ADIX archives unpacked to their target folders.

Usage:
  install-from-image.py IMAGE [--prefix DIR] [--lang en-US]
                        [--from N] [--only N,M] [--redo] [--dry-run]
                        [--no-app APP] [--no-content] [--with PACKAGE]

  IMAGE     the unpacked image (folder with Setup.exe and manifest/), or an
            update: its .exe as downloaded from Autodesk (e.g.
            Inventor_2026.4_Update.exe - unpacked with 7z into
            ~/.cache/inventor-on-linux/media/) or the unpacked folder
            (with bundleManifest.xml). Updates go into the same prefix.
  --prefix  Wine prefix to install into (default ~/.wine-invtest - a TEST
            prefix, so your working one is never touched)
  --from N  start at step N;  --only N,M  run just these steps
  --redo    run steps again even if they finished before
  --dry-run print what would run, and everything left out, with the reason
  --no-app  leave out an application of the image (default: all of them, as
            ODIS - inventor, dclibrary, dwgtrueview, aceinvaddin)

Finished steps are remembered in PREFIX/.odis-install-state.json, so after a
failure you can fix things and simply rerun - it continues where it stopped.
Logs: logs/odis-install-<time>/
"""
import argparse
from contextlib import contextmanager
import fcntl
import glob
import hashlib
import json
import ntpath
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zipfile


def cmd_arg(arg, msi=False):
    """Quote one argument for cmd, retaining msiexec's NAME="value" form."""
    key, eq, value = arg.partition("=")
    if msi and eq and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", key) and any(c in value for c in " \t"):
        # msiexec treats a final backslash as part of the value. Preserve
        # the property syntax that the ODIS MSI command line uses.
        quoted = '%s="%s"' % (key, value) if '"' not in value else arg
    elif msi and '"' in arg:
        # Windows Installer accepts nested quotes in some properties.
        quoted = arg
    else:
        quoted = subprocess.list2cmdline([arg])
    result = []
    in_quotes = False
    for char in quoted:
        if char == '"':
            in_quotes = not in_quotes
        if not in_quotes and char in "^&|<>()":
            result.append("^")
        result.append(char)
    return "".join(result)


def win_split(cmdline):
    """Split a Windows command line from a manifest into arguments.
    Spaces separate arguments outside double quotes, the quotes are removed and
    backslashes stay as they are (shlex would treat them as escapes:
    M:\\x64\\ASC -> M:x64ASC, and "C:\\Dir\\" -> no closing quotation)."""
    args, cur, quoted, have = [], [], False, False
    for ch in cmdline:
        if ch == '"':
            quoted = not quoted
            have = True
        elif ch in " \t\r\n" and not quoted:
            if have:
                args.append("".join(cur))
            cur, have = [], False
        else:
            cur.append(ch)
            have = True
    if have:
        args.append("".join(cur))
    return args

HERE = os.path.dirname(os.path.realpath(__file__))
# Run from the project (scripts/), not as a copy: odis.py and regf.py are in
# scripts/lib next to it - and a folder named "odis" in an Autodesk image must
# not be imported instead.
if not all(os.path.isfile(os.path.join(HERE, "lib", m)) for m in ("odis.py", "regf.py", "licensing.py")):
    sys.exit("install-from-image.py needs the scripts/lib folder of this project next to it - run it "
             "from the project (bash scripts/install.sh DOWNLOAD does), not as a copy")
sys.path.insert(0, os.path.join(HERE, "lib"))
import licensing  # noqa: E402
import odis  # noqa: E402
import regf  # noqa: E402


@contextmanager
def atomic_text(path):
    """Write and flush a temporary sibling before replacing the destination."""
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix=os.path.basename(path) + ".tmp-",
                                     dir=os.path.dirname(path), delete=False) as out:
        tmp = out.name
        try:
            yield out
            out.flush()
            os.fsync(out.fileno())
            out.close()
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

PROJECT = os.path.dirname(HERE)
USER = os.environ.get("USER") or "user"
MEDIA_DRIVE = "m:"   # the image is mapped to this drive letter

# MSIX/ADIX "VFS" folder names -> folder below drive_c
VFS = {
    "programfilesx64": "Program Files",
    "programfilesx86": "Program Files (x86)",
    "programfilescommonx64": "Program Files/Common Files",
    "programfilescommonx86": "Program Files (x86)/Common Files",
    "common appdata": "ProgramData",
    "common documents": "users/Public/Documents",   # Default.ipj, Design Data, samples
    "appdata": "users/%s/AppData/Roaming" % USER,
    "local appdata": "users/%s/AppData/Local" % USER,
    "fonts": "windows/Fonts",
    "systemx64": "windows/system32",
    "systemx86": "windows/syswow64",
    "system": "windows/system32",                    # the native one (64-bit here)
    "windows": "windows",
}
# Installers that end with an error under Wine although their files are in
# place. name -> (exit codes to accept, glob of a file that must exist,
# name of an Installer method that finishes what the installer skipped)
QUIRKS = {
    # Installs its files, then starts AdskLicensingService as a Windows
    # service. The service does start (its log shows "HTTP server running")
    # but doesn't report "running" to Wine's service manager in time ->
    # error 1053 -> the installer gives up with 69009748 (84 to the shell)
    # and skips its last steps: version.ini (Inventor.msi's licMarkInstall
    # action needs it) and the Current / CurrentSDK links.
    "adsklicensing": ((69009748,), r"C:\Program Files (x86)\Common Files\Autodesk Shared"
                             r"\AdskLicensing\*\AdskLicensingService\AdskLicensingService.exe",
                      "finish_licensing"),
}


def quirk_key(s):
    """The QUIRKS key of a step: its package name, except that Autodesk's
    licensing service is known by its installer: Inventor's manifest names
    the package "AdskLicensing", AutoCAD 2027's names it differently
    (x86/Licensing/pkg.licensing.xml), and the same installer exit-code quirk applies."""
    if os.path.basename(s.get("file", "")).lower() == "adsklicensing-installer.exe":
        return "adsklicensing"
    return s["name"].lower()

# pre/postInstall helpers (event log, COM registration) take seconds;
# 600s also covers a slow first .NET start.
ACTION_TIMEOUT = 600

# Installer exit codes retained by the Windows wrapper.
MSI_RC = {
    1603: " (fatal error during installation - see the .msi/.msp log)",
    1605: " (product not installed)",
    1618: " (another installation is in progress)",
    1635: " (patch package could not be opened)",
    1636: " (patch package could not be opened)",
    1642: " (patch does not apply to the installed product)",
}
REBOOT_CODES = {1641: "restart initiated", 3010: "restart required"}

ODIS_MSI_PROPERTIES = (("MSIFASTINSTALL", "7"), ("REBOOT", "ReallySuppress"), ("ARPSYSTEMCOMPONENT", "1"))

# an ODIS variable (%INV_INSTALL_PATH%, %ProgramFiles(x86)%)
VARIABLE = re.compile(r"%([A-Za-z0-9_()]+)%")


def unknown_variables(s):
    """Names of the %VARIABLES% still in an expanded text."""
    return list(dict.fromkeys(VARIABLE.findall(s or "")))


def pe_file_version(data):
    """File version (a, b, c, d) of a PE file's VS_FIXEDFILEINFO, or None.
    Clean room: an explicit exception decided by the maintainer on
    2026-11-16 (docs/installer-completeness-review.md) - only this version
    stamp is read from Autodesk files, nothing else."""
    if data[:2] != b"MZ":
        return None
    i = data.find(b"\xbd\x04\xef\xfe")
    if i < 0 or i + 16 > len(data):
        return None
    ms, ls = struct.unpack_from("<II", data, i + 8)
    return (ms >> 16, ms & 0xffff, ls >> 16, ls & 0xffff)


def find_ci(path):
    """The path as it is on disk, matched without case as Windows does, or
    None."""
    if os.path.lexists(path):
        return path
    cur = os.sep
    for part in path.strip(os.sep).split(os.sep):
        try:
            hit = next((n for n in os.listdir(cur) if n.lower() == part.lower()), None)
        except OSError:
            return None
        if hit is None:
            return None
        cur = os.path.join(cur, hit)
    return cur


def disabled_copy(path):
    """The copy of a file the prefix setup turned off (scripts/lib/
    configure.sh; the same rules as tools/admeta-check.py): <file>.disabled,
    an add-in moved to <Inventor>/Addins.disabled/, a crash source moved to
    <Inventor>/Addins.disabled/libs/ - or None."""
    f = find_ci(path + ".disabled")
    if f:
        return f
    m = re.match(r"^(.*/Inventor 20\d\d)/Bin/Addins/([^/]+)$", path, re.I)
    if m:
        return find_ci(os.path.join(m.group(1), "Addins.disabled", m.group(2)))
    m = re.match(r"^(.*/Inventor 20\d\d)/Bin/(?:[a-z]{2}-[A-Z]{2}/)?([^/]+\.dll)$", path)
    if m:
        return find_ci(os.path.join(m.group(1), "Addins.disabled", "libs", m.group(2)))
    return None


def version_key(v):
    """(31, 20, 33400, 0) for "31.20.33400.0"; () when there is none."""
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def sha256_file(path):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def read_env_file(path):
    """KEY=VALUE lines of a small settings file (comments and blank lines
    skipped) - scripts/lib/bsdtar.env, which common.sh sources too."""
    out = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"')
    return out


ADIX_META = {"appxmanifest.xml", "appxblockmap.xml", "appxsignature.p7x",
             "[content_types].xml", "registry.dat", "user.dat", "userclasses.dat"}


class WineReg:
    """A Wine registry file (system.reg, user.reg) read as text, without
    starting Wine (also works in --dry-run and in tests). Keys relative to
    the hive, case-insensitive: r"Software\\Autodesk\\Inventor"."""

    def __init__(self, path):
        self.keys = {}
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            return
        cur = None
        for line in text.splitlines():
            if line.startswith("["):
                end = line.rfind("]")
                cur = self.keys.setdefault(line[1:end].replace("\\\\", "\\").lower(), {})
            elif cur is not None and (line.startswith('"') or line.startswith("@=")):
                if line.startswith("@="):
                    name, raw = "", line[2:]
                else:
                    m = re.match(r'"((?:[^"\\]|\\.)*)"=(.*)', line)
                    if not m:
                        continue
                    name, raw = self.unescape(m.group(1)), m.group(2)
                cur[name.lower()] = raw

    @staticmethod
    def unescape(s):
        return re.sub(r"\\(.)", r"\1", s)

    def has_key(self, key):
        """The key exists: its own section, or one of a subkey (Wine writes
        no section for a key that has only subkeys)."""
        k = key.lower().strip("\\")
        return k in self.keys or any(x.startswith(k + "\\") for x in self.keys)

    def value(self, key, name):
        """String data of a value (REG_SZ, REG_EXPAND_SZ unexpanded), the
        default value for name "" - or None (missing, or not a string)."""
        raw = self.keys.get(key.lower().strip("\\"), {}).get((name or "").lower())
        if raw is None:
            return None
        m = re.match(r'(?:str\(2\):)?"((?:[^"\\]|\\.)*)"$', raw)
        return self.unescape(m.group(1)) if m else None


class Installer:
    def __init__(self, a):
        self.a = a
        self.image = os.path.abspath(a.image)
        self.prefix = os.path.abspath(os.path.expanduser(a.prefix))
        self.c = os.path.join(self.prefix, "drive_c")
        self.logdir = os.path.join(os.environ.get("INV_LOGDIR", os.path.join(PROJECT, "logs")),
                                   time.strftime("odis-install-%Y%m%d-%H%M%S"))
        self.state_file = os.path.join(self.prefix, ".odis-install-state.json")
        self.env = dict(os.environ, WINEPREFIX=self.prefix,
                        WINEDEBUG=os.environ.get("WINEDEBUG", "fixme-all"))
        # No Linux menu entries or file associations from Autodesk's
        # installers or Inventor's registration (common.sh does the same for
        # the shell scripts; set here too when this runs on its own).
        overrides = self.env.get("WINEDLLOVERRIDES", "")
        if "winemenubuilder.exe=" not in overrides.lower():
            self.env["WINEDLLOVERRIDES"] = (overrides + ";" if overrides else "") + "winemenubuilder.exe=d"
        # names of the variables the image itself defines (setup.xml
        # properties and settings, setup UI defaults)
        self.image_vars = set()
        self.vars = {
            "commonprogramfiles": r"C:\Program Files\Common Files",
            "commonprogramfiles(x86)": r"C:\Program Files (x86)\Common Files",
            "programfiles": r"C:\Program Files",
            "programfiles(x86)": r"C:\Program Files (x86)",
            "programdata": r"C:\ProgramData",
            "allusersprofile": r"C:\ProgramData",   # e.g. the 2027.2 Update's MCP Server
            # Windows' %PUBLIC%: the target of the [{Common Documents}]
            # InstallPathMapping of Inventor's ADIX packages
            "public": r"C:\users\Public",
            "install_dest": r"C:\Program Files\Autodesk",
            "adsk_odis_metadata_base_location": r"C:\ProgramData\Autodesk\ODIS",
            "temp": r"C:\users\%s\AppData\Local\Temp" % USER,
            "tmp": r"C:\users\%s\AppData\Local\Temp" % USER,
            "inv_locale": a.lang,
            # ODIS's language of the installation, e.g. Revit 2027's RVT.msi:
            # TRANSFORMS=:%LANGUAGE_CODE%.mst;:all.mst - the locale the image
            # was downloaded in (--lang, cs-CZ for a Czech image)
            "language_code": a.lang,
            "media_root": MEDIA_DRIVE.upper(),
            "install_source": MEDIA_DRIVE.upper(),
        }

    # --- helpers ------------------------------------------------------------
    def expand(self, s, extra=None, step=None):
        """Replace %VAR% (case-insensitive), including the step's manifest
        properties (which may refer to other variables). Unknown ones stay."""
        if not s:
            return s
        v = dict(self.vars, **(extra or {}))
        for k, val in ((step or {}).get("properties") or {}).items():
            v[k.lower()] = val
        for _ in range(5):
            new = self._sub(s, v)
            if new == s:
                break
            s = new
        return s

    @staticmethod
    def _sub(s, v):
        out, i = [], 0
        while i < len(s):
            j = s.find("%", i)
            k = s.find("%", j + 1) if j >= 0 else -1
            if j < 0 or k < 0:
                out.append(s[i:]); break
            name = s[j + 1:k].lower()
            if name in v:
                out.append(s[i:j] + v[name]); i = k + 1
            else:
                out.append(s[i:k]); i = k
        return "".join(out)

    def unix(self, winpath):
        """C:\\Foo\\Bar -> PREFIX/drive_c/Foo/Bar"""
        p = winpath.replace("\\", "/")
        if p[:2].lower() == "c:":
            return os.path.join(self.c, p[2:].lstrip("/"))
        if p[:2].lower() == MEDIA_DRIVE:
            return os.path.join(self.image, p[2:].lstrip("/"))
        raise ValueError("not a C: or %s path: %s" % (MEDIA_DRIVE, winpath))

    def media(self, rel):
        return MEDIA_DRIVE.upper() + "\\" + rel.replace("/", "\\")

    def log(self, msg):
        print(msg, flush=True)
        os.makedirs(self.logdir, exist_ok=True)
        with open(os.path.join(self.logdir, "install.log"), "a") as f:
            f.write(msg + "\n")

    def run(self, argv, logname, timeout=None, show=None, env=None, windows_status=None):
        """show: the command as logged, when argv only carries it (an
        msiexec line run through a batch file)"""
        self.log("      $ " + (show or " ".join(shlex.quote(x) for x in argv)))
        if self.a.dry_run:
            return 0
        with open(os.path.join(self.logdir, logname), "ab") as out:
            t0 = time.time()
            proc = subprocess.Popen(argv, env=env if env is not None else self.env, stdout=out, stderr=subprocess.STDOUT)
            try:
                rc = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                # A helper that waits for input nobody can give (a message
                # box, a missing runtime) must not stall the whole install.
                self.log("        no exit after %ds, stopping it" % timeout)
                if argv[:1] == ["wine"] and len(argv) > 1:
                    subprocess.call(["wine", "taskkill", "/f", "/im", ntpath.basename(argv[1])],
                                    env=self.env, stdout=out, stderr=subprocess.STDOUT)
                proc.kill()
                proc.wait()
                rc = -1
        if windows_status is not None and rc >= 0:
            try:
                with open(windows_status, encoding="ascii") as status:
                    raw = status.read(32).strip()
                if not re.fullmatch(r"-?[0-9]{1,10}", raw):
                    raise ValueError
                full = int(raw)
                if not -(1 << 31) <= full < (1 << 32) or (full & 0xFF) != rc:
                    raise ValueError
                rc = full & 0xFFFFFFFF
            except (OSError, ValueError):
                self.log("        missing or invalid Windows exit code (Linux status %d)" % rc)
                rc = -1
        hint = MSI_RC.get(rc, "") if argv[1:2] == ["msiexec"] or (show or "").startswith("wine msiexec") else ""
        self.log("        exit code %d%s after %.1fs" % (rc, hint, time.time() - t0))
        return rc

    # --- prefix -------------------------------------------------------------
    def prepare(self):
        os.makedirs(self.logdir, exist_ok=True)
        if self.a.dry_run:
            return
        if not os.path.isdir(self.c):
            # Marked as this installer's before Wine makes it, so a run stopped
            # while the prefix is being made or before the first package
            # (Ctrl+C, a failed wineboot) can simply be run again: install.sh
            # and main() refuse only prefixes without this state file.
            os.makedirs(self.prefix, exist_ok=True)
            if not os.path.isfile(self.state_file):
                self.mark_done("prefix:created")
            self.log("creating Wine prefix %s" % self.prefix)
            subprocess.check_call(["wineboot", "-i"], env=self.env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.check_call(["wineserver", "-w"], env=self.env)
        subprocess.call(["wine", "reg", "add", r"HKCU\Software\Wine", "/v", "Version",
                         "/d", "win10", "/f"], env=self.env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        link = os.path.join(self.prefix, "dosdevices", MEDIA_DRIVE)
        if os.path.islink(link) or os.path.exists(link):
            os.remove(link)
        os.symlink(self.image, link)

    def state(self):
        try:
            with open(self.state_file) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def product_steps_done(self):
        """True once a step of the product image is done (not only the prefix made)."""
        return any(not k.startswith("prefix:") for k in self.state())

    def mark_done(self, key):
        if self.a.dry_run:
            return
        with open(self.state_file + ".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            st = self.state()
            st[key] = time.strftime("%Y-%m-%d %H:%M:%S")
            with atomic_text(self.state_file) as out:
                json.dump(st, out, indent=1)

    # --- variables of the image -------------------------------------------
    # ODIS fills in more variables than the folders above: the image's
    # setup.xml defines properties (INV_INSTALL_PATH = %INSTALL_DEST%\Inventor
    # 2027\, used by InvCore's NGEN action and as INSTALLDIR of
    # InvPrivate.msi), each with a default and possibly a RegistrySearch for
    # an existing installation (docs/installer-completeness-review.md,
    # "Needed" 2). A found value wins over the default, as in ODIS.
    def registry_search(self, search):
        """(value, how) of a RegistrySearch in this prefix's registry files;
        value None when nothing is found or the search is not understood."""
        if not search["root"] or not search["key"]:
            return None, "search not understood (attributes: %s)" % ", ".join(search["attrs"])
        key = search["key"]
        if search["root"] == "HKLM" and not search["win64"] and key.lower().startswith("software\\") \
                and not key.lower().startswith("software\\wow6432node\\"):
            key = "Software\\Wow6432Node\\" + key[len("software\\"):]
        reg = WineReg(os.path.join(self.prefix, "system.reg" if search["root"] == "HKLM" else "user.reg"))
        where = "%s\\%s%s" % (search["root"], key, (" -> " + search["name"]) if search["name"] else "")
        if not reg.has_key(key):
            return None, "%s: not in the prefix" % where
        v = reg.value(key, search["name"])
        if not v:
            return None, "%s: no such value" % where
        return v, "%s: found" % where

    def load_setup_properties(self, root):
        for pr in odis.setup_properties(root):
            name = pr["name"].lower()
            if name in self.vars:
                self.log("var    %%%s%% from setup.xml ignored: already %s" % (pr["name"], self.vars[name]))
                continue
            value, notes = pr["default"], []
            for search in pr["searches"]:
                found, how = self.registry_search(search)
                notes.append(how)
                if found is not None:
                    value = found
                    break
            self.vars[name] = value
            self.image_vars.add(name)
            self.log("var    %%%s%% = %s (setup.xml%s)" % (pr["name"], self.expand(value),
                                                          "; " + "; ".join(notes) if notes else ""))

    # Settings of ODIS's setup dialog, one file per application
    # (SetupRes/locale/<lang>/<app>.xml): CONTENT_PATH, where the Content
    # Center libraries go (DCLibrary64.msi: installLocation
    # %CONTENT_PATH%\Inventor 2027) - "Needed" 3. Used with their defaults,
    # as when nobody changes them in the dialog. A variable no settings file
    # names gets ODIS's default from here.
    UI_DEFAULTS = {"CONTENT_PATH": r"%PROGRAMDATA%\Autodesk"}

    def load_setup_ui_settings(self, img, apps):
        rels = [a for a in apps] + sorted(
            f[4:-4] for f in os.listdir(os.path.join(img.root, "manifest"))
            if f.startswith("app.") and f.endswith(".xml") and f[4:-4] not in apps) \
            if os.path.isdir(os.path.join(img.root, "manifest")) else list(apps)
        # the applications' own files first, then any other settings file
        # of the setup UI (a setting need not sit in its application's file)
        files = [p for p in (odis.setup_ui_settings(img, app, self.a.lang)[0] for app in rels) if p]
        files += [p for p in odis.setup_ui_files(img, self.a.lang) if p not in files]
        # ... and the <Setting name=... defaultVal=...> elements of the image's
        # setup.xml itself, where Inventor 2027 keeps CONTENT_PATH
        if os.path.isfile(os.path.join(img.root, "setup.xml")):
            files.append(os.path.join(img.root, "setup.xml"))
        for path in files:
            found, unnamed = odis.ui_settings_of(path)
            src = os.path.relpath(path, img.root)
            for name, default in found:
                if name.lower() in self.vars:
                    continue
                self.vars[name.lower()] = default
                self.image_vars.add(name.lower())
                self.log("var    %%%s%% = %s (setup UI default, %s)" % (name, self.expand(default), src))
            if unnamed:
                self.log("note   %s: settings without a variable name (not used): %s" % (src, ", ".join(unnamed)))
        for name, default in self.UI_DEFAULTS.items():
            if name.lower() not in self.vars:
                self.vars[name.lower()] = default
                self.image_vars.add(name.lower())
                self.log("var    %%%s%% = %s (ODIS default; no setup UI settings file names it)"
                         % (name, self.expand(default)))

    # --- package types ------------------------------------------------------
    def do_msi(self, s, logname, media=None):
        winlog = r"C:\odis-logs\%s.msi.log" % os.path.splitext(logname)[0]
        if not self.a.dry_run:
            os.makedirs(os.path.join(self.c, "odis-logs"), exist_ok=True)
        extra = {"media_root": media} if media else None
        argv = ["wine", "msiexec", "/i", (media + "\\" + s["file"].replace("/", "\\"))
                if media else self.media(s["file"]), "/qn", "/norestart", "/l*v", winlog]
        params = self.expand(s["params"], extra, s)
        self.warn_unknown_params(s, params)
        argv += win_split(params)
        # Autodesk MSIs have the launch condition "ADSK_ODIS_SETUP OR Installed"
        # ("needs to be run from Setup.exe"); ODIS sets this property.
        argv.append("ADSK_ODIS_SETUP=1")
        dropped, options = [], []
        own = {k.lower() for k in (s.get("properties") or {})}
        for k, v in s["msiProperties"].items():
            # a value that is one of the image's setup options (DC_GOST,
            # STANDALONE_LP from setup.xml): Windows' command lines show that
            # ODIS does not pass such properties (2026-11-16, run 3)
            refs = [n for n in VARIABLE.findall(v) if n.lower() in self.image_vars and n.lower() not in own]
            if refs:
                options.append("%s (%s)" % (k, ", ".join("%%%s%%" % n for n in refs)))
                continue
            v = self.expand(v, extra, s)
            if "%" not in v:
                argv.append("%s=%s" % (k, v))
            else:
                # values only ODIS's dialog fills in; Windows' command line
                # for InvPrivate.msi shows that ODIS does not pass them either
                dropped.append("%s (%s)" % (k, ", ".join("%%%s%%" % x for x in unknown_variables(v)) or v))
        if dropped:
            self.log("      MSI properties left out (unknown variable): %s" % ", ".join(dropped))
        if options:
            self.log("      MSI properties left out (setup options, ODIS does not pass them): %s" % ", ".join(options))
        # ODIS's standard properties on every MSI command line (Windows'
        # logs) - "Needed" 8: no restore point and less costing
        # (MSIFASTINSTALL=7), never a reboot, and each part kept out of
        # Programs and Features (ARPSYSTEMCOMPONENT=1; the product gets one
        # entry of its own from ODIS). A value the manifest gives wins.
        given = {a.split("=", 1)[0].upper() for a in argv[8:] if "=" in a}
        for k, v in ODIS_MSI_PROPERTIES:
            if k not in given:
                argv.append("%s=%s" % (k, v))
        # ODIS passes the package's install location to every MSI that has
        # one (Windows' logs: InvPrivate.msi, InvPrivateLoc.msi,
        # DCLibrary64.msi, Autodesk Genuine Service.msi) - "Needed" 4 - and
        # %INSTALL_DEST% to every MSI without one (adsk-hive-host.msi, cer.msi,
        # AceInvAddIn-ca.msi: C:\Program Files\Autodesk; installdir-check.py,
        # 2026-11-16).
        given = {a.split("=", 1)[0].upper() for a in argv[8:] if "=" in a}
        if "INSTALLDIR" not in given:
            raw = s.get("installLocation") or "%INSTALL_DEST%"
            loc = self.expand(raw, extra, s)
            unknown = unknown_variables(loc)
            if unknown:
                self.log("      WARN INSTALLDIR not passed: unknown %s in installLocation %s - the MSI uses "
                         "its own default folder" % (", ".join("%%%s%%" % v for v in unknown), raw))
            else:
                argv.append("INSTALLDIR=" + loc)
        rc = self.run_windows_installer(argv, logname, msi=True)
        return self.installer_succeeded(rc)

    def installer_succeeded(self, rc):
        if rc in REBOOT_CODES:
            self.log("        OK (%d): %s" % (rc, REBOOT_CODES[rc]))
        return rc == 0 or rc in REBOOT_CODES

    def run_windows_installer(self, argv, logname, *, msi=False):
        """Run an installer from a batch file so cmd waits for it and
        records all 32 bits of ERRORLEVEL before returning to Linux."""
        show = " ".join(shlex.quote(x) for x in argv)
        if self.a.dry_run:
            return self.run(argv, logname)
        if any("\n" in arg or "\r" in arg for arg in argv[1:]):
            raise ValueError("newline in Windows installer command")
        # Use the Unicode environment for the command line. cmd expands the
        # variable once, so literal percent signs in arguments stay literal.
        # msiexec's NAME="value" form also survives the batch file unchanged.
        command = " ".join(cmd_arg(arg, msi) for arg in argv[1:])
        env = dict(self.env, INV_ODIS_INSTALLER_COMMAND=command)
        logs = os.path.join(self.c, "odis-logs")
        os.makedirs(logs, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="run-", dir=logs) as folder:
            win = r"C:\odis-logs" + "\\" + os.path.basename(folder)
            batch = os.path.join(folder, "install.cmd")
            status = os.path.join(folder, "status.txt")
            with open(batch, "w", encoding="ascii", newline="\r\n") as out:
                out.write(
                    '@echo off\n'
                    'setlocal DisableDelayedExpansion\n'
                    'set "ERRORLEVEL="\n'
                    '%INV_ODIS_INSTALLER_COMMAND%\n'
                    'set "INV_ODIS_INSTALLER_RC=%ERRORLEVEL%"\n'
                    '> "' + win + '\\status.txt" echo %INV_ODIS_INSTALLER_RC%\n'
                    'exit /b %INV_ODIS_INSTALLER_RC%\n'
                )
            return self.run(["wine", "cmd", "/d", "/c", win + r"\install.cmd"], logname,
                            show=show, env=env, windows_status=status)

    def warn_unknown_params(self, s, params):
        """A package's install parameters cannot be left out; say which
        variables go to the installer unexpanded."""
        unknown = unknown_variables(params)
        if unknown:
            self.log("      WARN install parameters of %s keep unknown %s: %s"
                     % (s["name"], ", ".join("%%%s%%" % v for v in unknown), params))

    def log_unrun_actions(self, s):
        """Custom actions of a type this installer never runs (it runs
        preInstall and postInstall), listed so that nothing is dropped
        silently."""
        for act in s["actions"]:
            if act["type"] not in ("preInstall", "postInstall"):
                self.log("      skip action %s %s %s: action type not run by this installer"
                         % (act["type"], act["path"] or "", act["params"]))

    def do_msp(self, s, logname, media=None):
        """Update patch for an installed product (msiexec finds the target)."""
        winlog = r"C:\odis-logs\%s.msp.log" % os.path.splitext(logname)[0]
        if not self.a.dry_run:
            os.makedirs(os.path.join(self.c, "odis-logs"), exist_ok=True)
        patch = (media + "\\" + s["file"].replace("/", "\\")) if media else self.media(s["file"])
        # Windows Installer reinstalls the features a patch touches on its
        # own; Wine's MsiApplyPatch only adds PATCH=... - without REINSTALL
        # every component stays "no change", nearly all files are skipped
        # and the old DLLs remain next to the new Inventor.exe (it then dies
        # at start with 0xc06d007f, a missing delay-load import).
        rc = self.run_windows_installer(
            ["wine", "msiexec", "/p", patch, "/qn", "/norestart", "/l*v", winlog,
             "REINSTALL=ALL", "REINSTALLMODE=omus", "ADSK_ODIS_SETUP=1"], logname, msi=True)
        return self.installer_succeeded(rc)

    def do_exe(self, s, logname, media=None):
        exe = (media + "\\" + s["file"].replace("/", "\\")) if media else self.media(s["file"])
        extra = {"media_root": media} if media else None
        params = self.expand(s["params"], extra, s)
        self.warn_unknown_params(s, params)
        argv = ["wine", exe] + win_split(params)
        rc = self.run_windows_installer(argv, logname)
        if rc == 250 and quirk_key(s) == "adsklicensing":
            # Some filesystems cannot represent the installer's NTFS junction.
            # Repair only this diagnosed failure, then rerun the vendor installer
            # so its remaining service/registration actions still execute.
            installer_log = self.unix(r"C:\users\%s\AppData\Local\Temp\AdskLicensing-install.log" % USER)
            try:
                with open(installer_log, encoding="utf-8", errors="replace") as f:
                    details = f.read()
            except OSError:
                details = ""
            if ("Error code=LIC-INST-ERROR-250." in details and
                    "Creating 'Current' link to" in details and
                    glob.glob(self.unix(QUIRKS["adsklicensing"][1]))):
                self.log("        licensing junction failed; repairing links and retrying once")
                if not self.finish_licensing():
                    return False
                rc = self.run_windows_installer(argv, "retry-" + logname)
                if rc == 69009471:
                    with open(installer_log, encoding="utf-8", errors="replace") as f:
                        details = f.read()
                    if ("Error code=LIC-INST-ERROR-69009471." in details and
                            "Starting Windows service during installation-skip workflow failed" in details and
                            "(error code 1053)" in details):
                        self.log("        licensing registered; Wine cannot report the service as running")
                        return self.finish_licensing()
        if self.installer_succeeded(rc):
            return True
        # Inventor 2027.2's 10.0.0 runtime declines to downgrade 10.0.9.
        # An unrelated package reporting 1638 still needs investigation.
        if rc == 1638 and s.get("display", "").startswith(".NET Windows Desktop Runtime "):
            self.log("        OK (1638): a newer .NET Desktop Runtime is already installed")
            return True
        # The 2027.2 update returned this code with WebView2 already in the prefix.
        if (rc == 0x8004090D and s.get("display") == "Microsoft Edge WebView2 Runtime Installer"
                and ntpath.basename(exe).lower() == "microsoftedgewebview2runtimeinstallerx64.exe"):
            version = self.installed_webview2_version()
            if version is not None:
                self.log("        OK (0x8004090D): WebView2 runtime already installed (%s)" % version)
                return True
        q = QUIRKS.get(quirk_key(s))
        if q and rc in q[0] and glob.glob(self.unix(q[1])):
            self.log("        known Wine quirk for %s, files are installed - finishing it"
                     % (s.get("display") or s["name"]))
            return getattr(self, q[2])() if len(q) > 2 else True
        return False

    def finish_licensing(self):
        # Declarative builders may store Wine reparse records as sidecar files.
        # Normalize them before this native filesystem repair inspects the links.
        normalizer = self.env.get("INV_NORMALIZE_REPARSE")
        if normalizer:
            subprocess.check_call([normalizer, self.prefix], env=self.env)
        base = self.unix(r"C:\Program Files (x86)\Common Files\Autodesk Shared\AdskLicensing")
        vers = sorted((d for d in os.listdir(base)
                       if d[:1].isdigit() and os.path.isdir(os.path.join(base, d))),
                      key=lambda v: [int(x) for x in v.split(".") if x.isdigit()])
        if not vers:
            return False
        ver = vers[-1]
        with open(os.path.join(base, "version.ini"), "w", newline="\r\n") as f:
            f.write("[General]\nversion=%s\n" % ver)
        # Plain relative symlinks, like the junctions look on an NTFS mount.
        # Wine follows them; its own reparse-point version ("Current?") does
        # not resolve from Linux, so replace it.
        for name, target in (("Current", ver), ("CurrentSDK", ver + "/AdskLicensingSDK")):
            for junk in (name, name + "?"):
                p = os.path.join(base, junk)
                if os.path.islink(p) or os.path.isfile(p):
                    os.remove(p)
                elif os.path.isdir(p):
                    os.rmdir(p)   # empty placeholder; never delete real content
            # Recent licensing payloads omit the old standalone SDK directory.
            if os.path.isdir(os.path.join(base, target)):
                os.symlink(target, os.path.join(base, name))
        self.log("        version.ini (%s) and available Current links written" % ver)
        return True

    def target_dir(self, s):
        loc = self.expand(s.get("installLocation") or "", step=s)
        if not loc or "%" in loc:
            raise RuntimeError("no usable installLocation (%r) for %s" % (s.get("installLocation"), s["name"]))
        return self.unix(loc)

    def do_zip(self, s, logname, path):
        dest = self.target_dir(s)
        self.log("      unzip -> %s" % dest)
        if not self.a.dry_run:
            os.makedirs(dest, exist_ok=True)
            with zipfile.ZipFile(path) as z:
                z.extractall(dest)
        return True

    def do_7z(self, s, logname, path):
        dest = self.target_dir(s)
        sevenzip = shutil.which("7zz") or shutil.which("7z") or shutil.which("7za")
        if not sevenzip:
            raise RuntimeError("7z not found - install the 7zip (Arch) / p7zip-full (Debian) package")
        return self.run([sevenzip, "x", "-y", "-o" + dest, path], logname) == 0

    def adix_entries(self, s, path):
        """What an ADIX package holds: (identity, [(member, Windows path,
        reader)], registry hives [(member, reader)], dropped members,
        mapper). The Windows path is where ODIS puts the file (VFS folder,
        then the package's InstallPathMappings: AceInvAddIn's VFS folder
        Program Files\\Autodesk\\AutoCAD 2027 belongs in Inventor's folder).
        identity: the package's Identity Name from AppxManifest.xml, the
        same for every version of the package; else the manifest's name."""
        mapper = odis.PathMapper(s.get("pathMappings"), lambda v: self.expand(v, step=s))
        files, regs, dropped, identity = [], [], [], None
        if os.path.isdir(path):
            members = []
            for d, _, fs in os.walk(path):
                for fn in fs:
                    full = os.path.join(d, fn)
                    members.append((os.path.relpath(full, path), lambda full=full: open(full, "rb").read()))
            z = None
        else:
            z = zipfile.ZipFile(path)
            members = [(i.filename, lambda i=i: z.read(i)) for i in z.infolist() if not i.is_dir()]
        for name, read in members:
            parts = urllib.parse.unquote(name).replace("\\", "/").split("/")
            if len(parts) == 1 and parts[0].lower() in ADIX_META:
                if parts[0].lower().endswith(".dat"):
                    regs.append((parts[0], read))
                elif parts[0].lower() == "appxmanifest.xml":
                    m = re.search(rb'<Identity\b[^>]*\bName="([^"]+)"', read())
                    identity = m.group(1).decode("utf-8", "replace") if m else None
                continue
            if parts[0] != "VFS" or len(parts) < 3 or not parts[-1]:
                if parts[-1]:
                    dropped.append("/".join(parts))
                continue
            base = VFS.get(parts[1].lower())
            if base is None:
                self.log("      WARN unknown VFS folder %r - skipped %s" % (parts[1], name))
                continue
            win = "C:\\" + "\\".join([base.replace("/", "\\")] + parts[2:])
            files.append((name, mapper.map(win), read))
        return identity or s["name"], files, regs, dropped, mapper

    def do_adix(self, s, logname, path):
        """ADIX = Autodesk's MSIX-style package: VFS/<KnownFolder>/... files."""
        written = 0
        identity, files, regs, dropped, mapper = self.adix_entries(s, path)
        identity = self.adix_key(identity, s)
        # files of this package's installed version: an update replaces
        # them, as Windows replaces the package - no version check, no
        # "shared file" line (2027.2 logged 1 685 of them)
        own = {w.lower() for w in (self.read_adix_records().get(identity) or {}).get("files", [])}
        for name, win, read in files:
            dst = self.unix(win)
            if os.path.isfile(dst) and win.lower() not in own and not self.keep_or_replace(dst, read):
                written += 1
                continue
            if not self.a.dry_run:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as f:
                    f.write(read())
            written += 1
        self.log("      %d files %s" % (written, "to place (dry run)" if self.a.dry_run else "placed"))
        for prefix, src, target in mapper.rules:
            self.log("      path mapping %s -> %s: %d files" % (src, target, mapper.used.get(src, 0)))
        for src, dst in mapper.unread:
            self.log("      WARN path mapping %s -> %s not understood - files stay where the package's VFS puts them"
                     % (src, dst))
        # Files outside VFS/ that are not the package's metadata (InvCore's
        # SharedComponents.json): nothing tells where Windows puts them, so
        # they are listed, not guessed - "Needed" 7
        if dropped:
            self.log("      not installed (outside VFS, not package metadata): %s"
                     % ", ".join(sorted(dropped, key=str.lower)))
        self.replace_adix_record(identity, s, [w for _, w, _ in files], logname)
        for hive, read in regs:
            if not self.a.dry_run:
                with open(os.path.join(self.logdir, "%s-%s" % (s["name"], hive)), "wb") as f:
                    f.write(read())
            if not self.import_hive(s, os.path.join(self.logdir, "%s-%s" % (s["name"], hive)), logname):
                return False
        return written > 0

    # --- files of the installed ADIX packages ------------------------------
    # On Windows an ADIX update replaces the package: files of the old
    # version that the new one does not have are removed (2027.2: 43 in
    # Inventor 2027\Bin - DevExpress v25.1, AutodeskAssistant - and 173
    # iLogic Codeblocks scripts in ProgramData; compare-reference, "removed
    # by the install on Windows"). Unpacking the new version over the old
    # one left them. So the installer keeps the list of files it placed per
    # package (<prefix>/.inventor-on-linux/adix/<identity>.json) and, when
    # another version of the same package comes, removes what the new one
    # no longer has - but never a file another package's list still holds.
    def adix_record_dir(self):
        return os.path.join(self.prefix, ".inventor-on-linux", "adix")

    def adix_record_path(self, identity):
        # A plain identity keeps the file name lists always had (other
        # characters as "_"). A "<identity>#<name>" key is percent-encoded
        # instead: its name holds "%", which the plain form never has, and
        # two such keys never share a file (#43 review: "Autodesk.Revit.Ext#
        # RVTONLY" and a package named "Autodesk.Revit.Ext_RVTONLY").
        if "#" in identity:
            name = urllib.parse.quote(identity, safe="")
        else:
            name = re.sub(r"[^A-Za-z0-9._-]", "_", identity)
        return os.path.join(self.adix_record_dir(), name + ".json")

    def adix_key(self, identity, s, records=None):
        """The key of a package's file list. Usually the AppxManifest
        identity, which stays the same across a package's versions. But
        Revit 2027.4 has several packages with the same identity
        (Autodesk.Revit.Ext: "Core Extension Package Component" and
        "Core-RVT Package Component", the same version, into the same
        folder): taken for versions of one package, each removed the
        other's files (3328, Revit.exe among them). A list another
        package of the manifest wrote stays its own; this one is kept
        under "<identity>#<manifest name>"."""
        if records is None:
            records = self.read_adix_records()
        name = s["name"]
        own = "%s#%s" % (identity, name)
        if own in records:
            return own
        old = records.get(identity)
        if old is None:
            return identity
        if "name" in old:
            same = old["name"] == name
        else:
            # A list written before the name was kept: only the same
            # display name shows it is this package's. Another version
            # alone is no evidence - a sibling of another version would
            # take the list and remove its files (#43 review). An update
            # whose display name changed then keeps the old version's
            # files: left over, not lost.
            same = old.get("package") == (s.get("display") or name)
        return identity if same else own

    def read_adix_records(self):
        out = {}
        for p in glob.glob(os.path.join(self.adix_record_dir(), "*.json")):
            try:
                with open(p) as f:
                    rec = json.load(f)
                out[rec["identity"]] = rec
            except (OSError, ValueError, KeyError):
                continue
        return out

    def write_adix_record(self, identity, s, files):
        if self.a.dry_run:
            return
        os.makedirs(self.adix_record_dir(), exist_ok=True)
        with atomic_text(self.adix_record_path(identity)) as f:
            json.dump({"identity": identity, "name": s["name"], "package": s.get("display") or s["name"],
                       "version": s.get("version", ""), "files": sorted(set(files), key=str.lower)}, f, indent=0)

    def replace_adix_record(self, identity, s, files, logname):
        records = self.read_adix_records()
        old = records.get(identity)
        if old is not None:
            now = {w.lower() for w in files}
            others = {w.lower() for i, r in records.items() if i != identity for w in r.get("files", [])}
            stale = [w for w in old.get("files", []) if w.lower() not in now and w.lower() not in others]
            # the file where the package put it, or the copy the prefix
            # setup moved aside (Addins.disabled, *.disabled)
            found = []
            for w in stale:
                src = self.unix(w)
                if not os.path.lexists(src):
                    src = disabled_copy(src)
                if src:
                    found.append((w, src))
            if found:
                self.move_stale_files(identity, old, found, logname)
        self.write_adix_record(identity, s, files)

    def move_stale_files(self, identity, old, found, logname):
        """Files of the old version that the new one does not have go out of
        their place - into a backup, not deleted: 173 of 2027.2's 216 are
        iLogic Codeblocks scripts in ProgramData, which users can edit, and
        what Windows does with an edited one was not seen. The backup is
        <prefix>/.inventor-on-linux/removed-by-update/<identity>-<old
        version>/ with each file's path under drive_c, like the migrations'
        backups. A file that cannot be moved is a warning; the rest go on."""
        label = re.sub(r"[^A-Za-z0-9._-]", "_", "%s-%s" % (identity, old.get("version") or "unknown"))
        backup = os.path.join(self.prefix, ".inventor-on-linux", "removed-by-update", label)
        shown = os.path.relpath(backup, self.prefix)
        what = "%s %s" % (old.get("package") or identity, old.get("version") or "")
        if self.a.dry_run:
            self.log("      would move %d files of %s that this version no longer has (as Windows does) to %s"
                     % (len(found), what, shown))
            for w, src in found[:20]:
                self.log("        %s" % self.win_path(src))
            if len(found) > 20:
                self.log("        ... %d more" % (len(found) - 20))
            return
        listfile = os.path.splitext(logname)[0] + "-removed.txt"
        moved = []
        for w, src in found:
            dst = os.path.join(backup, os.path.relpath(src, self.c))
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.move(src, dst)
                moved.append(src)
            except OSError as e:
                self.log("      WARN could not move %s to the backup: %s - left in place" % (self.win_path(src), e))
        os.makedirs(self.logdir, exist_ok=True)
        with open(os.path.join(self.logdir, listfile), "w") as f:
            f.write("".join(self.win_path(p) + "\n" for p in moved))
        self.log("      moved %d files of %s that this version no longer has (as Windows does) to %s - list in %s"
                 % (len(moved), what, shown, listfile))
        self.remove_empty_dirs(moved)

    def win_path(self, unix_path):
        return "C:\\" + os.path.relpath(unix_path, self.c).replace("/", "\\")

    def remove_empty_dirs(self, removed):
        """Folders the moved files leave empty (AutodeskAssistant\\en-US,
        AutodeskAssistant), never above C:\\<folder>\\<folder>."""
        dirs = sorted({os.path.dirname(p) for p in removed}, key=len, reverse=True)
        for d in dirs:
            try:
                while os.path.relpath(d, self.c).count(os.sep) >= 2 and os.path.isdir(d) and not os.listdir(d):
                    os.rmdir(d)
                    d = os.path.dirname(d)
            except OSError:
                continue

    def record_installed_adix(self, s, img):
        """A package installed before the installer kept file lists (or by
        an earlier run): record its list from the package itself, without
        unpacking, so that its next version can remove what it drops."""
        if s["type"] != "ADIX" or self.a.dry_run:
            return
        path = img.find(s["file"])
        if not path:
            return
        try:
            identity, files, _, _, _ = self.adix_entries(s, path)
        except (OSError, zipfile.BadZipFile):
            return
        identity = self.adix_key(identity, s)
        rec = self.read_adix_records().get(identity)
        if rec is None:
            self.write_adix_record(identity, s, [w for _, w, _ in files])
        elif version_key(s.get("version")) > version_key(rec.get("version")):
            # an update installed before the lists existed, now run again
            # after its base image (install.sh BASE UPDATE): remove what the
            # base had and the update dropped. Never for an older version:
            # the base image run again on an updated prefix changes nothing.
            self.replace_adix_record(identity, s, [w for _, w, _ in files], "%s.log" % s["name"])

    def keep_or_replace(self, dst, read):
        """A file of this package is already in the prefix (another package
        put it there, e.g. the seven DWG TrueView files in Common
        Files\\Autodesk Shared): True to write ours. Same content: nothing
        to do. Otherwise the higher file version stays, as Windows
        Installer's file versioning rules keep it for an MSI package - so
        the result does not depend on the order of the packages; without
        versions ours replaces it. Every such file is logged."""
        new = read()
        with open(dst, "rb") as f:
            old = f.read()
        if old == new:
            return False
        ov, nv = pe_file_version(old), pe_file_version(new)
        rel = os.path.relpath(dst, self.c)
        fmt = lambda v: ".".join(map(str, v)) if v else "no version"
        keep = ov is not None and nv is not None and ov > nv
        self.log("      shared file %s: in the prefix %s, %d bytes; this package %s, %d bytes - %s"
                 % (rel, fmt(ov), len(old), fmt(nv), len(new),
                    "kept the newer one in the prefix" if keep else "replaced"))
        return not keep

    def import_hive(self, s, path, logname):
        """Registry.dat of an ADIX package -> .reg -> wine regedit."""
        if self.a.dry_run:
            return True
        tokens = {}
        for src, dst in (s.get("pathMappings") or {}).items():
            tokens[src] = self.expand(dst, step=s)
        try:
            with open(path, "rb") as f:
                text = regf.to_reg(f.read(), tokens)
        except (ValueError, IndexError, struct.error) as e:
            self.log("      ERROR can't read %s: %s" % (os.path.basename(path), e))
            return False
        keys = text.count("\r\n[")
        os.makedirs(os.path.join(self.c, "odis-logs"), exist_ok=True)
        name = os.path.splitext(os.path.basename(path))[0] + ".reg"
        with open(os.path.join(self.c, "odis-logs", name), "w", encoding="utf-16", newline="") as f:
            f.write(text)
        rc = self.run(["wine", "regedit", "/S", "C:\\odis-logs\\" + name], logname)
        self.log("      registry: %d keys from %s imported" % (keys, os.path.basename(path)))
        return rc == 0

    def do_actions(self, s, logname, media=None, kinds=("preInstall", "postInstall")):
        ok = True
        for act in s["actions"]:
            if act["type"] not in kinds:
                continue
            path = act["path"] or ""
            if "%INSTALLERPATH%" in path or "Installer.exe" in path:
                ok = self.nested_bundle(act, logname, s) and ok
                continue
            extra = {"install_source": media} if media else None
            exe = self.expand(path, extra, s)
            params = self.expand(act["params"], extra, s)
            # a variable nobody filled in: Windows would get the program or
            # its parameters right; passing the text on runs it wrongly
            # (InvAcNGEN.exe with %INV_INSTALL_PATH%Bin) - "Needed" 6
            unknown = unknown_variables(exe) + [v for v in unknown_variables(params) if v not in unknown_variables(exe)]
            if unknown or "%" in exe:
                self.log("      WARN skip action %s %s %s: unknown %s" % (
                    act["type"], path, act["params"],
                    ", ".join("%%%s%%" % v for v in unknown) or "variable in the path"))
                continue
            rc = self.run(["wine", exe.replace("/", "\\")] + win_split(params), logname, timeout=ACTION_TIMEOUT)
            if rc != 0:
                self.log("      WARN %s action returned %d" % (act["type"], rc))
        return ok

    def nested_bundle(self, act, logname, step):
        """ODIS action that installs another bundle (e.g. Shared Components)."""
        args = win_split(self.expand(act["params"], step=step))
        opt = {args[i]: args[i + 1] for i in range(len(args) - 1) if args[i].startswith("--")}
        if opt.get("--install_mode") != "install" or "--mount_point" not in opt:
            return True
        mount = opt["--mount_point"]
        self.log("      nested bundle in %s" % mount)
        if self.a.dry_run:
            return True
        img = odis.Image(self.unix(mount))
        manifest = os.path.relpath(self.unix(opt["--manifest"]), img.root)
        steps, skipped, missing = odis.plan_bundle(img, manifest, self.a.lang)
        for n, why in skipped:
            self.log("        skip %s: %s" % (n, why))
        for n, rel, chain in missing:
            self.log("        MISSING manifest %s (%s)" % (rel, chain))
        ok = not missing
        for i, sub in enumerate(steps, 1):
            # the inner manifests use the outer package's properties
            # (e.g. ASC_BASE_PATH from pkg.asc.xml)
            sub["properties"] = dict(step.get("properties") or {}, **(sub.get("properties") or {}))
            ok = self.install_step(sub, "%s-sub%02d" % (os.path.splitext(logname)[0], i), img, mount) and ok
        return ok

    # --- driver -------------------------------------------------------------
    def installed_webview2_version(self):
        runtime = os.path.join(self.c, "Program Files (x86)", "Microsoft", "EdgeWebView",
                               "Application", "*", "msedgewebview2.exe")
        for path in sorted(glob.glob(runtime), reverse=True):
            if os.path.isfile(path):
                return os.path.basename(os.path.dirname(path))
        return None

    def use_preinstalled_webview2(self, step):
        if not self.a.preinstalled_webview2 or step["name"].lower() != "webview2":
            return False
        if self.installed_webview2_version() is None:
            raise RuntimeError("--preinstalled-webview2 requires msedgewebview2.exe in the prefix")
        self.log("      using the preinstalled WebView2 runtime")
        return True

    def install_step(self, s, tag, img, media=None):
        self.log("  -> %s %s %s" % (s["type"], s["display"], s["version"]))
        path = img.find(s["file"])
        if not path:
            self.log("     ERROR %s not in image" % s["file"]); return False
        logname = tag + ".log"
        self.log_unrun_actions(s)
        try:
            if self.use_preinstalled_webview2(s):
                return True
            return self._install(s, logname, path, media)
        except Exception as e:  # noqa: BLE001 - report and stop cleanly
            self.log("     ERROR %s: %s" % (type(e).__name__, e))
            return False

    def _install(self, s, logname, path, media):
        t = s["type"]
        # preInstall actions run before the package, postInstall after it.
        # Order matters: ADP Desktop SDK's "InstallCustomAction action=pre"
        # removes its install folder (an older version), so running it after
        # unpacking deleted the fresh AdpDesktopSDK\bin (AdpSDKCore.dll etc.).
        pre = lambda: self.do_actions(s, logname, media, ("preInstall",))
        post = lambda: self.do_actions(s, logname, media, ("postInstall",))
        if self.a.dry_run and t in ("ZIP", "7Z"):
            self.log("      unpack %s (%s)" % (s["file"], t))
            return self.do_actions(s, logname, media)
        if t == "MSI":
            ok = self.do_msi(s, logname, media)
        elif t == "MSP":
            ok = self.do_msp(s, logname, media)
        elif t == "EXE":
            ok = pre() and self.do_exe(s, logname, media) and post()
        elif t == "ZIP":
            ok = pre() and self.do_zip(s, logname, path) and post()
        elif t == "7Z":
            # e.g. Shared Components' asc-install-helper-tool runs
            # ASCRegistryTool.exe --registry set afterwards
            ok = pre() and self.do_7z(s, logname, path) and post()
        elif t == "ADIX":
            # e.g. REX Framework registers REX.exe (/RegServer) afterwards
            ok = pre() and self.do_adix(s, logname, path) and post()
        else:
            self.log("     WARN don't know how to install type %s - skipped" % t); return True
        if not ok:
            self.log("     FAILED - see %s" % os.path.join(self.logdir, logname))
        return ok

    # Applications of the image (manifest/app.<name>.xml) that ODIS installs
    # by default: all of them - Inventor, the Content Center libraries
    # (dclibrary, about 7.5 GB), DWG TrueView (dwgtrueview), the Electrical
    # Catalog Browser (aceinvaddin) - "Needed" 5. In APP_ORDER, then the
    # rest in name order; each can be left out.
    # app.<name>.ui.xml (inventor.ui) describes the setup's UI, not an
    # application.
    # Order: DWG TrueView first - on Windows its package finished before
    # RealDWG Shared, InvCoreLP and InvCore (times of their logs in the
    # capture, 07:49:59 / :50:00 / :50:01 / :50:03), and those, installed
    # after it, decided which copy of the shared files stays (Common
    # Files\Autodesk Shared, AIGDT___.TTF, AMGDT___.ttf: Windows has theirs).
    APP_ORDER = ("dwgtrueview", "inventor", "dclibrary")
    # Applications ODIS installs that stay out by default for now, with the
    # reason; --include-app NAME installs one. Empty: the Electrical Catalog
    # Browser (aceinvaddin) was here until the prefix got tar.exe
    # (2026-11-16; docs/installer-completeness-review.md, run 2).
    DEFAULT_OFF = {}
    APP_TITLES = {"dclibrary": "Content Center libraries", "dwgtrueview": "DWG TrueView",
                  "aceinvaddin": "Electrical Catalog Browser"}

    def choose_apps(self, img):
        """(apps to install, [(app, why) left out]) for a product image."""
        mdir = os.path.join(img.root, "manifest")
        names = sorted(f[4:-4] for f in os.listdir(mdir) if f.startswith("app.") and f.endswith(".xml")) \
            if os.path.isdir(mdir) else []
        if self.a.app:
            return list(self.a.app), [(n, "not asked for (--app)") for n in names if n not in self.a.app]
        no = {n.lower() for n in (self.a.no_app or [])}
        include = {n.lower() for n in (getattr(self.a, "include_app", None) or [])}
        if self.a.no_content:
            no.add("dclibrary")
        for n in sorted(no - {x.lower() for x in names}):
            self.log("WARN   --no-app %s: no manifest/app.%s.xml in this image" % (n, n))
        apps, left = [], []
        for n in sorted(names, key=lambda n: (self.APP_ORDER.index(n) if n in self.APP_ORDER
                                               else len(self.APP_ORDER), n)):
            if n.lower().endswith(".ui"):
                left.append((n, "the setup's UI description, not an application"))
            elif n.lower() in no:
                left.append((n, "left out (%s)" % ("--no-content" if n == "dclibrary" and self.a.no_content
                                                   else "--no-app " + n)))
            elif n.lower() in self.DEFAULT_OFF and n.lower() not in include:
                left.append((n, "off by default: %s - install it with --include-app %s"
                             % (self.DEFAULT_OFF[n.lower()], n)))
            else:
                apps.append(n)
        return apps, left

    def main(self):
        img = odis.Image(self.image)
        kind = odis.image_kind(self.image)
        if kind == "update":
            upi, name = odis.bundle_id(self.image)
            self.key_prefix = "update%s:" % upi
            steps, skipped, missing = odis.plan_bundle(img, odis.bundle_manifest(self.image), self.a.lang)
            if not self.product_steps_done():
                sys.exit("no Inventor installed in %s yet - install the product image first" % self.prefix)
            self.restore_originals()
        else:
            self.key_prefix = ""
            apps, left_out = self.choose_apps(img)
            steps, skipped, missing = odis.plan(img, apps, self.a.lang, extra=self.a.extra)
            # .NET Framework 4.8 (DWG TrueView depends on it) has its own step
            # after the packages - run by the plan, under wine-mono it would
            # exit 0 and install nothing
            for st in [x for x in steps if x["display"] == self.DOTNET48]:
                steps.remove(st)
                skipped.append((st["name"], "installed by the .NET Framework 4.8 step after the packages"))
        if missing:
            for n, rel, chain in missing:
                print("missing manifest %s (needed by %s)" % (rel, chain))
            sys.exit(1)
        self.prepare()
        if kind != "update" and not self.install_bsdtar():
            self.log("\nStopped at the tar.exe step. Fix it and rerun the same command to continue.")
            sys.exit(1)
        only = {int(x) for x in self.a.only.split(",")} if self.a.only else None
        done = self.state()
        self.log("image  %s\nprefix %s\nlogs   %s" % (self.image, self.prefix, self.logdir))
        if kind != "update":
            self.log("apps   %s" % ", ".join(apps))
            for app, why in left_out:
                self.log("skip   app %s: %s" % (app, why))
        self.load_setup_properties(self.image)
        if kind != "update":
            self.load_setup_ui_settings(img, apps)
        for n, why in skipped:
            self.log("skip   %s: %s" % (n, why))
        for i, s in enumerate(steps, 1):
            if (only and i not in only) or i < self.a.start:
                continue
            key = self.key_prefix + s["manifest"]
            if key in done and not self.a.redo:
                self.log("[%2d/%d] %s - already done" % (i, len(steps), s["display"]))
                self.record_installed_adix(s, img)
                continue
            self.log("[%2d/%d] %s" % (i, len(steps), s["display"]))
            t0 = time.time()
            if s["type"] in ("MSI", "MSP"):
                self.licensing_service()
            ok = self.install_step(s, "%02d-%s" % (i, s["name"]), img)
            if ok:
                self.mark_done(key)
                self.log("     done in %ds" % (time.time() - t0))
            elif s["ignoreFailure"]:
                self.log("     failed, but the manifest allows that - continuing")
            else:
                self.stop_licensing_service()
                self.log("\nStopped at step %d. Fix it and rerun the same command to continue." % i)
                sys.exit(1)
        self.stop_licensing_service()
        if kind != "update" and not self.install_dotnet48(img):
            self.log("\nStopped at the .NET Framework 4.8 step. Fix it and rerun the same command to continue "
                     "(or --no-dotnet48 to leave it out).")
            sys.exit(1)
        # Inventor.exe /install 0: only where Inventor is the product (an
        # AutoCAD or Revit prefix has no Inventor.exe to register)
        if kind != "update" and (os.environ.get("INV_PRODUCT") or "inventor") == "inventor":
            self.register_inventor()
        self.log("\nAll steps finished.")

    # --- .NET Framework 4.8 ---------------------------------------------------
    # On Windows, Setup installs the image's .NET Framework 4.8 package
    # (3rdParty/dotNetFramework/48/pkg.dotnet48.xml) as a prerequisite when its
    # condition says the release in HKLM\...\NDP\v4\Full is older. Only DWG
    # TrueView's manifest names it (an external dependency); main() takes it
    # out of the plan, because under Wine wine-mono already claims 4.8: run
    # as a package, the installer exits 0 and installs nothing.
    # Inventor's .NET Framework programs (Anark's 3D PDF corewrapper.exe,
    # AnyCAD's Property Mapping) then run on wine-mono and crash. So, after the
    # product's packages, do what winetricks' dotnet48 verb does and run the
    # image's own installer (docs/arch-hyprland.md, ".NET Framework 4.8").
    DOTNET48 = ".NET Framework Runtime 4.8"

    def wine_output(self, argv, timeout=300):
        """Output (stdout and stderr) of a short wine command, or None.

        Written to a temporary file and returned when the process exits -
        never read from a pipe: a wine call into a stopped prefix starts
        the wineserver and the prefix's services (FlexNet's
        FNPLicensingService64.exe in a 2026 prefix, MicrosoftEdgeUpdate.exe
        /c), which inherit stdout and never exit, so reading a pipe to its
        end waits forever (the .NET Framework 4.0 step hung for 40 minutes
        in a fresh 2026 installation, 2026-11-16). Like run()."""
        try:
            with tempfile.TemporaryFile() as out:
                proc = subprocess.Popen(argv, env=dict(self.env, WINEDEBUG="-all"), stdin=subprocess.DEVNULL,
                                        stdout=out, stderr=subprocess.STDOUT)
                try:
                    proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    self.log("        no exit after %ds, stopping it: %s" % (timeout, " ".join(argv)))
                    proc.kill()
                    proc.wait()
                out.seek(0)
                return out.read().decode("utf-8", "replace")
        except OSError:
            return None

    def reg_query(self, key, value):
        """Data of a registry value in the prefix, or None."""
        out = self.wine_output(["wine", "reg", "query", key, "/v", value])
        if out is None:
            return None
        for line in out.splitlines():
            parts = line.split(None, 2)
            if len(parts) >= 2 and parts[0].lower() == value.lower() and parts[1].startswith("REG_"):
                return parts[2].strip() if len(parts) > 2 else ""
        return None

    def reg(self, *args):
        subprocess.call(["wine", "reg"] + list(args) + ["/f"], env=self.env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def dotnet48_missing(self):
        """What is missing for a working .NET Framework 4.8 (empty: none):
        clr.dll in both Framework folders, Microsoft's mscoree.dll (present,
        not Wine's mono-backed one) in system32 and syswow64, and the
        mscoree=native override."""
        miss = [os.path.join("windows", "Microsoft.NET", fw, "v4.0.30319", "clr.dll")
                for fw in ("Framework64", "Framework")
                if not os.path.isfile(os.path.join(self.c, "windows", "Microsoft.NET", fw, "v4.0.30319", "clr.dll"))]
        for d in ("system32", "syswow64"):
            p = os.path.join(self.c, "windows", d, "mscoree.dll")
            try:
                with open(p, "rb") as f:
                    if b"WINE_MONO_OVERRIDES" in f.read():
                        miss.append("windows/%s/mscoree.dll (Wine's mono one)" % d)
            except OSError:
                miss.append("windows/%s/mscoree.dll" % d)
        if (self.reg_query(r"HKCU\Software\Wine\DllOverrides", "mscoree") or "").lower() != "native":
            miss.append("DllOverrides mscoree=native")
        return miss

    # The 4.8 package is a self-extractor: `wine` returns when it exits,
    # while the Setup.exe it started goes on (first clean installation: back
    # after 41 s, setup still running, no "Final Result" in its log). These
    # are the processes of the setup and its follow-up work; the step waits
    # until none of them has run for a while.
    DOTNET48_PROCS = ("setup.exe", "setuputility.exe", "msiexec.exe", "ngen.exe", "mscorsvw.exe",
                      "dotnetfx48_full_x86_x64.exe")
    DOTNET48_TIMEOUT = 3600
    DOTNET48_QUIET = 20

    def prefix_processes(self):
        """Windows image names (lower case) of the processes running in this
        prefix, from /proc: WINEPREFIX in their environment, the Windows
        path as the first word of their command line."""
        names, want = [], ("WINEPREFIX=" + self.prefix).encode()
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                with open("/proc/%s/environ" % pid, "rb") as f:
                    if want not in f.read().split(b"\0"):
                        continue
                with open("/proc/%s/cmdline" % pid, "rb") as f:
                    first = f.read().split(b"\0")[0].decode("utf-8", "replace")
            except OSError:
                continue
            names.append(first.replace("/", "\\").rsplit("\\", 1)[-1].lower())
        return names

    def wait_for_dotnet48_setup(self):
        """Wait until no setup process of the .NET Framework has been seen for
        DOTNET48_QUIET seconds; False after DOTNET48_TIMEOUT."""
        t0 = last = time.time()
        while True:
            busy = sorted({n for n in self.prefix_processes() if n in self.DOTNET48_PROCS})
            now = time.time()
            if busy:
                last = now
            elif now - last >= self.DOTNET48_QUIET:
                self.log("      setup finished after %ds" % (now - t0))
                return True
            if now - t0 > self.DOTNET48_TIMEOUT:
                self.log("      still running after %ds: %s" % (now - t0, ", ".join(busy)))
                return False
            time.sleep(5)

    def dotnet48_setup_result(self, since):
        """The "Final Result" line of the newest .NET Framework 4.8 setup log
        in the user's Temp folder written after `since`, or None."""
        temp = self.unix(self.vars["temp"])
        logs = [p for p in glob.glob(os.path.join(temp, "Microsoft .NET Framework 4.8 Setup_*.html"))
                if os.path.getmtime(p) >= since - 2]    # file times can be coarser than time.time()
        if not logs:
            return None
        with open(max(logs, key=lambda p: (os.path.getmtime(p), p)), "rb") as f:
            raw = f.read()
        # The setup writes its HTML log in UTF-16 (with a byte order mark)
        if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
            data = raw.decode("utf-16", errors="replace")
        elif b"\x00" in raw[:400]:
            data = raw.decode("utf-16-le", errors="replace")
        else:
            data = raw.decode("utf-8", errors="replace")
        text = re.sub(r"<[^>]+>", " ", data)
        m = re.search(r"Final Result:(.*)", text, re.S)
        if not m:
            return None
        # its value can be on the same line or, after the tags are gone, on
        # the next non-empty one (a table cell)
        value = next((l.strip() for l in m.group(1).splitlines() if l.strip()), "")
        return "Final Result: " + " ".join(value.split())

    NDP_KEY = r"HKLM\Software\Microsoft\NET Framework Setup\NDP"

    def wine_mono_entries(self):
        """GUIDs of the "Wine Mono ..." entries of `wine uninstaller --list`.
        The list goes to stderr ("{GUID}|||Wine Mono Windows Support"), so
        both streams are read."""
        out = self.wine_output(["wine", "uninstaller", "--list"]) or ""
        return [l.split("|", 1)[0].strip() for l in out.splitlines()
                if "|" in l and "Wine Mono" in l.split("|", 1)[1]]

    def remove_wine_mono(self):
        """winetricks' remove_mono: uninstall every Wine Mono entry, drop the
        NDP v3.5/v4 keys, and delete Wine's mono-backed mscoree.dll. The
        keys go always, not only after an uninstall: wine-mono's
        NDP\\v4\\Full (Release 533320, "4.7.03190") left behind makes the
        image's installer see 4.8 as installed and do nothing."""
        found = self.wine_mono_entries()
        for guid in found:
            self.run(["wine", "uninstaller", "--remove", guid], "dotnet48-remove-mono.log")
        for k in ("v3.5", "v4"):
            self.reg("delete", self.NDP_KEY + "\\" + k)
        for d in ("system32", "syswow64"):
            p = os.path.join(self.c, "windows", d, "mscoree.dll")
            try:
                with open(p, "rb") as f:
                    if b"WINE_MONO_OVERRIDES" in f.read():
                        os.remove(p)
                        self.log("      removed Wine's mono mscoree.dll from %s" % d)
            except OSError:
                pass
        self.log("      Wine Mono: %s; NDP v3.5/v4 keys deleted"
                 % ("removed (%d entries)" % len(found) if found else "no uninstall entry"))

    # .NET Framework 4.0, which winetricks' dotnet48 verb installs first
    # (its dotnet40 step): it brings mscoree.dll, which the 4.8 installer
    # does not carry - on Windows 7 and later that is a file of the system.
    # Not in Autodesk's image, so downloaded from Microsoft, pinned like DXVK
    # (URL and SHA-256 as in winetricks), cached in DOWNLOAD_DIR; the Nix
    # build links it there (nix/inventor.nix).
    DOTNET40_FILE = "dotNetFx40_Full_x86_x64.exe"
    DOTNET40_URL = ("https://download.microsoft.com/download/9/5/A/95A9616B-7A37-4AF6-BC36-D6EA96C8DAAE/"
                    + DOTNET40_FILE)
    DOTNET40_SHA256 = "65e064258f2e418816b304f646ff9e87af101e4c9552ab064bb74d281c38659f"

    def fetch_dotnet40(self):
        """Path of the checked .NET 4.0 installer (downloaded once), or None."""
        d = os.environ.get("DOWNLOAD_DIR") or os.path.join(PROJECT, "downloads")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, self.DOTNET40_FILE)
        if not os.path.isfile(path):
            self.log("      downloading %s" % self.DOTNET40_URL)
            if subprocess.call(["curl", "-fL", "--retry", "3", "-o", path + ".part", self.DOTNET40_URL]) != 0:
                self.log("     FAILED - download of the .NET Framework 4.0 installer")
                return None
            os.replace(path + ".part", path)
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != self.DOTNET40_SHA256:
            os.remove(path)
            self.log("     FAILED - %s checksum mismatch (file deleted): %s, expected %s"
                     % (self.DOTNET40_FILE, h.hexdigest(), self.DOTNET40_SHA256))
            return None
        self.log("      %s sha256 verified" % self.DOTNET40_FILE)
        return path

    def run_framework_installer(self, argv, winver, logname):
        """Run a .NET Framework installer as winetricks does: Windows version
        `winver` while it runs (the previous one back afterwards),
        fusion=b, then wait for its setup processes, end the prefix's
        services and set mscoree=native. Returns (exit code, finished)."""
        # Services the prefix starts by itself (FlexNet licensing, Edge
        # update, ...) keep wineserver busy: stop everything before, and after
        # the setup has finished end what it left running, instead of
        # waiting for an idle wineserver that never comes.
        subprocess.call(["wineserver", "-k"], env=self.env)
        old_ver = self.reg_query(r"HKCU\Software\Wine", "Version") or "win10"
        self.reg("add", r"HKCU\Software\Wine", "/v", "Version", "/d", winver)
        overrides = self.env.get("WINEDLLOVERRIDES", "")
        self.env["WINEDLLOVERRIDES"] = (overrides + ";" if overrides else "") + "fusion=b"
        try:
            rc = self.run_windows_installer(argv, logname)
        finally:
            if overrides:
                self.env["WINEDLLOVERRIDES"] = overrides
            else:
                self.env.pop("WINEDLLOVERRIDES", None)
        finished = self.wait_for_dotnet48_setup()
        # what is left now are the prefix's services (they never end)
        subprocess.call(["wineserver", "-k"], env=self.env)
        subprocess.call(["wineserver", "-w"], env=self.env)
        self.reg("add", r"HKCU\Software\Wine\DllOverrides", "/v", "mscoree", "/t", "REG_SZ", "/d", "native")
        self.reg("add", r"HKCU\Software\Wine", "/v", "Version", "/d", old_ver)
        return rc, finished

    def mscoree_missing(self):
        return [m for m in self.dotnet48_missing() if "mscoree.dll" in m]

    def install_dotnet40(self):
        """winetricks' dotnet40 step (after remove_mono): winxp while it runs,
        `/q /c:"install.exe /q"`, mscoree=native, NDP\\v4\\Full Install and
        Version, OnlyUseLatestCLR. Checked by Microsoft's mscoree.dll in
        system32 and syswow64."""
        if not self.mscoree_missing():
            self.log("      .NET Framework 4.0 - mscoree.dll already there")
            return True
        exe = self.fetch_dotnet40()
        if not exe:
            return False
        self.log("      .NET Framework 4.0 (winetricks' dotnet40 step)")
        rc, finished = self.run_framework_installer(["wine", exe, "/q", "/c:install.exe /q"], "winxp",
                                                    "dotnet40.log")
        self.reg("add", self.NDP_KEY + r"\v4\Full", "/v", "Install", "/t", "REG_DWORD", "/d", "1")
        self.reg("add", self.NDP_KEY + r"\v4\Full", "/v", "Version", "/t", "REG_SZ", "/d", "4.0.30319")
        # no CLR selection popup on prefix updates
        for k in (r"HKLM\Software\Microsoft\.NETFramework", r"HKLM\Software\Wow6432Node\.NETFramework"):
            self.reg("add", k, "/v", "OnlyUseLatestCLR", "/t", "REG_DWORD", "/d", "1")
        miss = self.mscoree_missing()
        if not finished:
            miss.append("setup still running after %ds" % self.DOTNET48_TIMEOUT)
        if miss:
            self.log("     FAILED - .NET Framework 4.0 (exit code %d): %s (see %s)"
                     % (rc, "; ".join(miss), os.path.join(self.logdir, "dotnet40.log")))
            return False
        self.log("      .NET Framework 4.0: mscoree.dll in system32 and syswow64")
        return True

    def install_dotnet48(self, img):
        key = "prerequisite:dotnet48"
        if self.a.no_dotnet48:
            self.log("skip   .NET Framework 4.8 (--no-dotnet48)")
            return True
        if not self.a.dry_run and not self.dotnet48_missing():
            self.mark_done(key)
            self.log(".NET Framework 4.8 - already installed (clr.dll, mscoree native)")
            return True
        s = odis.find_package(img, self.DOTNET48, self.a.lang)
        if s is None or not s["present"]:
            self.log("WARN   no %s package in this image - 3D PDF and Import CAD's property mapping "
                     "stay on wine-mono" % self.DOTNET48)
            return True
        self.log(".NET Framework 4.8 (%s, %s, condition %s)" % (s["file"], s["version"], s["condition"] or "-"))
        if self.a.dry_run:
            self.log("      remove Wine Mono; .NET Framework 4.0 (%s, winxp while it runs); "
                     "winver win7 while 4.8 runs: %s %s; mscoree=native; verify clr.dll, mscoree.dll"
                     % (self.DOTNET40_FILE, s["file"], s["params"]))
            return True
        t0 = time.time()
        self.remove_wine_mono()
        # The installer skips itself when this says 4.8 is there (its condition
        # in the manifest), exiting 0 after installing nothing.
        rel = self.reg_query(self.NDP_KEY + r"\v4\Full", "Release")
        if rel is not None or self.wine_mono_entries():
            self.log("     FAILED - wine-mono is still registered (NDP\\v4\\Full Release %s, uninstall entries %s); "
                     "the installer would do nothing" % (rel, self.wine_mono_entries() or "none"))
            return False
        # winetricks' dotnet48 runs dotnet40 first: 4.8 does not bring mscoree.dll
        if not self.install_dotnet40():
            return False
        rc, finished = self.run_framework_installer(
            ["wine", self.media(s["file"])] + win_split(self.expand(s["params"], step=s)), "win7", "dotnet48.log")
        if not self.installer_succeeded(rc) and rc not in s.get("successCodes", []):
            self.log("     installer exit code %d (not one of its success codes) - checking the files anyway" % rc)
        result = self.dotnet48_setup_result(t0)
        self.log("      setup log: %s" % (result or "no Final Result"))
        miss = self.dotnet48_missing()
        if not finished:
            miss.append("setup still running after %ds" % self.DOTNET48_TIMEOUT)
        if not result or "success" not in result.lower():
            miss.append("no successful Final Result in the setup log")
        if miss:
            self.log("     FAILED - .NET Framework 4.8 is not complete: %s (see %s and the setup log in "
                     "the prefix's Temp folder). Delete the prefix and install again, or rerun the same "
                     "command: the step starts over (NDP keys removed, installer run again)."
                     % ("; ".join(miss), os.path.join(self.logdir, "dotnet48.log")))
            return False
        self.mark_done(key)
        self.log("     done in %ds (clr.dll in Framework64 and Framework, mscoree native)" % (time.time() - t0))
        return True

    # --- tar.exe ---------------------------------------------------------------
    # Windows 10 has C:\Windows\System32\tar.exe (bsdtar from libarchive);
    # Wine has none. The Electrical Catalog Browser's library package
    # (AceInvAddIn-ca.msi) unzips with it during its install, so it goes into
    # the prefix before the packages: libarchive's own signed Windows build,
    # pinned and SHA-256 checked (scripts/lib/bsdtar.env), its license text
    # into the prefix's doc folder. Migration 0006 does the same for an
    # existing prefix (common.sh, install_bsdtar).
    def bsdtar_targets(self):
        dirs = ["system32"] + (["syswow64"] if os.path.isdir(os.path.join(self.c, "windows", "syswow64")) else [])
        return [os.path.join(self.c, "windows", d, "tar.exe") for d in dirs]

    def install_bsdtar(self):
        cfg = read_env_file(os.environ.get("INV_BSDTAR_ENV")      # INV_BSDTAR_ENV: tests only
                            or os.path.join(HERE, "lib", "bsdtar.env"))
        targets = self.bsdtar_targets()
        if self.a.dry_run:
            self.log("tar.exe: bsdtar %s (%s, sha256 %s) -> %s"
                     % (cfg["BSDTAR_VER"], cfg["BSDTAR_ZIP"], cfg["BSDTAR_SHA256"],
                        ", ".join(os.path.relpath(t, self.c) for t in targets)))
            return True
        if all(sha256_file(t) == cfg["BSDTAR_EXE_SHA256"] for t in targets if os.path.exists(t)) \
                and all(os.path.exists(t) for t in targets):
            self.log("tar.exe (bsdtar %s) - already in the prefix" % cfg["BSDTAR_VER"])
            return True
        d = os.environ.get("DOWNLOAD_DIR") or os.path.join(PROJECT, "downloads")
        os.makedirs(d, exist_ok=True)
        z = os.path.join(d, cfg["BSDTAR_ZIP"])
        if not os.path.isfile(z):
            self.log("      downloading %s" % cfg["BSDTAR_URL"])
            if subprocess.call(["curl", "-fL", "--retry", "3", "-o", z + ".part", cfg["BSDTAR_URL"]]) != 0:
                self.log("     FAILED - download of %s" % cfg["BSDTAR_ZIP"])
                return False
            os.replace(z + ".part", z)
        got = sha256_file(z)
        if got != cfg["BSDTAR_SHA256"]:
            os.remove(z)
            self.log("     FAILED - %s checksum mismatch (file deleted): %s, expected %s"
                     % (cfg["BSDTAR_ZIP"], got, cfg["BSDTAR_SHA256"]))
            return False
        with zipfile.ZipFile(z) as zf:
            exe = zf.read(cfg["BSDTAR_MEMBER"])
        if hashlib.sha256(exe).hexdigest() != cfg["BSDTAR_EXE_SHA256"]:
            self.log("     FAILED - %s in %s is not the expected file" % (cfg["BSDTAR_MEMBER"], cfg["BSDTAR_ZIP"]))
            return False
        for t in targets:
            os.makedirs(os.path.dirname(t), exist_ok=True)
            with open(t, "wb") as f:
                f.write(exe)
        doc = os.path.join(self.prefix, ".inventor-on-linux", "doc", "libarchive-%s" % cfg["BSDTAR_VER"])
        os.makedirs(doc, exist_ok=True)
        shutil.copyfile(os.path.join(HERE, "lib", "licenses", "libarchive-%s-COPYING" % cfg["BSDTAR_VER"]),
                        os.path.join(doc, "COPYING"))
        self.log("tar.exe: bsdtar %s (%s, sha256 verified) -> %s; license in %s"
                 % (cfg["BSDTAR_VER"], cfg["BSDTAR_ZIP"], ", ".join(os.path.relpath(t, self.c) for t in targets),
                    os.path.relpath(doc, self.prefix)))
        return True

    # --- Inventor's own registration ----------------------------------------
    # On Windows, during the install, the Windows Installer service starts
    # `Inventor.exe /install 0` once Inventor's files are in place
    # (docs/installer-completeness-review.md, "Needed" 1). It registers the
    # COM server Inventor.Application, the document types
    # (Inventor.PartDocument, ...) and type libraries. No package action of
    # ours starts it (our package order differs), so it runs once here, after
    # the product's packages. It shows no window and ends by itself; helper
    # processes it starts keep the wineserver alive, so the prefix is stopped
    # afterwards. winemenubuilder is off (self.env): run by hand it created
    # wine-extension-*.desktop files for the prefix.
    REGISTRATION_KEYS = (r"Software\Classes\Inventor.Application", r"Software\Classes\Inventor.PartDocument")

    def inventor_exe(self):
        """Windows path of the installed Inventor.exe, or None."""
        year = self.installed_release()
        if not year:
            return None
        return r"C:\Program Files\Autodesk\Inventor %s\Bin\Inventor.exe" % year

    def desktop_files(self):
        d = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "applications")
        return set(glob.glob(os.path.join(d, "wine-*.desktop")))

    def register_inventor(self):
        key = "registration:inventor"
        if key in self.state() and not self.a.redo:
            self.log("Inventor registration (Inventor.exe /install 0) - already done")
            return True
        exe = self.inventor_exe()
        if self.a.dry_run:
            self.log("Inventor registration: wine %s /install 0 (winemenubuilder off), then wineserver -k"
                     % (exe or r"C:\Program Files\Autodesk\Inventor <year>\Bin\Inventor.exe"))
            return True
        if not exe:
            self.log("WARN   Inventor registration skipped: no Inventor.exe in the prefix")
            return False
        self.log("Inventor registration (COM server, document types; up to %d s)" % ACTION_TIMEOUT)
        before = self.desktop_files()
        rc = self.run(["wine", exe, "/install", "0"], "inventor-registration.log", timeout=ACTION_TIMEOUT)
        subprocess.call(["wineserver", "-k"], env=self.env)
        subprocess.call(["wineserver", "-w"], env=self.env)
        new = sorted(self.desktop_files() - before)
        if new:
            self.log("      WARN new Linux menu entries (winemenubuilder was off - not expected): %s"
                     % ", ".join(os.path.basename(p) for p in new))
        reg = WineReg(os.path.join(self.prefix, "user.reg"))
        missing = [k for k in self.REGISTRATION_KEYS if not reg.has_key(k)]
        if missing:
            self.log("      WARN Inventor registration incomplete (exit code %d), missing in user.reg: %s - "
                     "Inventor runs without it; to try again: bash scripts/migrate-prefix.sh --run 0005"
                     % (rc, ", ".join(missing)))
            return False
        self.mark_done(key)
        self.log("      registered: %s" % ", ".join(k.rsplit("\\", 1)[-1] for k in self.REGISTRATION_KEYS))
        return True

    def installed_release(self):
        """Newest Inventor release installed in the prefix ('2027'), or None."""
        found = sorted(glob.glob(os.path.join(self.c, "Program Files", "Autodesk", "Inventor 20[0-9][0-9]",
                                              "Bin", "Inventor.exe")))
        return found[-1].split(os.sep)[-3][-4:] if found else None

    def restore_originals(self):
        """Put back what finish-install.sh moved aside (disabled add-ins,
        InteractiveTutorial, the CER reporter). An update patches the files
        in place; a file that isn't where the MSI put it can't be patched
        (PatchFiles 1603) - and Wine's rollback then leaves Inventor
        unregistered. Run finish-install.sh again after the update."""
        if self.a.dry_run:
            return
        year = os.environ.get("INV_YEAR") or self.installed_release() or "2026"
        inv = os.path.join(self.c, "Program Files", "Autodesk", "Inventor " + year)
        off = os.path.join(inv, "Addins.disabled")
        moved = []
        if os.path.isdir(off):
            for f in os.listdir(off):
                if f.lower().endswith(".addin"):
                    shutil.move(os.path.join(off, f), os.path.join(inv, "Bin", "Addins", f))
                    moved.append(f)
            for f, sub in (("InteractiveTutorial.dll", ""), ("InteractiveTutorial.resources.dll", "en-US")):
                src = os.path.join(off, "libs", f)
                if os.path.isfile(src):
                    shutil.move(src, os.path.join(inv, "Bin", sub, f))
                    moved.append(f)
        cer = os.path.join(inv, "Bin", "CER", "senddmp.exe")
        if os.path.isfile(cer + ".disabled") and not os.path.exists(cer):
            os.rename(cer + ".disabled", cer)
            moved.append("senddmp.exe")
        if moved:
            self.log("restored for the update: %s" % ", ".join(moved))
            self.log("run finish-install.sh again afterwards (it disables them again)")

    # Autodesk MSIs register the product with the licensing service through
    # custom actions (licIsSvcUpgraded, licMarkInstall ...), which talk to the
    # running service. Under Wine it can't be started as a Windows service
    # (it never reports "running" -> 1053/1077), so run it as a plain
    # process - exactly what launch-inventor.sh does.
    _lic_proc = None

    def licensing_service(self):
        if self.a.dry_run or self._lic_proc is not None:
            return
        exe = glob.glob(self.unix(QUIRKS["adsklicensing"][1]))
        if not exe:
            return
        win = "C:\\" + os.path.relpath(sorted(exe)[-1], self.c).replace("/", "\\")
        self.log("      starting the licensing service as a process (%s)" % win)
        with open(os.path.join(self.logdir, "licensing-service.log"), "ab") as out:
            self._lic_proc = subprocess.Popen(["wine", win], env=self.env, stdout=out, stderr=subprocess.STDOUT)
        elapsed = licensing.wait_for_service(self.prefix, lambda: self._lic_proc.poll() is None,
                                             licensing.wait_timeout())
        if elapsed is None:
            self.log("      WARN licensing service not answering - going on")
        else:
            self.log("      licensing service answering after %.1fs" % elapsed)

    def stop_licensing_service(self):
        if self._lic_proc is None:
            return
        subprocess.call(["wine", "taskkill", "/f", "/im", "AdskLicensingService.exe"], env=self.env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self._lic_proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self._lic_proc.kill()
        self._lic_proc = None


def unpack_exe(exe, dry_run=False):
    """Autodesk's downloaded .exe files are 7-Zip self-extractors."""
    name = os.path.splitext(os.path.basename(exe))[0]
    dest = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
                        "inventor-on-linux", "media", name)
    marker = os.path.join(dest, ".unpacked")

    def cached_image(stamp):
        try:
            with open(marker, encoding="utf-8") as f:
                if f.readline().rstrip("\n") == stamp:
                    return odis.find_image(dest)
        except (OSError, UnicodeError):
            pass
        return None

    if dry_run:
        return cached_image(odis.media_stamp([exe])) or dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        stamp = odis.media_stamp([exe])
        image = cached_image(stamp)
        if image:
            return image
        sevenzip = shutil.which("7zz") or shutil.which("7z") or shutil.which("7za")
        if not sevenzip:
            sys.exit("7z not found - install the 7zip (Arch) / p7zip-full (Debian) package")
        print("unpacking %s -> %s" % (exe, dest), flush=True)
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        os.makedirs(dest)
        if subprocess.call([sevenzip, "x", "-y", "-o" + dest, exe], stdout=subprocess.DEVNULL) != 0:
            sys.exit("could not unpack %s with 7z" % exe)
        image = odis.find_image(dest)
        if not image:
            sys.exit("no Autodesk install image in the unpacked download")
        if odis.media_stamp([exe]) != stamp:
            sys.exit("download changed while unpacking - try again")
        with atomic_text(marker) as out:
            out.write(stamp + "\n")
        return image


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("image")
    ap.add_argument("--prefix", default="~/.wine-invtest")
    ap.add_argument("--prepared-prefix", action="store_true",
                    help="allow installation into a prepared Wine base prefix (for declarative builds)")
    ap.add_argument("--preinstalled-webview2", action="store_true",
                    help="reuse an existing WebView2 runtime after verifying its executable")
    ap.add_argument("--lang", default=None,
                    help="installation language, e.g. es-ES (default: the language the image was "
                         "downloaded in, from its language-specific packages)")
    ap.add_argument("--from", dest="start", type=int, default=1)
    ap.add_argument("--only")
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--app", action="append",
                    help="install only these application manifest(s) (default: every application of the "
                         "image, as ODIS: inventor, dclibrary, dwgtrueview, aceinvaddin)")
    ap.add_argument("--no-app", action="append", default=[], metavar="APP",
                    help="leave out this application (dclibrary = Content Center libraries, "
                         "dwgtrueview = DWG TrueView, aceinvaddin = Electrical Catalog Browser)")
    ap.add_argument("--include-app", action="append", default=[], metavar="APP",
                    help="also install an application that is off by default (none at the moment)")
    ap.add_argument("--no-content", action="store_true",
                    help="leave out the Content Center libraries (about 7.5 GB); same as --no-app dclibrary")
    ap.add_argument("--no-dotnet48", action="store_true",
                    help="do not replace wine-mono with the image's .NET Framework 4.8")
    ap.add_argument("--with", dest="extra", action="append", default=[],
                    help="also install this optional package, e.g. Content Center "
                         "libraries (names: scripts/odis-plan.py IMAGE, under skipped)")
    a = ap.parse_args()
    if os.path.isfile(a.image):
        a.image = unpack_exe(a.image, a.dry_run)
    kind = odis.image_kind(a.image)
    if kind is None:
        sys.exit("%s is neither an install image (manifest/app.*.xml) nor an update (Bundle setup.xml)" % a.image)
    prefix = os.path.expanduser(a.prefix)
    if (os.path.isdir(os.path.join(prefix, "drive_c")) and not a.dry_run and not a.prepared_prefix and
            not os.path.isfile(os.path.join(prefix, ".odis-install-state.json"))):
        sys.exit("refusing to install into %s: it exists and was not made by this installer "
                 "(e.g. a prefix copied from Windows) - move it away or choose another --prefix" % prefix)
    lang_file = os.path.join(prefix, ".odis-language")
    langs = odis.image_languages(a.image)
    language_list = "the download has language packages for"
    if kind == "product" and not langs:
        langs = odis.setup_languages(a.image)
        language_list = "the download declares languages"
    if a.lang is not None:
        if kind == "product" and not langs:
            sys.exit("the download declares no languages - omit --lang or INV_LANG to use en-US")
        if langs and a.lang not in langs:
            sys.exit("%s %s - not for %s" % (language_list, ", ".join(langs), a.lang))
    else:
        a.lang = odis.choose_language(langs)
        how = "from the download" if langs else "no language packages, default"
        if a.lang is None and kind == "update":
            # several (an update may carry them all): the product's language,
            # remembered at its installation; else en-US as before
            try:
                with open(lang_file) as f:
                    known = f.read().strip()
            except OSError:
                known = ""
            if known in langs:
                a.lang, how = known, "the installed product's"
            elif "en-US" in langs:
                a.lang, how = "en-US", "default; the download has %s" % ", ".join(langs)
        if a.lang is None:
            sys.exit("%s %s - say which one: --lang <language> (INV_LANG=<language> for install.sh)"
                     % (language_list, ", ".join(langs)))
        print("    language: %s (%s)" % (a.lang, how))
    Installer(a).main()
    # remembered for the updates, which may carry every language
    if kind == "product" and not a.dry_run and os.path.isdir(prefix):
        with atomic_text(lang_file) as f:
            f.write(a.lang + "\n")


if __name__ == "__main__":
    main()
