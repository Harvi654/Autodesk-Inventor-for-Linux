#!/usr/bin/env python3
"""Autodesk's Create Installer as the installer's input (shared-installer
plan, phase 2).

A Create Installer download (Create_Installer_<product>_<release>_...exe) is a
7-Zip self-extractor around Autodesk's AdOdisDeployTool. Run with -q it
downloads the deployment's packages and builds an install image, without a
window and without sign-in. This module runs it in a throwaway Wine prefix of
its own and hands the finished image to install.sh.

    create_installer.py is EXE          exit 0 when EXE is a Create Installer
    create_installer.py classify EXE    role, product, app, release, name -
                                        from the code in its name and the
                                        product profiles (exit 1: unknown)
    create_installer.py make EXE WORK [APP]
                                        build the image under WORK, print its
                                        path (APP: whose image, default from
                                        classify, else inventor)

What it does follows what was measured on 2026-12-04
(docs/drafts/shared-installer-plan.md, "Interrupted downloads"):
- the self-extractor returns at once while the tool goes on in the
  background, so the run waits for every process of the prefix
  (wineserver -w), not for the .exe;
- the tool creates the image folder (Downloads\\Autodesk\\<product name>) at
  its start and fills it while it downloads; an interrupted run leaves it
  half full, and the next run writes "<product name> (1)" next to it,
  reusing the download cache in C:\\Autodesk\\WI;
- a deployment could make more than one image: the one of the product
  asked for is taken (manifest/app.<app>.xml), complete others are kept in
  WORK/other-images/, not installed. (C:\\users\\Default\\Downloads in a
  new prefix links to the user's own Downloads; links are not followed.)
- so the image is the folder this run created; it counts as finished only
  when the run's log says "The deployment image is created successfully",
  setup.xml is at the image's top (no image\\ staging folder left), and the
  planner finds every package manifest the image names. Then it moves to
  WORK/image and a .complete mark records which download it came from.
  Folders an interrupted run left are moved to WORK/incomplete/, not
  deleted.
- the throwaway prefix keeps the download cache across interruptions and is
  removed only after success: its C:\\Autodesk\\WI holds ODIS .info files
  with session data, which never leave the machine.

Standard library only; 7z, wine and wineserver come from PATH (install.sh
has chosen winum by then)."""
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import odis  # noqa: E402
import profile as profiles  # noqa: E402  (scripts/lib/profile.py)

NAME = re.compile(r"^Create_Installer_.+\.exe$", re.IGNORECASE)
# Create_Installer_<CODE>_<release>[_<update>[_<patch>]]_<language>_WIN64.exe
CODE = re.compile(r"^Create_Installer_([A-Za-z0-9]+)_(20\d\d)(?:_\d+)*_", re.IGNORECASE)
SUCCESS = "The deployment image is created successfully"
TOOL = "adodisdeploytool.exe"


class CreateInstallerError(Exception):
    pass


def say(msg):
    print("    " + msg, file=sys.stderr, flush=True)


def is_create_installer(path):
    """A Create Installer self-extractor: its name, and AdOdisDeployTool.exe
    with collection.xml inside (7z l lists without unpacking)."""
    if not os.path.isfile(path) or not NAME.match(os.path.basename(path)):
        return False
    try:
        out = subprocess.run(["7z", "l", "-ba", path], capture_output=True, text=True, timeout=120).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    names = {line.split()[-1].replace("\\", "/").rsplit("/", 1)[-1].lower() for line in out.splitlines() if line.split()}
    return TOOL in names and "collection.xml" in names


def classify(path):
    """What a Create Installer is for, by its code and the product profiles:
    {code, release, product, app, role, name}, or None for an unknown code."""
    m = CODE.match(os.path.basename(path))
    if not m:
        return None
    code = m.group(1).upper()
    known = profiles.create_installer_codes().get(code)
    if not known:
        return None
    product, app, role, name = known
    return {"code": code, "release": m.group(2), "product": product, "app": app, "role": role, "name": name}


def stamp(path):
    st = os.stat(path)
    return json.dumps({"name": os.path.basename(path), "size": st.st_size, "mtime_ns": st.st_mtime_ns},
                      sort_keys=True)


