"""Fake-data validation of the added pre-score full enumerator."""
import json,traceback
import numpy as np,pandas as pd
from engine.safety import ROOT
def run_legacy_final():
    from engine.batch import factory
    from engine.core import run
    from engine.oracle_legacy_final import enumerate_legacy,COLS
    cases=[]
    for sid in ('S01','S02','S12'):
        n=70*1440;i=np.arange(n);c=100+10*np.sin(i/360)+3*np.sin(i/33)+5*np.sin(i/2880);o=np.r_[c[0],c[:-1]]
        f=pd.DataFrame(dict(timestamp=pd.date_range('2025-01-01',periods=n,freq='min',tz='UTC'),open=o,high=np.maximum(o,c)+.2,low=np.minimum(o,c)-.2,close=c,signal_day=True))
        if sid=='S01':f[['open','high','low','close']]=100.;f.loc[29*1440:30*1440,['open','high','low','close']]=50.
        row={'策略':sid,'规则套':sid+'-main','品种':'XAU','周期':{'S01':'D1','S02':'H1','S12':'M15'}[sid],'类型':'主测'}
        try:
            r=run(f,factory(row),'XAU');want,_,_=enumerate_legacy(row,f)
            pd.testing.assert_frame_equal(r.trades[COLS].reset_index(drop=True),want,check_dtype=False,rtol=1e-9,atol=1e-9)
            assert len(want)>0
            cases.append(dict(test='full_legacy_'+sid,passed=True,trades=len(want)))
        except Exception:cases.append(dict(test='full_legacy_'+sid,passed=False,error=traceback.format_exc()))
    (ROOT/'tests/legacy_final_evidence.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding='utf-8')
    print('LEGACY_FINAL_TESTS',cases,flush=True);return all(v['passed'] for v in cases)
