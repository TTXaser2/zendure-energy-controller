import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import version
from tools import deployment_contract as dc

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "tools" / "install_zendure_controller.sh"


class TestV1622InstallerManifestHygiene(unittest.TestCase):

    def test_release_hygiene_rejects_volatile_tree_and_manifest_entries(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
            cache = root / ".pytest_cache" / "v" / "cache"
            cache.mkdir(parents=True)
            (cache / "nodeids").write_text("[]\n", encoding="utf-8")
            result = dc.release_tree_hygiene(root=root)
            self.assertFalse(result["ok"], result)
            self.assertTrue(any("VOLATILE_DIR:.pytest_cache" == item["reason"] for item in result["errors"]))

            manifest = root / "CURRENT.sha256"
            manifest.write_text("0" * 64 + "  ./.pytest_cache/v/cache/nodeids\n", encoding="utf-8")
            verify = dc.verify_source_manifest(root=root, manifest_name=manifest.name)
            self.assertFalse(verify["ok"], verify)
            self.assertTrue(any("FORBIDDEN_MANIFEST_ENTRY:VOLATILE_DIR:.pytest_cache" in item["reason"] for item in verify["errors"]))

    def test_manifest_build_fails_closed_until_volatile_artifact_is_removed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
            cache = root / "pkg" / "__pycache__"
            cache.mkdir(parents=True)
            (cache / "module.cpython-311.pyc").write_bytes(b"cache")
            failed = dc.build_source_manifest(root=root, manifest_name="CURRENT.sha256")
            self.assertFalse(failed["ok"], failed)
            shutil.rmtree(cache)
            passed = dc.build_source_manifest(root=root, manifest_name="CURRENT.sha256")
            self.assertTrue(passed["ok"], passed)
            self.assertEqual(1, passed["entry_count"])

    @unittest.skipUnless(shutil.which("rsync"), "rsync required for deployment-contract regression")
    def test_real_rsync_update_and_fresh_targets_match_manifest_contract(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            staged = base / "staged"
            staged.mkdir()
            (staged / "module.py").write_text("VALUE = 2\n", encoding="utf-8")
            (staged / "static").mkdir()
            (staged / "static" / "app.js").write_text("console.log('ok');\n", encoding="utf-8")
            manifest_name = "CURRENT.sha256"
            built = dc.build_source_manifest(root=staged, manifest_name=manifest_name)
            self.assertTrue(built["ok"], built)

            # Old installed bytes can have identical size and ZIP-normalized
            # mtimes. Execute the actual installer rsync statement, not a
            # duplicate option list that could silently drift from production.
            update = base / "update"
            update.mkdir()
            (update / "static").mkdir()
            (update / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
            (update / "static" / "app.js").write_text("console.log('no');\n", encoding="utf-8")
            (update / "obsolete.py").write_text("obsolete\n")
            for rel in ("module.py", "static/app.js"):
                for root in (staged, update):
                    os.utime(root / rel, (315532800, 315532800))
                self.assertEqual((staged/rel).stat().st_size, (update/rel).stat().st_size)
                self.assertEqual((staged/rel).stat().st_mtime_ns, (update/rel).stat().st_mtime_ns)
                self.assertNotEqual((staged/rel).read_bytes(), (update/rel).read_bytes())
            preserved = {
                "config.json": b'{"user": true}\n',
                "config.json.last-good": b'keep config backup',
                "logs/runtime.log": b'keep log',
                "config-states/user.zec-config.json": b'keep state',
                "measurement.sqlite3": b'keep database',
                "zec_config_snapshots.json": b'keep snapshots',
                "zec_runtime_events.jsonl": b'keep events',
                ".zec_command_continuity.json": b'keep command continuity',
                ".ZEC_COMMAND_CONTINUITY.JSON.bak": b'keep command backup',
                ".zec_protection_history.json": b'keep protection history',
                ".ZEC_PROTECTION_HISTORY.JSON.bak": b'keep protection backup',
                "zendure_controller.instance.lock": b'keep owner lock',
            }
            for rel, payload in preserved.items():
                path = update / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(payload)
            command = re.search(r'^  rsync -a [^\n]+--delete \\\n(?:[^\n]*\\\n)*[^\n]*"\$STAGED_ROOT/" "\$TARGET/"$',
                                INSTALLER.read_text(), re.M)
            self.assertIsNotNone(command, "actual update copy command not found")
            command = command.group().strip()
            self.assertIn("--checksum", command)
            bad = base / "negative-control"
            shutil.copytree(update, bad)
            def run_copy(target, statement):
                subprocess.run(["bash", "-e", "-c", statement], check=True,
                               env=dict(os.environ, STAGED_ROOT=str(staged), TARGET=str(target)))
            run_copy(bad, command.replace("--checksum", "", 1))
            negative = dc.verify_source_manifest(root=bad, manifest_name=manifest_name, installed_tree=True)
            self.assertFalse(negative["ok"], negative)
            self.assertEqual({e["path"] for e in negative["errors"]}, {"module.py", "static/app.js"})
            run_copy(update, command)
            for rel, payload in preserved.items():
                self.assertEqual((update/rel).read_bytes(), payload, rel)
            self.assertFalse((update/"obsolete.py").exists())
            update_verify = dc.verify_source_manifest(root=update, manifest_name=manifest_name, installed_tree=True)
            self.assertTrue(update_verify["ok"], update_verify)

            fresh = base / "fresh"
            fresh.mkdir()
            subprocess.run([
                "rsync", "-a", "--exclude", "__pycache__/", "--exclude", ".pytest_cache/",
                str(staged) + "/", str(fresh) + "/",
            ], check=True)
            fresh_verify = dc.verify_source_manifest(root=fresh, manifest_name=manifest_name)
            self.assertTrue(fresh_verify["ok"], fresh_verify)

    def test_installer_preflight_checks_release_hygiene_before_manifest_and_mutation(self):
        text = INSTALLER.read_text(encoding="utf-8")
        package = text[text.index("package_preflight()") : text.index("system_dependency_preflight()")]
        self.assertLess(package.index('verify_release_tree_hygiene_at "$STAGED_ROOT"'), package.index('verify_manifest_at "$STAGED_ROOT"'))
        self.assertLess(text.index("package_preflight"), text.index("INSTALLATION_STARTED=1"))
        self.assertIn('release-hygiene', text)
        self.assertIn('verify-manifest', text)

    def test_only_main_shell_may_run_support_capture_and_rollback(self):
        text = INSTALLER.read_text(encoding="utf-8")
        self.assertIn('MAIN_BASHPID="$BASHPID"', text)
        error = text[text.index("on_error()") : text.index("trap 'on_error")]
        guard = 'if [ "$BASHPID" != "$MAIN_BASHPID" ]'
        self.assertIn(guard, error)
        self.assertLess(error.index(guard), error.index('start_support_capture "pre_rollback"'))
        self.assertLess(error.index(guard), error.index("rollback_update"))


if __name__ == "__main__":
    unittest.main()
