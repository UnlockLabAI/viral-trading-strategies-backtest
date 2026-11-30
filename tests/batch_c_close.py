"""Hand E3 tests for new strategies' non-stock final-C administrative endpoints."""
import json
import numpy as np
import pandas as pd
from engine.safety import ROOT

def test_mixed_endpoints():
    from engine.close_endpoint_c import distribution_c
    ts=pd.to_datetime(['2025-01-06 09:30','2025-01-06 09:31','2025-01-07 09:30','2025-01-07 09:31']).tz_localize('America/New_York').tz_convert('UTC')
    f=pd.DataFrame({'timestamp':ts,'open':[100.,101,100,101],'high':[100.,121,100,121],
        'low':[100.,101,100,101],'close':[100.,120,100,120]})
    t=pd.DataFrame([dict(direction=1,hold_minutes=2,exit_index=1,exit_time=ts[1]+pd.Timedelta(minutes=1),exit_price=120.,exit_at_open=False),
        dict(direction=-1,hold_minutes=1,exit_index=1,exit_time=ts[1],exit_price=101.,exit_at_open=True)])
    mask=np.array([True,False,True,False])
    d,flags=distribution_c(f,t,1000,20261124,2.,eligible_mask=mask,symbol='XAU')
    np.testing.assert_allclose(d,.0948,rtol=0,atol=1e-12);assert flags.tolist()==[True,False]
    # Without a C endpoint the old exact O-only pool has no two-minute pair.
    from engine.random_control import matched_distribution_exact
    try:matched_distribution_exact(f,t.iloc[:1],eligible_mask=mask)
    except ValueError:pass
    else:raise AssertionError('fixture should have no O-only 2-minute endpoint')
    normal=t.iloc[1:].copy()
    from engine.random_control import matched_distribution
    a=matched_distribution(f,normal,1000,20261124,2.,eligible_mask=mask,symbol='XAU')
    b,flags=distribution_c(f,normal,1000,20261124,2.,eligible_mask=mask,symbol='XAU')
    np.testing.assert_array_equal(a,b);assert not flags.any()
    window=np.array([True,False,False,False])
    f.loc[3,['high','close']]=[141.,140.]
    d,flags=distribution_c(f,t.iloc[:1],1000,20261124,eligible_mask=np.ones(4,bool),symbol='XAU',entry_mask=window)
    np.testing.assert_allclose(d,.20,rtol=0,atol=1e-12)
    return dict(mixed_exact_mean=.0948,last_C=.20,ordinary_short_O=-.01,old_O_only_pool_empty=True,no_C_original_distribution_identical=True)

def test_day17_and_boundaries():
    from engine.close_endpoint_c import distribution_c
    ts=pd.date_range('2025-01-06 16:58',periods=4,freq='min',tz='America/New_York').tz_convert('UTC')
    f=pd.DataFrame({'timestamp':ts,'open':[100.,101,70,71],'high':[100.,121,70,71],
        'low':[100.,101,70,71],'close':[100.,120,70,71]})
    t=pd.DataFrame([dict(direction=1,hold_minutes=2,exit_index=1,exit_time=ts[1]+pd.Timedelta(minutes=1),exit_price=120.,exit_at_open=False)])
    mask=np.array([True,False,False,False])
    d,flags=distribution_c(f,t,1000,20261124,day_end_hour=17,eligible_mask=mask,symbol='XAU')
    np.testing.assert_allclose(d,.20,rtol=0,atol=1e-12);assert flags.all()
    f['segment']=[0,1,1,1]
    try:distribution_c(f,t,1000,20261124,day_end_hour=17,eligible_mask=mask,symbol='XAU')
    except ValueError:pass
    else:raise AssertionError('E6 cannot cross segment even to a C endpoint')
    for day,hours in [('2025-03-08',23),('2025-11-01',25)]:
        start=pd.Timestamp(day+' 17:00').tz_localize('America/New_York')
        end=(pd.Timestamp(day)+pd.Timedelta(days=1,hours=17)).tz_localize('America/New_York')
        stamps=pd.DatetimeIndex([start,end-pd.Timedelta(minutes=1),end]).tz_convert('UTC')
        f=pd.DataFrame({'timestamp':stamps,'open':[100.,101,70],'high':[100.,121,70],
            'low':[100.,101,70],'close':[100.,120,70]})
        t=pd.DataFrame([dict(direction=1,hold_minutes=hours*60,exit_index=1,exit_time=stamps[2],exit_price=120.,exit_at_open=False)])
        d,_=distribution_c(f,t,1000,20261124,day_end_hour=17,eligible_mask=np.array([True,False,False]),symbol='XAU')
        np.testing.assert_allclose(d,.20,rtol=0,atol=1e-12)
    return dict(NY17_close=.20,wrong_next_O=-.30,E6_forbidden_cross_segment=True)

def run_close_tests():
    rows=[]
    for name,fn in [('C_E3_mixed_endpoints',test_mixed_endpoints),('C_E3_day17_E6',test_day17_and_boundaries)]:
        try:rows.append(dict(test=name,passed=True,detail=fn()))
        except Exception:
            import traceback
            rows.append(dict(test=name,passed=False,error=traceback.format_exc()))
        print('BATCH_C_TEST',rows[-1],flush=True)
    (ROOT/'tests'/'close_c_evidence.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    return all(x['passed'] for x in rows)

if __name__=='__main__':
    from engine.safety import install
    install();run_close_tests()
