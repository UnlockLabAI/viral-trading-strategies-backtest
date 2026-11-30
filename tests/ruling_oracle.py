"""Hand cases for the session oracle's deadline priority under rulings2/3."""
import json,traceback,hashlib
from itertools import product
from unittest.mock import patch
import pandas as pd
from engine.safety import ROOT

def deadline_case(d,walk):
    from engine.oracle_sessions_c import enumerate_sessions
    times=pd.date_range('2025-01-06',periods=16,freq='min',tz='UTC')
    values={'open_sl':(89,112,88,100),'open_tp_only':(111,112,99,111),'open_tp_then_sl':(111,112,89,100),'neither':(100,112,89,100)}[walk]
    if d==-1:
        o,h,l,c=values;values=(200-o,200-l,200-h,200-c)
    f=pd.DataFrame(dict(timestamp=times,open=100.,high=100.,low=100.,close=100.,signal_day=True));f.loc[10,['open','high','low','close']]=values
    class Stub:
        def reset_epoch(self,t):pass
        def snapshot(self):return {}
        def entered(self,t,q):pass
        def exited(self,r):pass
        def closed(self,b,k,position,broken):
            if k==0:return dict(d=d,sl=90 if d==1 else 110,rr=1,expiry=times[-1].value+60_000_000_000,deadline=times[10].value),'hand entry'
            return None,'hand wait'
    with patch('engine.oracle_sessions_c.PlainFirstFour',return_value=Stub()):t=enumerate_sessions(f,{'策略':'S11','规则套':'S11-altB','品种':'BTC'})[0].iloc[0]
    expected=(float(values[0]),'stop_gap',True) if walk=='open_sl' else (110. if d==1 else 90.,'take_profit',False) if walk.startswith('open_tp') else (100.,'time',True)
    actual=(float(t.exit_price),t.exit_reason,bool(t.exit_at_open));when=times[10]+pd.Timedelta(minutes=int(not expected[2]))
    assert actual==expected and t.exit_time==when,dict(expected=expected,actual=actual,expected_time=str(when),actual_time=str(t.exit_time))
    return dict(expected=expected,actual=actual,exit_time=str(t.exit_time))

def run_deadline_oracle(before=False):
    records=[]
    for d,walk in product((1,-1),('open_sl','open_tp_only','open_tp_then_sl','neither')):
        try:detail=deadline_case(d,walk);passed=True
        except Exception:detail={'error':traceback.format_exc()};passed=False
        records.append(dict(test=f'R2_session_oracle_deadline_{d}_{walk}',passed=passed,detail=detail))
    dest=ROOT/'tests'/('ruling_oracle_before.json' if before else 'ruling_oracle_evidence.json')
    dest.write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
    if before:(ROOT/'tests/ruling_oracle_before_source_sha256.txt').write_text(hashlib.sha256((ROOT/'engine/oracle_sessions_c.py').read_bytes()).hexdigest(),encoding='ascii')
    print('RULING_SESSION_ORACLE',len(records),'PASS',sum(v['passed'] for v in records),'FAIL',sum(not v['passed'] for v in records),flush=True)
    return all(v['passed'] for v in records)
