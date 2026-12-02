import time
from pathlib import Path
from unittest.mock import patch

from state import ControllerState
from primary_storage_modbus import PrimaryStorageModbusWorker
from primary_limit_capture import qualify_primary_limit_context
from graph_core_v3_live import GraphCoreV3LiveSession,open_v3
from graph_primary_limit_history import query_primary_limits
from measurement_db import MeasurementDbWriter
from tests.test_v15_0_0_primary_storage_modbus import FakeClient, FakeClock

CFG={"SECOND_BATTERY_INTEGRATION_ENABLED":True,"SECOND_BATTERY_SOURCE_PROFILE":"modbus_template","SECOND_BATTERY_MODBUS_TEMPLATE":"sma_sunny_island","SECOND_BATTERY_MODBUS_HOST":"192.0.2.10","SECOND_BATTERY_MODBUS_PORT":502,"SECOND_BATTERY_MODBUS_UNIT_ID":3,"SECOND_BATTERY_DISPLAY_MAX_SOC_PERCENT":90,"SECOND_BATTERY_STALE_TIMEOUT_SECONDS":30,"INTERVAL_SECONDS":3}

def observed_state():
    s=ControllerState(); clock=FakeClock(time.monotonic()-1)
    worker=PrimaryStorageModbusWorker(s,CFG,client_factory=FakeClient,monotonic_fn=clock)
    worker.poll_once()
    s.update_data_validity_model(CFG)
    s.record_graph_point(10)
    return s,worker,dict(s.graph_history[-1])

def test_actual_modbus_capture_and_binding():
    s,w,row=observed_state()
    try:
        lo,hi,gap=qualify_primary_limit_context(CFG,row)
        assert lo.value_percent==19 and hi.value_percent==90 and gap==8000
        assert lo.source=='MODBUS_DISCHARGE_FLOOR' and hi.source=='DISPLAY_CONFIG'
        assert '192.0.2.10' not in str(row['_primary_limit_capture'])
        assert qualify_primary_limit_context(dict(CFG,SECOND_BATTERY_MODBUS_UNIT_ID=4),row)[:2]==(None,None)
        assert qualify_primary_limit_context(dict(CFG,SECOND_BATTERY_INTEGRATION_ENABLED=False),row)[:2]==(None,None)
    finally:w.stop()

def test_expiry_recomputed_at_capture_and_independent_max():
    s,w,row=observed_state()
    try:
        with s.lock:s.primary_storage_current_discharge_floor_last_update_monotonic=time.monotonic()-31
        # Deliberately do not refresh the previously positive validity flags.
        s.record_graph_point(10); row=dict(s.graph_history[-1])
        lo,hi,_=qualify_primary_limit_context(CFG,row);assert lo is None and hi.value_percent==90
        cfg=dict(CFG);del cfg['SECOND_BATTERY_DISPLAY_MAX_SOC_PERCENT']
        assert qualify_primary_limit_context(cfg,row)[:2]==(None,None)
    finally:w.stop()

def test_queue_to_real_sqlite_writer_and_duplicate_guard(tmp_path):
    s,w,row=observed_state();writer=MeasurementDbWriter();dbpath=tmp_path/'a5.sqlite3'
    try:
        cfg=dict(CFG,MEASUREMENT_DB_PATH=str(dbpath))
        with patch.object(writer,'_ensure_thread'):
            writer.enqueue(cfg,row)
        _,payload=writer._queue.get_nowait()
        assert '_primary_limit_capture' not in payload
        # A subsequent change to effective config cannot alter queued evidence.
        cfg['SECOND_BATTERY_DISPLAY_MAX_SOC_PERCENT']=70
        conn=open_v3(str(dbpath));session=GraphCoreV3LiveSession(run_id=7)
        try:
            assert session.write_batch(conn,str(dbpath),[payload])==1
            ts=int(round(float(row['epoch_s'])*1000))
            data=query_primary_limits(conn,[ts])['limits'];assert data['MIN'][0]['value_percent']==19 and data['MAX'][0]['value_percent']==90
            duplicate=dict(payload,_graph_primary_limits=(None,None,8000))
            assert session.write_batch(conn,str(dbpath),[duplicate])==0
            assert query_primary_limits(conn,[ts])['limits']==data
        finally:conn.close()
    finally:w.stop();writer.close()

def test_legacy_raw_floor_not_reinterpreted():
    row={'measurement_monotonic_ns':123,'primary_discharge_floor_supported':True,'primary_discharge_floor_valid':True,'primary_discharge_floor_fresh':True,'primary_discharge_floor_soc_percent':19}
    assert qualify_primary_limit_context(CFG,row)[:2]==(None,None)
