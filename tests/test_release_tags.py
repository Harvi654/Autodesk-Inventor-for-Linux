"""Only signed release tags are used (external review 2026-11-29, item 1.1).

Throwaway SSH keys and repositories made by the test; skipped without git
or ssh-keygen."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HAVE_TOOLS = shutil.which("git") and shutil.which("ssh-keygen")


def run(*args, cwd=None, env=None, check=True):
    r = subprocess.run(list(args), cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
    if check and r.returncode != 0:
        raise AssertionError("%s failed: %s%s" % (args, r.stdout, r.stderr))
    return r


@unittest.skipUnless(HAVE_TOOLS, "needs git and ssh-keygen")
class ReleaseTags(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="inventor-tags-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "INV_"))}
        self.env.update(HOME=str(self.root), GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        self.good = self.key("good")
        self.evil = self.key("evil")
        self.signers = self.root / "allowed_signers"
        self.signers.write_text("# test\nmaintainer@example.invalid namespaces=\"git\" %s\n"
                                % (self.good.with_suffix(".pub").read_text().strip()))
        # origin: a copy of the project's update script and its libraries
        self.origin = self.root / "origin"
        (self.origin / "scripts" / "lib").mkdir(parents=True)
        shutil.copy(ROOT / "scripts" / "update-project.sh", self.origin / "scripts")
        shutil.copy(ROOT / "scripts" / "lib" / "release-tags.sh", self.origin / "scripts" / "lib")
        shutil.copy(self.signers, self.origin / "scripts" / "lib" / "allowed_signers")
        self.git(self.origin, "init", "-q", "-b", "main")
        self.commit("first")

    def key(self, name):
        k = self.root / name
        run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(k), env=self.env)
        return k

    def git(self, repo, *args, check=True):
        return run("git", "-C", str(repo), *args, env=self.env, check=check)

    def commit(self, msg):
        (self.origin / "file").write_text(msg)
        self.git(self.origin, "add", "-A")
        self.git(self.origin, "commit", "-q", "-m", msg)

    def tag(self, name, key=None):
        if key is None:
            self.git(self.origin, "tag", "-a", "-m", name, name)
        else:
            self.git(self.origin, "-c", "gpg.format=ssh", "-c", "user.signingkey=%s" % key,
                     "tag", "-s", "-m", name, name)

    def newest(self, repo):
        r = run("bash", "-c", '. "$1"; newest_verified_tag "$2" "$3"', "t",
                str(ROOT / "scripts" / "lib" / "release-tags.sh"), str(repo), str(self.signers),
                env=self.env)
        return r.stdout.strip(), r.stderr

    def test_newest_signed_tag(self):
        self.tag("v1.0.0", self.good)
        self.commit("second")
        self.tag("v1.1.0", self.good)
        self.assertEqual(self.newest(self.origin)[0], "v1.1.0")

    def test_unsigned_and_foreign_tags_are_skipped(self):
        self.tag("v1.0.0", self.good)
        self.commit("second")
        self.tag("v1.1.0")
        self.commit("third")
        self.tag("v1.2.0", self.evil)
        tag, err = self.newest(self.origin)
        self.assertEqual(tag, "v1.0.0")
        self.assertIn("v1.2.0 is not signed by a known key", err)
        self.assertIn("v1.1.0 is not signed by a known key", err)

    def test_no_signed_tag(self):
        self.tag("v1.0.0")
        self.assertEqual(self.newest(self.origin)[0], "")

    def clone_at(self, tag):
        clone = self.root / "clone"
        self.git(self.root, "clone", "-q", str(self.origin), str(clone))
        self.git(clone, "-c", "advice.detachedHead=false", "checkout", "-q", tag)
        return clone

    def update(self, clone):
        return run("bash", str(clone / "scripts" / "update-project.sh"), env=self.env, check=False)

    def test_update_takes_a_signed_release(self):
        self.tag("v1.0.0", self.good)
        clone = self.clone_at("v1.0.0")
        self.commit("second")
        self.tag("v1.1.0", self.good)
        r = self.update(clone)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("updated v1.0.0 -> v1.1.0", r.stdout)

    def test_update_refuses_a_tag_signed_by_another_key(self):
        self.tag("v1.0.0", self.good)
        clone = self.clone_at("v1.0.0")
        self.commit("pushed with a stolen account")
        self.tag("v1.1.0", self.evil)
        r = self.update(clone)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("up to date (v1.0.0)", r.stdout)
        self.assertIn("v1.1.0 is not signed by a known key", r.stderr)
        self.assertEqual(self.git(clone, "describe", "--tags", "--exact-match").stdout.strip(), "v1.0.0")

    def test_update_trusts_the_signers_of_the_current_checkout(self):
        # a release that swaps the key list for its own key is not trusted
        self.tag("v1.0.0", self.good)
        clone = self.clone_at("v1.0.0")
        (self.origin / "scripts" / "lib" / "allowed_signers").write_text(
            "x@example.invalid namespaces=\"git\" %s\n" % self.evil.with_suffix(".pub").read_text().strip())
        self.commit("replace the signers")
        self.tag("v1.1.0", self.evil)
        r = self.update(clone)
        self.assertIn("up to date (v1.0.0)", r.stdout)

    def test_update_does_not_go_back(self):
        self.tag("v1.0.0", self.good)
        self.commit("second")
        self.tag("v1.1.0")          # unsigned newer tag, checked out by hand
        clone = self.clone_at("v1.1.0")
        r = self.update(clone)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("staying at v1.1.0", r.stdout)


if __name__ == "__main__":
    unittest.main()
