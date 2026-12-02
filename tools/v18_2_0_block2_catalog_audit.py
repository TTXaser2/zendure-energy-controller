#!/usr/bin/env python3
"""Read-only Freies Lagebild graph catalog proof. No new data/series assumed."""
from __future__ import annotations
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from graph_core_v3 import SYSTEM_SERIES_BY_ID, ENTITY_SERIES_BY_ID
from graph_query_service import GraphQueryService
from graph_workspace import workspace_manifest

def audit():
    manifest=workspace_manifest(GraphQueryService(cache_max_entries=0).catalog())
    system=manifest['catalog']['series']; entity=manifest['catalog']['entity_series']
    system_ids={v['series_id'] for v in system}; entity_ids={v['series_id'] for v in entity}
    allowed={'W','%'}
    problems=[]
    if system_ids!=set(SYSTEM_SERIES_BY_ID):problems.append('SYSTEM_CATALOG_NOT_PERSISTED_SCHEMA')
    if entity_ids!=set(ENTITY_SERIES_BY_ID):problems.append('ENTITY_CATALOG_NOT_PERSISTED_SCHEMA')
    if any(s['unit'] not in allowed for s in system+entity):problems.append('UNEXPECTED_UNIT')
    if manifest.get('max_selected_series')!=18:problems.append('MAX_SERIES_REGRESSION')
    excluded={'care_enabled','care_stage','care_grid_cap_w','control_reason','limiter','last_full_soc_days','battery_care_stage_transition'}
    if excluded & system_ids:problems.append('CATEGORY_AS_NUMERIC')
    return {'status':'PASS' if not problems else 'FAIL','problems':problems,
        'system_series':system,'entity_series':entity,'max_selected_series':18,
        'excluded_context_or_journal_fields':sorted(excluded),
        'catalog_is_metadata_not_coverage_proof':True,'new_v3_numeric_series_added':0}

if __name__=='__main__':
    print(json.dumps(audit(),ensure_ascii=False,indent=2))
    raise SystemExit(0 if audit()['status']=='PASS' else 2)
