"""Offline tests for bin/site-sync.py and the standalone bin/epanel launcher."""

from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_site_sync():
    spec = importlib.util.spec_from_file_location("site_sync", ROOT / "bin" / "site-sync.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SiteSyncTest(unittest.TestCase):
    def test_skip_rules(self):
        mod = _load_site_sync()
        self.assertTrue(mod.skip_dir(".git"))
        self.assertTrue(mod.skip_dir(".github-tmp"))
        self.assertTrue(mod.skip_dir("node_modules"))
        self.assertFalse(mod.skip_dir("assets"))
        self.assertTrue(mod.skip_file(".DS_Store"))
        self.assertTrue(mod.skip_file("foo.pyc"))
        self.assertFalse(mod.skip_file("index.php"))

    def test_remote_root(self):
        mod = _load_site_sync()
        self.assertEqual(mod.remote_root("wwwroot/blog"), "/wwwroot/blog")
        self.assertEqual(mod.remote_root("/wwwroot/blog/"), "/wwwroot/blog")

    def test_human(self):
        mod = _load_site_sync()
        self.assertEqual(mod.human(512), "512B")
        self.assertEqual(mod.human(2048), "2.0K")


class LauncherTest(unittest.TestCase):
    def test_epanel_help(self):
        res = subprocess.run(
            [sys.executable, str(ROOT / "bin" / "epanel"), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("epanel", res.stdout)
        self.assertIn("shell", res.stdout)


if __name__ == "__main__":
    unittest.main()
