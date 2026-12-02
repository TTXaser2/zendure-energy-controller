# SPDX-License-Identifier: AGPL-3.0-or-later
"""C31/C33: positive recorded flags require usable measurements."""
from contextlib import closing
import sqlite3

import pytest
from graph_core_v3 import (connect_graph_core, QUALITY_ZENDURE_POWER_VALID,
                           QUALITY_ZENDURE_SOC_VALID, ENTITY_QUALITY_POWER_VALID,
                           ENTITY_QUALITY_SOC_VALID)
from graph_core_v3_live import GraphCoreV3LiveSession
from measurement_db import extract_measurement_point
from tools.rebuild_graph_core_v3 import rebuild
from tests.test_v14_graph_evidence_retention_wp5 import _row, _unit, _write_v4

TS = 1782001200000

@pytest.mark.parametrize('path', ['live', 'rebuild'])
def test_positive_flags_require_usable_system_and_unit_measurements(tmp_path, path):
    # Negative/out-of-range SOC must not be legitimized by rounding; negative
    # power is a valid signed observation. No synthetic invalidity on missing data.
    observations = [(50, -90, True, True), ('', '', None, None),
                    ('NaN', 'Infinity', None, None), (-0.01, 0, None, True),
                    (100.01, -1, None, True), (100, 0, True, True)]
    rows = []
    for i, (soc, power, _, _) in enumerate(observations):
        unit = _unit('SYNTHETIC-QUALITY'); unit.update(soc_percent=soc, actual_power_w=power)
        row = _row(TS+i*60000, i+1, units=[unit]); row.update(zendure_soc_percent=soc, zendure_actual_power_w=power)
        rows.append(row)
    # Explicit negative evidence remains negative even without a numeric value.
    unit = _unit('SYNTHETIC-QUALITY'); unit.update(soc_percent='', actual_power_w='', soc_valid=False, power_valid=False)
    row = _row(TS+len(rows)*60000, len(rows)+1, units=[unit]); row.update(zendure_soc_percent='', zendure_actual_power_w='', soc_valid=False, actual_zendure_power_valid=False)
    rows.append(row); observations.append(('', '', False, False))
    db = tmp_path/'graph.sqlite3'
    if path == 'live':
        with closing(connect_graph_core(db)) as conn:
            GraphCoreV3LiveSession(run_id=(1<<62)+156).write_batch(conn,str(db),rows)
    else:
        src=tmp_path/'measurement.csv'; _write_v4(src,rows)
        rebuild([src],db,reset=True,progress_every=0)
    with closing(sqlite3.connect(db)) as conn:
        for table, socbit, powerbit in [('measurement_raw',QUALITY_ZENDURE_SOC_VALID,QUALITY_ZENDURE_POWER_VALID), ('measurement_entity_raw',ENTITY_QUALITY_SOC_VALID,ENTITY_QUALITY_POWER_VALID)]:
            flags=[v[0] for v in conn.execute(f'SELECT quality_flags FROM {table} ORDER BY ts_ms')]
            assert [bool(v&socbit) for v in flags]==[x[2] is True for x in observations]
            assert [bool(v&powerbit) for v in flags]==[x[3] is True for x in observations]
        for kind,index in [('ZENDURE_SOC_DATA',2),('ZENDURE_POWER_DATA',3)]:
            intervals=conn.execute('SELECT start_ms,end_ms,value_code FROM graph_intervals WHERE kind=? ORDER BY start_ms',(kind,)).fetchall()
            for i, obs in enumerate(observations):
                ts=TS+i*60000; expected=obs[index]
                codes=[code for start,end,code in intervals if start<=ts and (end is None or ts<end)]
                assert codes==([] if expected is None else ['VALID' if expected else 'INVALID'])
        assert conn.execute('SELECT zendure_actual_power_dw FROM measurement_raw ORDER BY ts_ms LIMIT 1').fetchone()[0]==-900
    for row,obs in zip(rows,observations):
        # Legacy V2 already requires a plausible numeric SOC.
        assert extract_measurement_point(row)['soc_valid']==obs[2]