def image_problems(image):
    """Why IMAGE is not a finished install image ([] when it is)."""
    if not os.path.isfile(os.path.join(image, "setup.xml")):
        return ["no setup.xml at its top"]
    if os.path.isdir(os.path.join(image, "image")):
        return ["the tool's staging folder image\\ is still there"]
    if odis.image_kind(image) != "product":
        return ["no manifest/app.*.xml"]
    mdir = os.path.join(image, "manifest")
    roots = ["manifest/" + f for f in sorted(os.listdir(mdir)) if f.startswith("app.") and f.endswith(".xml")]
    try:
        _, _, missing = odis._plan(odis.Image(image), roots, "en-US", True)
    except (SystemExit, Exception) as e:  # a manifest that does not parse
        return ["its manifests cannot be read: %s" % e]
    return ["missing package manifest %s (named by %s)" % (rel, chain) for _, rel, chain in missing]


def finished(work, exe):
    """WORK/image when it was made from this very download and is complete."""
    image = os.path.join(work, "image")
    try:
        with open(os.path.join(work, ".complete")) as f:
            mark = f.read().strip()
    except OSError:
        return None
    if mark != stamp(exe) or image_problems(image):
        return None
    return image


def move_aside(path, work):
    dest = os.path.join(work, "incomplete")
    os.makedirs(dest, exist_ok=True)
    target = os.path.join(dest, "%s-%s" % (os.path.basename(path), time.strftime("%Y%m%d-%H%M%S")))
    n = 1
    while os.path.exists(target):
        target = "%s-%d" % (target, n)
        n += 1
    os.rename(path, target)
    say("moved aside (left by an interrupted run): %s" % target)


def image_folders(prefix):
    """Every folder under some user's Downloads\\Autodesk in PREFIX (the tool
    writes into the user's, and has written one under Default). Links are
    not followed: none of them may lead out of the prefix."""
    found = []
    users = os.path.join(prefix, "drive_c", "users")
    if not os.path.isdir(users):
        return found
    for user in sorted(os.listdir(users)):
        out = os.path.join(users, user, "Downloads", "Autodesk")
        if os.path.islink(os.path.join(users, user, "Downloads")) or os.path.islink(out) or not os.path.isdir(out):
            continue
        found += [os.path.join(out, n) for n in sorted(os.listdir(out))
                  if os.path.isdir(os.path.join(out, n)) and not os.path.islink(os.path.join(out, n))]
    return found


def keep_other(path, work):
    dest = os.path.join(work, "other-images")
    os.makedirs(dest, exist_ok=True)
    target = os.path.join(dest, os.path.basename(path))
    if os.path.exists(target):
        move_aside(target, work)
    os.rename(path, target)
    say("also built: %s - kept in %s, not installed (only Inventor is installed from a Create Installer "
        "for now)" % (os.path.basename(path), dest))


def downloads_dir(prefix):
    user = os.environ.get("USER") or os.path.basename(os.path.expanduser("~"))
    return os.path.join(prefix, "drive_c", "users", user, "Downloads")


def run(argv, env, log):
    with open(log, "a") as f:
        f.write("$ %s\n" % " ".join(argv))
        f.flush()
        return subprocess.run(argv, env=env, stdout=f, stderr=subprocess.STDOUT).returncode


def log_lines(prefix, folder):
    d = os.path.join(prefix, "drive_c", folder)
    lines = []
    if os.path.isdir(d):
        for name in sorted(os.listdir(d)):
            if name.lower().endswith(".log"):
                with open(os.path.join(d, name), errors="replace") as f:
                    lines += f.read().splitlines()
    return lines


def has_app(image, app):
    """IMAGE has manifest/app.<app>.xml; APP may hold "{lang}" (AutoCAD's
    application is acad.<language>, measured 2026-12-05)."""
    if "{lang}" not in app:
        return os.path.isfile(os.path.join(image, "manifest", "app.%s.xml" % app))
    try:
        names = os.listdir(os.path.join(image, "manifest"))
    except OSError:
        return False
    return any(f.startswith("app.") and f.endswith(".xml") and profiles.app_matches(app, f[4:-4]) for f in names)


