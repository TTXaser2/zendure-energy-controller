# SPDX-License-Identifier: AGPL-3.0-or-later
"""C31: admitted HTTP report age at actual status/measurement observation."""
from unittest.mock import patch

import pytest
from tests.test_v18_3_wp2_http_reselection import setup
from tests.test_v12_11_2_rc19_status_diagnostics_stabilization import payload
from measurement_v4 import build_v4_row


def producer():
    # Exact monotone receipt, independent of wall clock.
    with patch('time.monotonic', return_value=1002.0):
        c,s,cfg,events,b,wall,mono=setup(fallback=False,age=2)
    assert mono==1000 and s.zendure_local_api_snapshot_valid and not s.zendure_local_api_snapshot_stale
    return c,s,cfg,mono


@pytest.mark.parametrize('age,stale',[(29.999,False),(30.0,False),(30.0002,True),(61.0,True)])
def test_actual_status_and_measurement_use_same_unrounded_receipt_age(age,stale):
    c,s,cfg,mono=producer()
    with patch('time.monotonic',return_value=mono+age),patch('time.monotonic_ns',return_value=round((mono+age)*1e9)), \
         patch('time.time',return_value=1700000000-86400):
        snap=s.snapshot(); s.record_graph_point(10); row=s.graph_history[-1]
        assert snap['zendure_local_api_snapshot_stale'] is stale
        assert row['zendure_local_api_snapshot_stale'] is stale
        assert snap['zendure_local_api_last_success_age_s']==round(age,3)
        assert row['zendure_local_api_last_success_age_s']==round(age,3)
        v4=build_v4_row(cfg,row)
        assert v4['zendure_local_api_snapshot_stale']==('1' if stale else '0')
        diag=payload(cfg,snap)['diag']
        assert diag['api_snapshot_stale'] is stale
        if stale: assert 'Snapshot veraltet' in diag['api']
    # Diagnostic reads do not alter the controller-owned latch or renew receipt.
    assert not s.zendure_local_api_snapshot_stale
    assert s.zendure_local_api_last_success_monotonic==mono


@pytest.mark.parametrize('receipt',[None,float('nan'),float('inf'),1001.0])
def test_missing_or_invalid_receipt_does_not_claim_age_zero(receipt):
    _,s,cfg,_=producer();s.zendure_local_api_last_success_monotonic=receipt
    with patch('time.monotonic',return_value=1000.0),patch('time.monotonic_ns',return_value=1000000000000):
        snap=s.snapshot();s.record_graph_point(10);row=s.graph_history[-1]
    for item in (snap,row):
        assert item['zendure_local_api_snapshot_stale'] is True
        assert item['zendure_local_api_last_success_age_s'] is None


def test_prior_invalid_or_stale_admission_cannot_be_resurrected():
    _,s,cfg,mono=producer()
    with patch('time.monotonic',return_value=mono+1):
        s.zendure_local_api_snapshot_stale=True
        assert s.snapshot()['zendure_local_api_snapshot_stale'] is True
        s.zendure_local_api_snapshot_stale=False;s.zendure_local_api_snapshot_valid=False
        assert s.snapshot()['zendure_local_api_snapshot_stale'] is True
