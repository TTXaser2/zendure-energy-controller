# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: source and quality intervals must remain separate through live and rebuild."""
import sqlite3
import pytest
from graph_core_v3 import connect_graph_core, QUALITY_ZENDURE_POWER_VALID, QUALITY_ZENDURE_SOC_VALID
from graph_core_v3_live import GraphCoreV3LiveSession
from tools.rebuild_graph_core_v3 import rebuild
from tests.test_v14_graph_evidence_retention_wp5 import _row, _write_v4

START=1_782_001_200_000


def observations():
    result=[]
    for i,(power,soc,source) in enumerate([(True,True,'ZENDURE_HTTP'),(None,False,'ZENDURE_MIXED'),(False,None,'UNKNOWN'),(True,True,'ZENDURE_MQTT')]):
        row=_row(START+i*3000,i+1)
        row.pop('actual_zendure_power_valid'); row.pop('soc_valid')
        row['zendure_actual_power_valid']=power
        row['zendure_soc_valid']=soc
        row['zendure_actual_power_source']=source
        row['zendure_soc_source']='ZENDURE_HTTP' if i<2 else 'UNKNOWN' if i==2 else 'ZENDURE_MQTT'
        result.append(row)
    return result


@pytest.mark.parametrize('path',['live','rebuild'])
def test_quality_gaps_remain_unasserted_independent_of_numeric_values_and_sources(tmp_path,path):
    db=tmp_path/'graph.sqlite3'; rows=observations()
    if path=='live':
        conn=connect_graph_core(db)
        try:
            writer=GraphCoreV3LiveSession(run_id=(1<<62)+886)
            writer.write_batch(conn,str(db),rows[:1]);writer.write_batch(conn,str(db),rows[1:])
        finally:conn.close()
    else:
        src=tmp_path/'measurement_v4.csv'
        # The legacy CSV writer uses blank fields for unavailable observations;
        # Python None must not accidentally be serialized as the text 'None'.
        _write_v4(src,[{k:'' if v is None else v for k,v in row.items()} for row in rows])
        rebuild([src],db,reset=True,progress_every=0)
    conn=sqlite3.connect(db)
    try:
        def intervals(kind):
            return conn.execute('SELECT start_ms,end_ms,value_code FROM graph_intervals WHERE kind=? ORDER BY start_ms',(kind,)).fetchall()
        p=intervals('ZENDURE_POWER_DATA');s=intervals('ZENDURE_SOC_DATA')
        assert p[:2]==[(START,START+3000,'VALID'),(START+6000,START+9000,'INVALID')]
        assert s[:2]==[(START,START+3000,'VALID'),(START+3000,START+6000,'INVALID')]
        assert p[2][0]==s[2][0]==START+9000 and p[2][2]==s[2][2]=='VALID'
        assert len(p)==len(s)==3
        assert [r[2] for r in intervals('ZENDURE_POWER_SOURCE')]==['ZENDURE_HTTP','ZENDURE_MIXED','UNKNOWN','ZENDURE_MQTT']
        assert [r[2] for r in intervals('ZENDURE_SOC_SOURCE')]==['ZENDURE_HTTP','UNKNOWN','ZENDURE_MQTT']
        flags=conn.execute('SELECT quality_flags FROM measurement_raw ORDER BY ts_ms').fetchall()
        assert [bool(r[0]&QUALITY_ZENDURE_POWER_VALID) for r in flags]==[True,False,False,True]
        assert [bool(r[0]&QUALITY_ZENDURE_SOC_VALID) for r in flags]==[True,False,False,True]
    finally:conn.close()
