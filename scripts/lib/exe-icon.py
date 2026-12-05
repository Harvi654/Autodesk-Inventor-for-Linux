#!/usr/bin/env python3
"""Save the largest image of an icon group in a Windows .exe as PNG.

Usage: exe-icon.py EXE OUT.png [GROUP]
GROUP defaults to the lowest-numbered icon group - the program's own icon
(Inventor.exe: 130, the "I PRO" logo; the others are document icons).
Needs 7z (to read the PE resources) and ImageMagick for icons not stored as PNG.
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile


def icon_dirs(rsrc):
    """(GROUP_ICON, ICON) folders as 7z unpacked them: right under .rsrc
    (Inventor.exe), or under a language folder when the resources have more
    than one language (acad.exe: .rsrc/<language>/GROUP_ICON, 2026-12-05).
    Language-neutral first, then the lowest language number."""
    found = []
    for d, dirs, _files in os.walk(rsrc):
        dirs.sort()
        if "GROUP_ICON" in dirs and "ICON" in dirs:
            rel = os.path.relpath(d, rsrc)
            found.append((rel != ".", rel, os.path.join(d, "GROUP_ICON"), os.path.join(d, "ICON")))
    if not found:
        raise SystemExit("no icon group in the program's resources")
    return min(found)[2:]


def main():
    exe, out = sys.argv[1], sys.argv[2]
    with tempfile.TemporaryDirectory() as tmp:
        # every resource folder: icons may sit one level down, under a language
        subprocess.run(["7z", "x", "-y", "-o" + tmp, exe, ".rsrc"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        groups, icons = icon_dirs(os.path.join(tmp, ".rsrc"))
        names = sorted(os.listdir(groups), key=lambda n: (not n.isdigit(), int(n) if n.isdigit() else 0, n))
        group = sys.argv[3] if len(sys.argv) > 3 else names[0]
        data = open(os.path.join(groups, group), "rb").read()
        best = None
        for i in range(struct.unpack_from("<H", data, 4)[0]):
            w, _h, _c, _r, _p, bits, _size, nid = struct.unpack_from("<BBBBHHIH", data, 6 + 14 * i)
            key = (w or 256, bits)
            if best is None or key > best[0]:
                best = (key, nid)
        nid = best[1]
        png, ico = os.path.join(icons, str(nid)), os.path.join(icons, "%d.ico" % nid)
        if os.path.exists(png):            # 256 px icons are stored as PNG
            shutil.copyfile(png, out)
        else:
            im = shutil.which("magick") or shutil.which("convert")
            subprocess.run([im, ico, out], check=True)
    print(out)


if __name__ == "__main__":
    main()
