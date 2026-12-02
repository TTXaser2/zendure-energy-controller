# SPDX-License-Identifier: AGPL-3.0-or-later
"""F07: absent and invalid temperature observations are different."""
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp2_pack_source_selection import setup, metric
from tests.test_v18_3_wp2_pack_inventory import send, publish_report
from tests.test_v12_11_2_rc18_async_local_api import payload


def temp(s, pack='PACK-1'):
    return metric(s, 'temperature_c', pack)


@pytest.mark.parametrize('pack,prop', [('PACK-1','maxTemp'), ('HEADUNIT-1','hyperTmp')])
def test_invalid_live_mqtt_falls_back_without_renewing_http(pack, prop):
    c,s,cfg,b=setup()
    before=temp(s, pack)['observations']['Lokale API']
    send(b,pack,prop,'55')
    assert temp(s,pack)['selected']['source']=='MQTT'  # existing temperature policy
    send(b,pack,prop,'invalid')
    m=temp(s,pack)
    assert not m['observations']['MQTT']['valid_value']
    assert m['selected']['source']=='Lokale API'
    assert m['selected']['received_monotonic']==before['received_monotonic']
    assert m['selected']['value']==before['value']
    assert m['observations']['MQTT']['generation'] is not None


@pytest.mark.parametrize('invalid',[None, True, 'bad', {'bad': 1}, float('nan')])
def test_http_omission_retains_receipt_but_explicit_invalid_revokes(invalid):
    c,s,cfg,b=setup()
    before=temp(s)['observations']['Lokale API']['received_monotonic']
    report=payload(); report['packData'][0].pop('maxTemp'); report['properties'].pop('hyperTmp')
    publish_report(c,report,2); assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert temp(s)['selected']['received_monotonic']==before
    assert temp(s,'HEADUNIT-1')['selected']['source']=='Lokale API'
    report['packData'][0]['maxTemp']=invalid; report['properties']['hyperTmp']=invalid
    publish_report(c,report,3); assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    for pack in ('PACK-1','HEADUNIT-1'):
        m=temp(s,pack)
        assert m['selected']['value'] is None
        assert not m['observations']['Lokale API']['valid_value']
        assert m['observations']['Lokale API']['received_monotonic']>before
    assert s.current_battery_temperature_c is None
    assert s.highest_battery_temperature_c is not None


def test_invalid_watermark_rejects_old_and_equal_receipt():
    c,s,cfg,b=setup(); send(b,'PACK-1','maxTemp','bad')
    invalid=temp(s)['observations']['MQTT']
    for delta in (-0.01,0):
        s.update_zendure_battery_metrics('MQTT',[{'pack_sn':'PACK-1','temperature_c':60}],
            invalid['received_epoch'],received_monotonic=invalid['received_monotonic']+delta,
            cfg=cfg,generation=invalid['generation'])
        assert temp(s)['observations']['MQTT']['valid_value'] is False
    send(b,'PACK-1','maxTemp','60'); assert temp(s)['selected']['value']==60


def test_retained_temperature_does_not_undo_invalid_watermark():
    c,s,cfg,b=setup(); send(b,'PACK-1','maxTemp','bad')
    before=temp(s)['observations']['MQTT']
    b.on_message(None,None,SimpleNamespace(topic='Zendure/sensor/PACK-1/maxTemp',payload=b'60',retain=True))
    assert temp(s)['observations']['MQTT']['received_monotonic']==before['received_monotonic']
    assert not temp(s)['observations']['MQTT']['valid_value']


def test_temperature_watermarks_removed_with_inventory_and_context():
    c,s,cfg,b=setup(); send(b,'PACK-1','maxTemp','bad')
    report=payload(); report['packData']=[]
    publish_report(c,report,2); assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert 'PACK-1' not in s._pack_temperature_context
    assert 'PACK-1' not in s._pack_temperature_received_monotonic
    s.bind_command_readback_context('HEADUNIT-2')
    assert not s._pack_temperature_context
    assert not s._pack_temperature_received_monotonic


@pytest.mark.parametrize("clock_start", [1000.0, 2008.0, 1048576.0])
def test_temperature_current_diagnostics_exact_boundary_and_no_history_clock_leak(clock_start):
    # Use exactly representable start/boundary values; do not change the
    # production threshold to accommodate floating-point fixture arithmetic.
    with patch('time.monotonic', return_value=clock_start):
        c,s,cfg,b=setup(); stamp=temp(s)['selected']['received_monotonic']
    assert stamp == clock_start
    assert (stamp + 120) - stamp == 120
    for age,current in [(119.999,True),(120,True),(120.001,False)]:
        with patch('state.time.monotonic',return_value=stamp+age):
            snap=s.snapshot()
            m=snap['zendure_pack_property_observations']['PACK-1']['properties']['temperature_c']
            assert m['observations']['Lokale API']['current'] is current
            assert m['selected']['current'] is current
            assert 'received_monotonic' not in next(e for e in snap['zendure_battery_details'] if e['pack_sn']=='PACK-1')['temperature_sources']['Lokale API']
