"""Issue #93: MX Linux 23 (Debian 12) - the t64 package names and glibc."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import requirements  # noqa: E402


class Glibc(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(requirements.glibc_check((2, 36))[0], "bad")    # Debian 12
        self.assertEqual(requirements.glibc_check((2, 35))[0], "bad")    # Ubuntu 22.04
        self.assertEqual(requirements.glibc_check((2, 38))[0], "ok")
        self.assertEqual(requirements.glibc_check((2, 41))[0], "ok")     # Debian 13
        self.assertEqual(requirements.glibc_check((3, 0))[0], "ok")

    def test_message_names_the_way_out(self):
        text = requirements.glibc_check((2, 36))[1]
        self.assertIn("glibc 2.36", text)
        self.assertIn("2.38", text)
        self.assertIn("MX Linux 25", text)

    def test_version_parsing(self):
        self.assertEqual(requirements.glibc_version(lambda n: "glibc 2.36"), (2, 36))
        self.assertEqual(requirements.glibc_version(lambda n: "glibc 2.41.9000"), (2, 41))
        self.assertIsNone(requirements.glibc_version(lambda n: "musl 1.2"))

    def test_checked_before_the_packages(self):
        text = (ROOT / "scripts" / "install.sh").read_text()
        self.assertLess(text.index("inv_requirements glibc"), text.index('step "System packages..."'))
        self.assertIn('bad) die "$libc_text"', text)


def t64_function():
    text = (ROOT / "scripts" / "phase0-setup.sh").read_text()
    m = re.search(r"^ *t64\(\) \{\n.*?^ *\}\n", text, re.S | re.M)
    assert m, "t64() not found"
    return m.group(0)


class T64(unittest.TestCase):
    def run_t64(self, policy_output, name="libasound2"):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "apt-cache"
            fake.write_text("#!/bin/sh\ncat <<'X'\n%sX\n" % policy_output)
            fake.chmod(0o755)
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"])
            script = t64_function() + 't64 %s\n' % name
            return subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True).stdout.strip()

    def test_only_referenced(self):
        # Debian 12 with a repository for Ubuntu 24.04: known, nothing to install
        out = "libasound2t64:\n  Installed: (none)\n  Candidate: (none)\n  Version table:\n"
        self.assertEqual(self.run_t64(out), "libasound2")

    def test_unknown(self):
        self.assertEqual(self.run_t64(""), "libasound2")

    def test_available(self):
        out = "libasound2t64:\n  Installed: (none)\n  Candidate: 1.2.11-1build2\n  Version table:\n"
        self.assertEqual(self.run_t64(out), "libasound2t64")


if __name__ == "__main__":
    unittest.main()
