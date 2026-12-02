# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP91: generation-fenced HTTP publication and atomic report commit."""
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
import requests
from tests import test_v12_11_2_rc18_async_local_api as f
from tests.test_v18_3_wp2_http_identity import make_snapshot
from zendure_local_api import ZendureLocalApiWorker


def test_configuration_change_and_reader_cannot_interleave_report_commit():
    c,s,cfg,_=make_snapshot('HEADUNIT-1')
    worker=c.zendure_api_worker
    entered,release,change_started,read_started=(threading.Event() for _ in range(4))
    original=s.update_zendure_command_property
    def held(*args,**kwargs):
        if not entered.is_set():
            entered.set()
            assert release.wait(3)
        return original(*args,**kwargs)
    def change():
        acquired=worker._config_lock.acquire(blocking=False)
        if acquired:
            worker._config_lock.release()
        change_started.set()
        assert not acquired
        return worker.update_config(dict(cfg,ZENDURE_LOCAL_IP='192.0.2.99'))
    def read():
        acquired=s.lock.acquire(blocking=False)
        if acquired:
            s.lock.release()
        read_started.set()
        assert not acquired
        with s.lock:
            return s.battery_soc,s.actual_zendure_system_signed_power,s.zendure_command_smart_mode
    with patch.object(s,'update_zendure_command_property',side_effect=held), ThreadPoolExecutor(max_workers=3) as pool:
        apply=pool.submit(c.update_zendure_telemetry_from_local_api_snapshot,cfg)
        try:
            assert entered.wait(2)
            change_future=pool.submit(change)
            read_future=pool.submit(read)
            assert change_started.wait(2) and read_started.wait(2)
            # Both must wait for the transaction, not see a partial report.
            assert not change_future.done() and not read_future.done()
        finally:
            release.set()
        assert apply.result(2)
        assert change_future.result(2)==2
        assert read_future.result(2)==(66,444,1)
    c.update_zendure_telemetry_from_local_api_snapshot(dict(cfg,ZENDURE_LOCAL_IP='192.0.2.99'))
    assert s.battery_soc is None and s.last_zendure_power_update_epoch is None
    assert not s.zendure_local_api_snapshot_valid


def test_diagnostic_event_writing_is_outside_both_locks():
    c,s,cfg,events=make_snapshot('HEADUNIT-1')
    worker=c.zendure_api_worker
    checked=[]
    def check(*args):
        # Simulate concurrent diagnostics/config operations from the sink.
        # A direct synchronous check of the non-reentrant config lock cannot
        # hang a test in the event of regression.
        assert worker._config_lock.acquire(blocking=False)
        worker._config_lock.release()
        probe=[]
        def inspect():
            if s.lock.acquire(blocking=False):
                try: probe.append(s.battery_soc)
                finally: s.lock.release()
        t=threading.Thread(target=inspect)
        t.start(); t.join(2)
        assert not t.is_alive() and probe==[66]
        checked.append(args[1])
    with patch.object(c,'_write_local_api_runtime_event',side_effect=check):
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert 'local_api_snapshot_applied' in checked


@pytest.mark.parametrize('changes',[
    {'ZENDURE_LOCAL_IP':'192.0.2.99'},
    {'ZENDURE_LOCAL_API_SOC_PRIORITY':'pack_first'},
    {'ZENDURE_LOCAL_API_USE_FOR_TELEMETRY':False},
])
def test_controller_configuration_disagreement_revokes_admitted_report(changes):
    c,s,cfg,_=make_snapshot('HEADUNIT-1')
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc==66
    c.update_zendure_telemetry_from_local_api_snapshot(dict(cfg,**changes))
    assert not s.zendure_local_api_snapshot_valid
    assert s.battery_soc is None and s.last_zendure_power_update_epoch is None
    assert s._api_soc_received_monotonic is None
    # Returning to the old caller config is not permission to reuse revoked data.
    assert not c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc is None


@pytest.mark.parametrize('wall',[None,float('nan'),float('inf'),1e100])
def test_malformed_wall_receipt_does_not_synthesize_report_timestamp(wall):
    c,s,cfg,_=make_snapshot('HEADUNIT-1')
    c.zendure_api_worker._publish(last_success_wall_epoch=wall)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.zendure_local_api_snapshot_stale and s.local_api_soc is None
    assert not s.zendure_local_api_new_success_applied


@pytest.mark.parametrize('failure',[False,True])
def test_stopped_worker_cannot_publish_late_success_or_failure(failure):
    entered,release=threading.Event(),threading.Event()
    def delayed():
        entered.set()
        assert release.wait(3)
        if failure:
            raise requests.Timeout('synthetic old request')
        return f.payload(44)
    worker=ZendureLocalApiWorker(f.ScriptedClient([delayed]),f.api_config())
    worker.start()
    try:
        assert entered.wait(2)
        old_gen=worker.config_generation
        worker.request_stop()
        assert worker.config_generation==old_gen+1
        worker.request_stop()
        assert worker.config_generation==old_gen+1
    finally:
        release.set(); worker.join(3)
    assert not worker.is_alive()
    snapshot=worker.latest_snapshot()
    assert snapshot.data_success_sequence==0 and snapshot.successful_data is None
    assert snapshot.latest_error_code=='SUPERSEDED_CONFIG'
    assert snapshot.consecutive_error_count==0


def test_restart_requires_new_report_and_does_not_restore_pre_stop_data():
    c,s,cfg,_=make_snapshot('HEADUNIT-1')
    worker=c.zendure_api_worker
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    worker.request_stop()
    c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert s.battery_soc is None
    entered,release=threading.Event(),threading.Event()
    def delayed():
        entered.set()
        assert release.wait(3)
        return f.payload(72,222)
    worker._client.results=[delayed]
    worker.start()
    try:
        assert entered.wait(2)
        c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.battery_soc is None
        release.set()
        assert f.wait_until(lambda:worker.latest_snapshot().data_success_sequence==2)
        assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
        assert s.battery_soc==72 and s.actual_zendure_system_signed_power==222
    finally:
        release.set(); worker.request_stop(); worker.join(3)
    assert not worker.is_alive()


def test_worker_result_publication_holds_generation_guard():
    worker=ZendureLocalApiWorker(f.ScriptedClient([f.payload(44)]),f.api_config())
    entered,release,change_started=threading.Event(),threading.Event(),threading.Event()
    original=worker._publish
    def held(**changes):
        if changes.get('latest_attempt_ok') is True and not entered.is_set():
            entered.set()
            assert release.wait(3)
        return original(**changes)
    def change():
        acquired=worker._config_lock.acquire(blocking=False)
        if acquired:
            worker._config_lock.release()
        change_started.set()
        assert not acquired
        return worker.update_config(f.api_config(ZENDURE_LOCAL_IP='192.0.2.99'))
    with patch.object(worker,'_publish',side_effect=held), ThreadPoolExecutor(max_workers=1) as pool:
        worker.start()
        try:
            assert entered.wait(2)
            future=pool.submit(change)
            assert change_started.wait(2) and not future.done()
            release.set()
            assert future.result(2)==2
        finally:
            release.set(); worker.request_stop(); worker.join(3)
    assert not worker.is_alive()
