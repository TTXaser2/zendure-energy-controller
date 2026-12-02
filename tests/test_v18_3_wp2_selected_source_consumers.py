# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP102: selected AC/SOC source provenance is not a transport status."""
from datetime import datetime
from unittest.mock import patch

import pytest
from graph_core_v3 import SparseStateBuilder, connect_graph_core
from measurement_v4 import build_v4_row
from measurement_v4_contract import SOURCE_VALUES
from tests.test_measurement_v4_writer import base_row
from tests.test_v18_3_wp2_http_reselection import setup
from tests.test_v18_3_wp2_pack_inventory import send
from web_ui import current_signals_payload, _append_live_soc_day_point


def selected_row(s, cfg):
    s.record_graph_point(10)
    return build_v4_row(cfg, s.graph_history[-1])


@pytest.mark.parametrize('fallback, label, code', [(True,'MQTT','ZENDURE_MQTT'), (False,'Lokale API','ZENDURE_HTTP')])
def test_live_producers_and_measurement_independent_from_shared_label(fallback,label,code):
    _,s,cfg,_,_,_,_=setup(fallback=fallback)
    s.zendure_telemetry_source='misleading shared label'
    snap=s.snapshot()
    ready=s.readiness_snapshot()
    assert snap['zendure_ac_source']==ready['zendure_ac_source']==label
    assert snap['zendure_soc_source']==ready['zendure_soc_source']==label
    row=selected_row(s,cfg)
    assert row['zendure_actual_power_source']==row['zendure_soc_source']==code
    sig={r['signal']:r for r in current_signals_payload(snap)}
    assert sig['Zendure Ist']['source']==sig['SOC']['source']==label
    assert _append_live_soc_day_point([],snap,datetime.now().date())[0]['source']==label


def test_mixed_ac_pair_is_not_mqtt_soc_or_transport_status():
    _,s,cfg,_,b,_,_=setup()
    send(b,'HEADUNIT-1','gridInputPower','bad')
    assert s.snapshot()['zendure_ac_source']=='MQTT + Lokale API'
    row=selected_row(s,cfg)
    assert row['zendure_actual_power_source']=='ZENDURE_MIXED'
    assert row['zendure_soc_source']=='ZENDURE_MQTT'


def test_missing_selected_ac_and_soc_not_labelled_as_other_property():
    _,s,cfg,_,b,_,_=setup()
    with s.lock:
        s._invalidate_selected_power_fields_locked()
        s._invalidate_selected_soc_locked()
        s.zendure_telemetry_source='MQTT'
    row=selected_row(s,cfg)
    assert row['zendure_actual_power_source']==row['zendure_soc_source']=='UNKNOWN'
    assert not s.snapshot()['actual_zendure_power_valid']


def test_stale_provenance_does_not_assert_validity():
    _,s,cfg,_,_,_,mono=setup(fallback=False)
    with patch('time.monotonic',return_value=mono+120),patch('time.monotonic_ns',return_value=int((mono+120)*1e9)):
        snap=s.snapshot()
        assert snap['zendure_ac_source']=='Lokale API'
        assert not snap['actual_zendure_power_valid']
        assert {r['signal']:r for r in current_signals_payload(snap)}['Zendure Ist']['status']=='ungültig'


def test_legacy_writer_input_without_new_provenance_not_reinterpreted():
    row=base_row();row['zendure_telemetry_source']='Lokale API';row['raw_zendure_soc_source']='Lokale API'
    out=build_v4_row({},row)
    assert out['zendure_actual_power_source']==out['zendure_soc_source']=='UNKNOWN'


def test_v3_source_intervals_preserve_historical_unknown_and_new_codes(tmp_path):
    conn=connect_graph_core(tmp_path/'graph.sqlite')
    try:
        builder=SparseStateBuilder(conn)
        for ts,code in enumerate(('UNKNOWN','ZENDURE_HTTP','ZENDURE_MIXED','ZENDURE_MQTT'),100):
            assert code in SOURCE_VALUES
            builder.observe(ts,{'zendure_actual_power_source':code,'zendure_soc_source':'ZENDURE_HTTP'})
        builder.close(104)
        assert [r[0] for r in conn.execute("SELECT value_code FROM graph_intervals WHERE kind='ZENDURE_POWER_SOURCE' ORDER BY start_ms")]==['UNKNOWN','ZENDURE_HTTP','ZENDURE_MIXED','ZENDURE_MQTT']
    finally:
        conn.close()
