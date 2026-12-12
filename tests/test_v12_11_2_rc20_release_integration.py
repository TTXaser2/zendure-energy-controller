import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import version
from config_manager import DEFAULT_CONFIG


ROOT = Path(__file__).resolve().parents[1]


class Rc20ReleaseIntegrationTests(unittest.TestCase):
    def test_measurement_schema_is_not_release_version_alias(self):
        self.assertFalse(hasattr(version, "CSV_SCHEMA"))

    def test_migration_cli_check_apply_and_idempotence(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.json"
            cfg = dict(DEFAULT_CONFIG)
            cfg["DEVICE_ID"] = "TESTDEVICE"
            cfg["SERVICE_RESTART_COMMAND"] = "arbitrary shell"
            cfg["CUSTOM_EXTENSION"] = {"preserved": True}
            path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
            os.chmod(path, 0o600)
            backup = Path(td) / "config.before-rc20.json"

            check = subprocess.run(
                [sys.executable, str(ROOT / "tools/migrate_rc19_to_rc20.py"),
                 "--config", str(path), "--check-only", "--json"],
                cwd=ROOT, check=True, capture_output=True, text=True,
            )
            checked = json.loads(check.stdout)
            self.assertTrue(checked["changed"])
            self.assertNotEqual(checked["before_file_revision"], checked["after_file_revision"])
            self.assertIn("MIG-RC20-REMOVE-FREE-RESTART-COMMAND", checked["steps"])
            before = path.read_bytes()

            applied = subprocess.run(
                [sys.executable, str(ROOT / "tools/migrate_rc19_to_rc20.py"),
                 "--config", str(path), "--backup", str(backup), "--json"],
                cwd=ROOT, check=True, capture_output=True, text=True,
            )
            result = json.loads(applied.stdout)
            self.assertEqual("migrated", result["status"])
            self.assertEqual(before, backup.read_bytes())
            migrated = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("SERVICE_RESTART_COMMAND", migrated)
            self.assertEqual({"preserved": True}, migrated["CUSTOM_EXTENSION"])
            self.assertEqual(0o600, path.stat().st_mode & 0o777)
            self.assertEqual(0o600, backup.stat().st_mode & 0o777)

            second = subprocess.run(
                [sys.executable, str(ROOT / "tools/migrate_rc19_to_rc20.py"),
                 "--config", str(path), "--check-only", "--json"],
                cwd=ROOT, check=True, capture_output=True, text=True,
            )
            second_result = json.loads(second.stdout)
            self.assertFalse(second_result["changed"])
            self.assertEqual("no_op", second_result["status"])
            self.assertEqual([], second_result["steps"])


    def test_migration_accepts_rc19_unset_legacy_capacity_forms(self):
        from settings_runtime import migrate_rc19_to_rc20

        for legacy in (None, "", "   "):
            with self.subTest(legacy=legacy):
                migrated, steps = migrate_rc19_to_rc20({
                    "ZENDURE_BATTERY_CAPACITY_KWH": legacy,
                    "CUSTOM_EXTENSION": "preserved",
                })
                self.assertNotIn("ZENDURE_BATTERY_CAPACITY_KWH", migrated)
                self.assertNotIn("ZENDURE_BATTERY_CAPACITY_WH", migrated)
                self.assertEqual("preserved", migrated["CUSTOM_EXTENSION"])
                self.assertIn("MIG-RC20-REMOVE-CAPACITY-KWH", steps)

    def test_migration_accepts_rc19_numeric_string_capacity(self):
        from settings_runtime import migrate_rc19_to_rc20

        migrated, steps = migrate_rc19_to_rc20({
            "ZENDURE_BATTERY_CAPACITY_KWH": " 5.28 ",
        })
        self.assertEqual(5280, migrated["ZENDURE_BATTERY_CAPACITY_WH"])
        self.assertNotIn("ZENDURE_BATTERY_CAPACITY_KWH", migrated)
        self.assertIn("MIG-RC20-CAPACITY-KWH-TO-WH", steps)

    def test_migration_rejects_non_numeric_legacy_capacity(self):
        from settings_runtime import migrate_rc19_to_rc20

        for legacy in (True, "5,28", "invalid", 0, -1, "nan", "inf"):
            with self.subTest(legacy=legacy):
                with self.assertRaisesRegex(ValueError, "ZENDURE_BATTERY_CAPACITY_KWH_INVALID"):
                    migrate_rc19_to_rc20({"ZENDURE_BATTERY_CAPACITY_KWH": legacy})

    def test_installer_sequential_atomic_rollback_contract(self):
        script = (ROOT / "tools/install_zendure_controller.sh").read_text(encoding="utf-8")
        for marker in (
            'SUPPORTED_UPDATE', 'CLEAN_FRESH_INSTALL', 'AMBIGUOUS_OR_PARTIAL_INSTALL',
            'migrate_config_to_current.py', 'tools/v14_cutover.py verify',
            'start_support_capture "pre_rollback"', 'finalize_support_capture',
            'rollback_update', 'zec_restore_installation_tree "$TARGET" "$BACKUP" "$BACKUP_SHA256" "$BACKUP_SIZE" || restore_rc=$?',
            'evaluate_installation_readiness.py',
            'weder ready=true noch einen stabilen sicheren Übergangszustand',
            'zendure-controller-restart', 'visudo -cf', 'config-states/',
        ):
            self.assertIn(marker, script)
        # A restore return of 79 must hold, not restart the previous runtime.
        rollback = script.split("rollback_update() {", 1)[1].split("rollback_fresh() {", 1)[0]
        markers = ('zec_command_history_absent "$TARGET"',
                   'zec_restore_installation_tree "$TARGET" "$BACKUP" "$BACKUP_SHA256" "$BACKUP_SIZE" || restore_rc=$?',
                   'if [ "$restore_rc" -eq 79 ]; then\n      rollback_safety_hold; return 79',
                   '[ "$restore_rc" -eq 0 ] || return 1',
                   'zec_restore_root_artifacts', 'restore_previous_services || return 1')
        indices = [rollback.index(marker) for marker in markers]
        self.assertEqual(indices, sorted(indices))
        self.assertNotIn('SOURCE_MODE="V15_0_2"', script)
        self.assertNotIn("SERVICE_RESTART_COMMAND", script)
    def test_updater_has_no_mandatory_node_runtime_dependency(self):
        script = (ROOT / "tools/install_zendure_controller.sh").read_text(encoding="utf-8")
        self.assertIn("verify_manifest_at", script)
        self.assertIn("command -v node", script)
        self.assertIn("Node.js ist nicht installiert; Manifestnachweis bleibt maßgeblich", script)
        self.assertEqual(3, script.count("node --check"))
    def test_preflight_failure_does_not_touch_productive_services(self):
        script = (ROOT / "tools/install_zendure_controller.sh").read_text(encoding="utf-8")
        preflight = script.index('if [ "$PREFLIGHT_ONLY" -eq 1 ]')
        mutation = script.index("INSTALLATION_STARTED=1")
        regular_stop = script.index('echo "Stoppe bestehende ZEC-Dienste..."')
        self.assertLess(preflight, mutation)
        self.assertLess(mutation, regular_stop)
        self.assertIn("PRODUCTIVE_CHANGES=NONE", script[:mutation])
        error = script[script.index("on_error()"):script.index("trap 'on_error")]
        self.assertIn('if [ "$INSTALLATION_STARTED" -eq 1 ]', error)
        self.assertLess(error.index('start_support_capture "pre_rollback"'), error.index('if [ "$INSTALLATION_STARTED" -eq 1 ]'))
    def test_err_trap_is_not_inherited_into_preflight_subshell(self):
        script = (ROOT / "tools/install_zendure_controller.sh").read_text(encoding="utf-8")
        self.assertIn("set -Eeuo pipefail", script)
        self.assertIn("trap 'on_error $? $LINENO' ERR", script)
        self.assertIn("trap 'on_error $? $LINENO' EXIT", script)
        smoke = script[script.index("verify_runtime_readiness_smoke()"):script.index("package_preflight()")]
        self.assertIn("trap - ERR", smoke)
        preflight_exit = script[script.index('if [ "$PREFLIGHT_ONLY" -eq 1 ]'):script.index("INSTALLATION_STARTED=1")]
        self.assertIn("trap - ERR EXIT", preflight_exit)
    def test_preflight_disables_real_restart_and_escalates_resource_warnings(self):
        script = (ROOT / "tools/install_zendure_controller.sh").read_text(encoding="utf-8")
        self.assertIn('ZEC_INSTALLER_PREFLIGHT=1', script)
        self.assertIn('PYTHONWARNINGS="error::ResourceWarning"', script)
        web_ui = (ROOT / "web_ui.py").read_text(encoding="utf-8")
        self.assertIn('os.environ.get("ZEC_INSTALLER_PREFLIGHT") == "1"', web_ui)

    def test_release_manifest_must_not_ship_runtime_logs(self):
        import zipfile
        from tools import deployment_contract as deployment, package_composition as composition

        # Current release contract on a fresh synthetic tree; no legacy
        # manifest, real runtime log or database is a QA input.
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            root = base / "source"
            root.mkdir()
            (root / "version.py").write_text(f'APP_VERSION = "{version.APP_VERSION}"\n')
            (root / "tools").mkdir()
            (root / "tools/install_zendure_controller.sh").write_text("#!/bin/sh\nexit 0\n")
            manifest_name = "V" + version.APP_VERSION.replace(".", "_") + "_SOURCE_MANIFEST.sha256"
            self.assertTrue(deployment.build_source_manifest(root=root, manifest_name=manifest_name)["ok"])
            installer = {"version.py", "tools/install_zendure_controller.sh", manifest_name}
            classification = {name: {"disposition": "INSTALLER", "reason": "Current synthetic package"} for name in installer}
            (root / "logs").mkdir()
            log = "logs/runtime.log"
            db = "runtime.sqlite3"
            (root / log).write_text("synthetic runtime log\n")
            (root / db).write_bytes(b"synthetic runtime database")

            def plan():
                return composition.create_plan(root, version=version.APP_VERSION, build=version.APP_BUILD_ID,
                                               classification=classification, required=installer)

            with self.assertRaisesRegex(composition.CompositionError, "CLASSIFICATION_MISMATCH"):
                plan()
            for name in (log, db):
                classification[name] = {"disposition": "EVIDENCE", "reason": "Runtime data excluded from installer"}
            classification[db]["disposition"] = "INSTALLER"
            with self.assertRaisesRegex(composition.CompositionError, "PRIVATE_OR_VOLATILE_INSTALLER"):
                plan()
            classification[db]["disposition"] = "EVIDENCE"
            reviewed = plan()
            output = base / "out"
            output.mkdir()
            result = composition.build_archive(root, output, reviewed, "installer")
            extracted = base / "extracted"
            with zipfile.ZipFile(output / result["name"]) as archive:
                prefix = composition.archive_root(reviewed, "installer") + "/"
                self.assertEqual(installer, {name.removeprefix(prefix) for name in archive.namelist()})
                archive.extractall(extracted)
            package = extracted / prefix.rstrip("/")
            manifest = (package / manifest_name).read_text(encoding="utf-8")
            self.assertNotIn("./logs/", manifest)
            self.assertNotIn(".sqlite3", manifest)
            self.assertTrue(deployment.verify_complete_source_manifest(root=package, manifest_name=manifest_name)["ok"])
            (package / "logs").mkdir()
            (package / log).write_bytes((root / log).read_bytes())
            checked = deployment.verify_complete_source_manifest(root=package, manifest_name=manifest_name)
            self.assertFalse(checked["ok"])
            self.assertIn({"path": log, "reason": "UNLISTED_PACKAGE_FILE"}, checked["errors"])
            (package / log).unlink()
            (package / db).write_bytes((root / db).read_bytes())
            checked = deployment.verify_complete_source_manifest(root=package, manifest_name=manifest_name)
            self.assertFalse(checked["ok"])
            self.assertIn({"path": db, "reason": "RUNTIME_DATABASE"}, checked["errors"])

    def test_restart_helper_is_fixed_and_has_no_user_payload(self):
        helper = (ROOT / "systemd/zendure-controller-restart").read_text(encoding="utf-8")
        sudoers = (ROOT / "systemd/zendure-controller-sudoers").read_text(encoding="utf-8")
        self.assertEqual(
            "#!/bin/bash\nset -euo pipefail\n/bin/systemctl restart zendure-controller.service\n",
            helper,
        )
        self.assertIn("NOPASSWD: /usr/local/sbin/zendure-controller-restart", sudoers)
        self.assertNotIn("ALL", sudoers.split("NOPASSWD:", 1)[1])

    def test_example_config_is_valid_json_without_free_restart_command(self):
        cfg = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
        self.assertNotIn("SERVICE_RESTART_COMMAND", cfg)
        self.assertIn("HEADLESS_MODE", cfg)
        self.assertIn("UI_MODE", cfg)


if __name__ == "__main__":
    unittest.main()
