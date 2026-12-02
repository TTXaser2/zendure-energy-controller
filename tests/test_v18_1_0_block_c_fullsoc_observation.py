# SPDX-License-Identifier: AGPL-3.0-or-later
"""B01: observational-only, device-isolated 100%-SOC evidence contract."""
from __future__ import annotations

import sqlite3
import json
import io
import tarfile
import tempfile
import unittest
from datetime import datetime
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from battery_care_fullsoc_observation import FullSocObservationStore, full_soc_age_text
from tools.backup_zec_user_data import candidates, main as backup_user_data
from operational_events import OperationalEventJournal
from web_ui import build_status_view_payload
from status_page_v2 import _care_compact, _care_max_soc_help


T0 = 1793990000.0  # valid fixed epoch in 2026


def sample(percent: float | None, epoch: float = T0, *, fresh: bool = True):
    return {'care_soc_percent': percent, 'care_soc_fresh': fresh,
            'care_soc_sample_id': f'soc:{epoch:.6f}' if epoch else ''}


class FullSocObservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / 'zec_operational_events.sqlite3')
        self.conn = sqlite3.connect(self.db_path)
        self.store = FullSocObservationStore()
        self.store.prepare(self.conn)
        self.cfg = {'DEVICE_ID': 'zendure-headunit-A', 'BATTERY_CARE_ENABLED': False}

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_first_real_full_even_when_care_disabled_and_no_write_storm(self):
        self.assertIsNone(self.store.last_full_epoch('zendure-headunit-A'))
        self.assertFalse(self.store.observe(self.conn, self.cfg, sample(99), now=T0 + 1))
        self.assertEqual(0, self.conn.execute('SELECT COUNT(*) FROM battery_care_full_soc_observation').fetchone()[0])
        self.assertTrue(self.store.observe(self.conn, self.cfg, sample(100, T0 + 2), now=T0 + 3))
        self.assertEqual(T0 + 2, self.store.last_full_epoch('zendure-headunit-A'))
        for n in range(3, 50):
            self.assertFalse(self.store.observe(self.conn, self.cfg, sample(100, T0 + n), now=T0 + n + 1))
        self.assertEqual(1, self.conn.execute('SELECT COUNT(*) FROM battery_care_full_soc_observation').fetchone()[0])
        full, atfull, transition = self.conn.execute('SELECT last_full_epoch,at_full,transition_sample_epoch FROM battery_care_full_soc_observation').fetchone()
        self.assertEqual((T0 + 2, 1, T0 + 2), (full, atfull, transition))

    def test_reentry_after_genuine_below_full_creates_new_timestamp(self):
        self.store.observe(self.conn, self.cfg, sample(100), now=T0 + 1)
        self.assertFalse(self.store.observe(self.conn, self.cfg, sample(None, T0 + 1, fresh=False), now=T0 + 2))
        self.assertEqual(T0, self.store.last_full_epoch('zendure-headunit-A'))
        self.assertTrue(self.store.observe(self.conn, self.cfg, sample(99, T0 + 2), now=T0 + 3))
        self.assertEqual(T0, self.store.last_full_epoch('zendure-headunit-A'))
        self.assertTrue(self.store.observe(self.conn, self.cfg, sample(100, T0 + 4), now=T0 + 5))
        self.assertEqual(T0 + 4, self.store.last_full_epoch('zendure-headunit-A'))

    def test_stale_invalid_future_out_of_order_do_not_write(self):
        invalid = [sample(100, fresh=False), sample(100, T0 - 100, fresh=True),
                   sample(-1), sample(101), sample(float('nan')),
                   sample(100, T0 + 10), {'care_soc_fresh': True, 'care_soc_percent': 100, 'care_soc_sample_id': 'bad'}]
        for item in invalid:
            self.assertFalse(self.store.observe(self.conn, self.cfg, item, now=T0 + 1))
        self.assertIsNone(self.store.last_full_epoch('zendure-headunit-A'))
        self.assertTrue(self.store.observe(self.conn, self.cfg, sample(100, T0), now=T0 + 1))
        self.assertFalse(self.store.observe(self.conn, self.cfg, sample(99, T0 - 1), now=T0 + 1))
        self.assertEqual(T0, self.store.last_full_epoch('zendure-headunit-A'))

    def test_restart_retention_new_device_and_backup(self):
        self.assertTrue(self.store.observe(self.conn, self.cfg, sample(100), now=T0 + 1))
        # A journal retention policy only deletes operational_events rows.
        self.conn.execute('CREATE TABLE operational_events (id INTEGER PRIMARY KEY)')
        self.conn.execute('DELETE FROM operational_events')
        self.conn.commit()
        second = FullSocObservationStore()
        second.prepare(self.conn)
        # Restart with stale SOC must still restore the *historic* 100% age.
        self.assertFalse(second.observe(self.conn, self.cfg, sample(None, T0 + 59, fresh=False), now=T0 + 61))
        self.assertEqual(T0, second.last_full_epoch('zendure-headunit-A'))
        self.assertFalse(second.observe(self.conn, self.cfg, sample(100, T0 + 60), now=T0 + 61))
        self.assertEqual(T0, second.last_full_epoch('zendure-headunit-A'))
        cfg_b = {'DEVICE_ID': 'zendure-headunit-B', 'BATTERY_CARE_ENABLED': True}
        self.assertIsNone(second.last_full_epoch('zendure-headunit-B'))
        self.assertFalse(second.observe(self.conn, cfg_b, sample(99, T0 + 60), now=T0 + 61))
        self.assertIsNone(second.last_full_epoch('zendure-headunit-B'))
        self.assertTrue(second.observe(self.conn, cfg_b, sample(100, T0 + 70), now=T0 + 71))
        self.assertEqual(T0 + 70, second.last_full_epoch('zendure-headunit-B'))
        # SQLite's backup API is transaction-safe even with a WAL source DB.
        saved_path = str(Path(self.tmp.name) / 'backup.sqlite3')
        with closing(sqlite3.connect(saved_path)) as saved:
            self.conn.backup(saved)
        with closing(sqlite3.connect(saved_path)) as restored:
            restart = FullSocObservationStore()
            restart.prepare(restored)
            self.assertFalse(restart.observe(restored, cfg_b, sample(100, T0 + 75), now=T0 + 76))
            self.assertEqual(T0 + 70, restart.last_full_epoch('zendure-headunit-B'))
        self.assertEqual(T0, second.last_full_epoch('zendure-headunit-A'))

    def test_external_event_database_is_in_default_user_data_backup(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / 'installed'; target.mkdir()
            outside = root / 'external'; outside.mkdir()
            database = outside / 'zec_operational_events.sqlite3'
            with closing(sqlite3.connect(database)) as db:
                other = FullSocObservationStore()
                other.prepare(db)
                self.assertTrue(other.observe(db, self.cfg, sample(100), now=T0+1))
            (target/'config.json').write_text(json.dumps({
                'OPERATIONAL_EVENTS_DB_PATH': str(database), 'DEVICE_ID': 'zendure-headunit-A'
            }), encoding='utf-8')
            found = candidates(target, include_measurement=False)
            self.assertIn(database, found)
            # Default derived path beside an explicitly configured external
            # measurement database is equally restore-relevant.
            (target/'config.json').write_text(json.dumps({
                'OPERATIONAL_EVENTS_DB_PATH': '',
                'MEASUREMENT_DB_PATH': str(outside/'zec_measurements.sqlite3'),
                'DEVICE_ID': 'zendure-headunit-A'
            }), encoding='utf-8')
            self.assertIn(database, candidates(target, include_measurement=False))

    def test_relative_operational_path_resolves_under_install_target(self):
        # Backup is commonly launched outside /opt/zendure-controller.
        # A relative operational-events path must resolve against --target.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / 'installed'; target.mkdir()
            (target / 'logs').mkdir()
            database = target / 'logs' / 'zec_operational_events.sqlite3'
            with closing(sqlite3.connect(database)) as db:
                FullSocObservationStore().prepare(db)
            (target / 'config.json').write_text(json.dumps({
                'OPERATIONAL_EVENTS_DB_PATH': 'logs/zec_operational_events.sqlite3',
                'DEVICE_ID': 'headunit-A'
            }), encoding='utf-8')
            self.assertIn(database, candidates(target, include_measurement=False))

    def test_running_wal_events_db_backed_up_consistently_before_uninstall(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            target=root/'install';target.mkdir()
            outside=root/'external';outside.mkdir()
            output=root/'output';output.mkdir()
            database=outside/'zec_operational_events.sqlite3'
            (target/'config.json').write_text(json.dumps({
                'OPERATIONAL_EVENTS_DB_PATH':str(database),
                'DEVICE_ID':'headunit-A'
            }), encoding='utf-8')
            with closing(sqlite3.connect(database)) as live:
                live.execute('PRAGMA journal_mode=WAL')
                full=FullSocObservationStore()
                full.prepare(live)
                self.assertTrue(full.observe(live,{'DEVICE_ID':'headunit-A'},sample(100),now=T0+1))
                args=['backup_zec_user_data.py','--target',str(target),
                      '--output-dir',str(output),'--label','b01-test']
                with patch('sys.argv',args),patch('sys.stdout',new_callable=io.StringIO) as stream:
                    self.assertEqual(0,backup_user_data())
                    report=json.loads(stream.getvalue())
                record=next(x for x in report['files'] if x['source']==str(database))
                self.assertEqual('sqlite3_online_backup',record['backup_method'])
                with tarfile.open(report['archive'],'r:gz') as tar:
                    restored_bytes=tar.extractfile(record['archive_path']).read()
                restored=root/'restored.sqlite3';restored.write_bytes(restored_bytes)
                with closing(sqlite3.connect(restored)) as db:
                    last=db.execute('SELECT last_full_epoch,at_full FROM battery_care_full_soc_observation WHERE device_key=?',('headunit-A',)).fetchone()
                    self.assertEqual((T0,1),last)

    def test_bad_device_key_unknown_cannot_overwrite(self):
        for k in ('', 'REPLACE_WITH_ZENDURE_DEVICE_ID', None):
            cfg = {'DEVICE_ID': k}
            self.assertFalse(self.store.observe(self.conn, cfg, sample(100), now=T0 + 1))
        self.assertEqual(0, self.conn.execute('SELECT COUNT(*) FROM battery_care_full_soc_observation').fetchone()[0])

    def test_failures_are_non_controlling_and_cannot_claim_success(self):
        bad = sqlite3.connect(':memory:')
        bad.execute('CREATE TABLE battery_care_full_soc_observation (wrong TEXT)')
        with self.assertRaises(sqlite3.Error):
            self.store.observe(bad, self.cfg, sample(100), now=T0 + 1)
        self.assertIsNone(self.store.last_full_epoch('zendure-headunit-A'))
        bad.close()


class FullSocPresentationTests(unittest.TestCase):
    def test_local_age_and_unknown_future(self):
        when = datetime(2026, 11, 6, 15, 0).timestamp()
        self.assertEqual('100 % SoC zuletzt: heute', full_soc_age_text(when, now=when))
        self.assertEqual('100 % SoC zuletzt: gestern', full_soc_age_text(when - 86400, now=when))
        self.assertEqual('100 % SoC zuletzt vor 2 Tagen', full_soc_age_text(when - 2*86400, now=when))
        self.assertEqual('100 % SoC zuletzt: —', full_soc_age_text(None, now=when))
        self.assertEqual('100 % SoC zuletzt: —', full_soc_age_text(when + 86400, now=when))

    def test_cached_journal_read_has_no_sqlite_access(self):
        cfg = {'DEVICE_ID': 'headunit-A', 'OPERATIONAL_EVENTS_DB_PATH': ':memory:'}
        j = OperationalEventJournal(lambda: cfg, None)
        with patch.object(j, '_connect', side_effect=AssertionError('HTTP may not access DB')):
            self.assertIsNone(j.full_soc_last_epoch(cfg))

    def test_care_display_only_when_enabled_and_visible(self):
        # Care disabled must not expose the historical observation in standard cards.
        basic = {'DEVICE_ID': 'headunit-A', 'BATTERY_CARE_ENABLED': False,
                 'MAX_SOC_PERCENT': 99, 'MAX_CHARGE_POWER_W': 2400}
        without = build_status_view_payload(basic, {'current_mode': 'AUTO', 'battery_soc': 100},
            full_soc_observed_epoch=T0)
        self.assertFalse(without['zendure']['care']['full_soc_line'])
        # Active care configuration alone is not proof of active protection.
        basic['BATTERY_CARE_ENABLED'] = True
        unknown = build_status_view_payload(basic, {'current_mode': 'AUTO', 'battery_soc': 100},
            full_soc_observed_epoch=None)
        self.assertFalse(unknown['zendure']['care']['full_soc_line'])
        # When the actual Care box is operational, unknown remains unknown.
        with patch('web_ui.in_care_season', return_value=True):
            # Keep a pure UI contract: renderers never write to observations.
            care = {'visible': True, 'title': 'Schutz aktiv', 'detail': 'ZEC-Entladegrenze aktiv',
                    'tone': 'ok', 'full_soc_line': full_soc_age_text(None)}
            html = _care_compact({'care': care})
            self.assertIn('100 % SoC zuletzt: —', html)
            self.assertIn('data-zec-care-full-soc', html)

    def test_real_active_care_payload_and_renderer(self):
        now = datetime(2026, 11, 6, 15, 0).timestamp()
        cfg = {'BATTERY_CARE_ENABLED': True, 'MAX_SOC_PERCENT': 99,
               'MAX_CHARGE_POWER_W': 2400, 'MIN_SOC_PERCENT': 10}
        snap = {'current_mode': 'AUTO', 'battery_soc': 77,
                'care_in_season': True, 'care_policy_valid': True}
        with patch('battery_care_fullsoc_observation.time.time', return_value=now):
            payload = build_status_view_payload(cfg, snap, full_soc_observed_epoch=now-2*86400)
        care = payload['zendure']['care']
        self.assertTrue(care['visible'])
        self.assertEqual('100 % SoC zuletzt vor 2 Tagen', care['full_soc_line'])
        self.assertIn('100 % SoC zuletzt vor 2 Tagen', _care_compact({'care': care}))
        payload_unknown = build_status_view_payload(cfg, snap, full_soc_observed_epoch=None)
        self.assertEqual('100 % SoC zuletzt: —', payload_unknown['zendure']['care']['full_soc_line'])
        cfg['BATTERY_CARE_ENABLED'] = False
        payload_off = build_status_view_payload(cfg, snap, full_soc_observed_epoch=now-2*86400)
        self.assertEqual('', payload_off['zendure']['care']['full_soc_line'])

    def test_only_bounded_help_when_max_under_100(self):
        self.assertIn('Netzbezug möglich', _care_max_soc_help({'MAX_SOC_PERCENT': 99}))
        self.assertEqual('', _care_max_soc_help({'MAX_SOC_PERCENT': 100}))
        self.assertEqual('', _care_max_soc_help({'MAX_SOC_PERCENT': None}))
        self.assertNotIn('garantiert', _care_max_soc_help({'MAX_SOC_PERCENT': 99}).lower())


if __name__ == '__main__':
    unittest.main()
