"""Policy truth vs. historic unknown, across local season/date/DST boundaries."""
from datetime import datetime,timezone

import pytest

from graph_battery_care_context import care_context_at_ms,care_config_context_segments


def ms(date):
    return int(datetime.fromisoformat(date).astimezone(timezone.utc).timestamp()*1000)


def row(ts=0,enabled=1,**kw):
    r=dict(effective_from_ms=ts,config_control_hash='historic-hash',known=True,
        care_enabled=enabled,care_start='10-15',care_end='03-15',
        care_r=35,care_n=25,care_e=15,care_grid_cap_w=None,care_grid_cap_known=False)
    r.update(kw)
    return r


def context(rows,at):
    return care_context_at_ms(rows,ms(at),timezone_name='Europe/Berlin')


def test_absent_history_does_not_mean_disabled():
    assert context([], '2026-11-10T12:00:00+01:00')['state']=='UNKNOWN_CONFIG'


def test_do_not_backdate_future_config_row():
    r=row(ts=ms('2026-11-11T00:00:00+01:00'))
    assert context([r], '2026-11-10T23:59:59+01:00')['state']=='UNKNOWN_CONFIG'


def test_disabled_history_overrides_season_missing():
    assert context([row(enabled=0, care_start=None)],'2026-11-10T12:00:00+01:00')['state']=='DISABLED'


def test_old_null_unknown_does_not_default_to_off():
    assert context([row(known=False,enabled=0)],'2026-11-10T12:00:00+01:00')['state']=='UNKNOWN_CONFIG'
    assert context([row(enabled=None)],'2026-11-10T12:00:00+01:00')['state']=='UNKNOWN_CONFIG'


def test_cross_year_and_season_inclusive():
    r=row()
    for day in ['2026-10-15T12:00:00+02:00','2026-12-31T12:00:00+01:00','2027-01-01T12:00:00+01:00','2027-03-15T12:00:00+01:00']:
        assert context([r],day)['state']=='ENABLED_MONITORING'
    assert context([r],'2027-03-16T12:00:00+01:00')['state']=='OUTSIDE_SEASON'
    assert context([r],'2026-09-15T12:00:00+02:00')['state']=='OUTSIDE_SEASON'


def test_invalid_season_is_unknown_not_outside():
    assert context([row(care_start='02-29')], '2026-11-10T12:00:00+01:00')['state']=='UNKNOWN_CONFIG'


def test_invalid_policy_thresholds_unknown_inside_season():
    assert context([row(care_n=35)], '2026-11-10T12:00:00+01:00')['state']=='UNKNOWN_CONFIG'


def test_cap_legacy_unknown_vs_explicit_none_vs_observed_watts():
    at='2026-11-10T12:00:00+01:00'
    assert context([row()],at)['cap_known'] is False
    valid=context([row(care_grid_cap_known=1,care_grid_cap_w=None)],at)
    assert valid['cap_known'] is True and valid['cap_w'] is None
    valid=context([row(care_grid_cap_known=1,care_grid_cap_w=450)],at)
    assert valid['cap_known'] is True and valid['cap_w']==450
    assert context([row(care_grid_cap_known=1,care_grid_cap_w=-1)],at)['cap_known'] is False


def test_segments_split_on_valid_config_transition_without_fake_episode():
    a=ms('2026-11-10T00:00:00+01:00');b=ms('2026-11-10T12:00:00+01:00');c=ms('2026-11-11T00:00:00+01:00')
    items=care_config_context_segments([row(ts=a,enabled=0),row(ts=b,enabled=1)],a,c,timezone_name='Europe/Berlin')
    assert [x['state'] for x in items]==['DISABLED','ENABLED_MONITORING']
    assert [x['start_ms'] for x in items]==[a,b]
    assert all(x['continuity']=='POLICY_CONTEXT_ONLY_NOT_EPISODE' for x in items)


def test_dst_spring_day_has_23_hours_and_correct_midnight():
    a=ms('2026-03-29T00:00:00+01:00'); b=ms('2026-03-30T00:00:00+02:00')
    result=care_config_context_segments([row()],a,b,timezone_name='Europe/Berlin')
    assert len(result)==1 and result[0]['end_ms']-result[0]['start_ms']==23*3600*1000


def test_dst_fall_day_has_25_hours_and_correct_midnight():
    a=ms('2026-10-25T00:00:00+02:00'); b=ms('2026-10-26T00:00:00+01:00')
    result=care_config_context_segments([row()],a,b,timezone_name='Europe/Berlin')
    assert len(result)==1 and result[0]['end_ms']-result[0]['start_ms']==25*3600*1000


def test_missing_history_until_inside_window_is_unknown_before():
    a=ms('2026-11-10T00:00:00+01:00');b=ms('2026-11-10T08:00:00+01:00');c=ms('2026-11-11T00:00:00+01:00')
    segs=care_config_context_segments([row(ts=b)],a,c,timezone_name='Europe/Berlin')
    assert [s['state'] for s in segs]==['UNKNOWN_CONFIG','ENABLED_MONITORING']


@pytest.mark.parametrize('start,end,count',[(0,0,100),(0,49*3600000,100),(0,3600000,0),(0,3600000,101)])
def test_invalid_window_or_budget_rejected(start,end,count):
    with pytest.raises(ValueError):
        care_config_context_segments([row()],start,end,timezone_name='Europe/Berlin',max_segments=count)


def test_invalid_timezone_fails_without_fallback():
    with pytest.raises(ValueError,match='TIMEZONE'):
        care_context_at_ms([row()],0,timezone_name='Mars/Unknown')