def make(exe, work, app=None, logfile=None):
    exe = os.path.abspath(exe)
    if not app:
        app = (classify(exe) or {}).get("app") or "inventor"
    work = os.path.abspath(work)
    os.makedirs(work, exist_ok=True)
    lock = open(os.path.join(work, ".lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise CreateInstallerError("another run is making this image (%s) - wait for it" % work)
    done = finished(work, exe)
    if done:
        say("image made earlier from this download: %s" % done)
        return done
    logfile = logfile or os.path.join(work, "create-installer.log")
    prefix = os.path.join(work, "prefix")
    env = dict(os.environ, WINEPREFIX=prefix, WINEDEBUG="-all",
               WINEDLLOVERRIDES="winemenubuilder.exe=d;" + os.environ.get("WINEDLLOVERRIDES", ""))
    if not os.path.isdir(os.path.join(prefix, "drive_c")):
        say("making a Wine prefix for the download: %s" % prefix)
        if run(["wine", "wineboot", "-i"], env, logfile) != 0:
            raise CreateInstallerError("wineboot failed - see %s" % logfile)
        run(["wineserver", "-w"], env, logfile)
    # Downloads is a link to the user's own folder in a new prefix: the image
    # goes into the prefix instead (same disk as WORK, so it moves instantly)
    dl = downloads_dir(prefix)
    if os.path.islink(dl):
        os.unlink(dl)
    os.makedirs(os.path.join(dl, "Autodesk"), exist_ok=True)
    before = set(image_folders(prefix))
    folder = "odis-%s" % time.strftime("%Y%m%d-%H%M%S")
    # A run stopped with Ctrl+C can leave Autodesk's tool working in the
    # background (the self-extractor does not wait for it): stop it, as a
    # power cut would, before starting again - two tools in one prefix would
    # build two images. Its download cache stays.
    run(["wineserver", "-k"], env, logfile)
    run(["wineserver", "-w"], env, logfile)
    say("downloading and building the image with Autodesk's Create Installer "
        "(no window; 10-30 minutes, about twice the image's size on disk meanwhile)")
    try:
        run(["wine", exe, "-q", "-l", "2", "-p", "C:\\" + folder], env, logfile)
        # the self-extractor returns before the tool has finished
        run(["wineserver", "-w"], env, logfile)
    except KeyboardInterrupt:
        # Ctrl+C: stop the tool too, not only this script
        subprocess.run(["wineserver", "-k"], env=env)
        raise CreateInstallerError("stopped - run the same command again: it goes on from what was downloaded")
    lines = log_lines(prefix, folder)
    if not any(SUCCESS in l for l in lines):
        errors = [re.sub(r"https?://\S+", "<url>", l)[-160:] for l in lines if "[error]" in l.lower()][-3:]
        raise CreateInstallerError(
            "the Create Installer did not finish the image%s - run the same command again: it goes on "
            "from what it downloaded (%s)" % (": " + " | ".join(errors) if errors else "", logfile))
    new = [p for p in image_folders(prefix) if p not in before]
    complete = [p for p in new if not image_problems(p)]
    wanted = [p for p in complete if has_app(p, app)]
    if len(wanted) != 1:
        raise CreateInstallerError("the Create Installer reported success, but %s - see %s" % (
            "no complete image with manifest/app.%s.xml appeared (%s)" % (
                app, ", ".join(os.path.basename(p) for p in complete) or "nothing complete") if not wanted else
            "it made several such images (%s)" % ", ".join(os.path.basename(p) for p in wanted), logfile))
    image = wanted[0]
    # Other complete images: kept, not installed. Everything else is what
    # interrupted runs left.
    for p in complete:
        if p != image:
            keep_other(p, work)
    for p in image_folders(prefix):
        if p != image and p not in complete:
            move_aside(p, work)
    final = os.path.join(work, "image")
    if os.path.exists(final):
        move_aside(final, work)
    os.rename(image, final)
    tmp = os.path.join(work, ".complete.tmp")
    with open(tmp, "w") as f:
        f.write(stamp(exe) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, os.path.join(work, ".complete"))
    # the download cache and the ODIS .info files (session data) go with it
    shutil.rmtree(prefix, ignore_errors=True)
    say("image ready: %s" % final)
    return final


def main(argv):
    try:
        if len(argv) == 3 and argv[1] == "is":
            return 0 if is_create_installer(argv[2]) else 1
        if len(argv) == 3 and argv[1] == "classify":
            c = classify(argv[2])
            if not c:
                return 1
            print("\t".join(c[k] for k in ("role", "product", "app", "release", "name")))
            return 0
        if len(argv) in (4, 5) and argv[1] == "make":
            print(make(argv[2], argv[3], argv[4] if len(argv) == 5 else None))
            return 0
    except CreateInstallerError as e:
        say("ERROR %s" % e)
        return 1
    sys.stderr.write("usage: create_installer.py is EXE | classify EXE | make EXE WORK [APP]\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
