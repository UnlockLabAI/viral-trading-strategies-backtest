"""Independent fake ledgers for every S16 variant, plus hand-priced nulls."""
import json
import numpy as np
import pandas as pd
from engine.safety import ROOT
from engine.core import run
from engine.oracle_ib import enumerate_ib
from engine.ib_support import prepare_ib_minutes
from engine.ib_control import matched_ib_distribution
from strategies.s16_initial_balance import InitialBalance
from .opening_a import fixture,mirror
from .ib import ib_fixture

def run_ib_oracle_tests():
    checks=[]
    def rec(name,condition,expected):
        assert condition,(name,expected)
        checks.append(dict(name='IB_extra_'+name,passed=True,manual_expected=expected))
    a=[[91,92,88,89],[92,94,91,93],[93,94,92,93],[93,96,92,95]]
    b=[[97,99,93,98],[98,99,95,97],[97,98,96,97],[97,101,96,100]]
    collections=[('A',a,['main','wick','stop','hold']),('B',b,['main','dir','stop','hold']),
        ('A',[[93,94,89,93],[93,96,92,95]],['main','wick']),
        ('A',[[91,92,88,89],[99,102,98,101],[99,100,97,98],[98,99,97,98],[98,99,94,95]],['main','wick']),
        ('B',[[97,99,96,98],[98,99,95,97],[101,102,95,97],[97,99,96,98],[98,99,95,97],[97,98,96,97],[97,101,96,100]],['main','stop','hold'])]
    cols=['entry_index','entry_time','direction','entry_price','initial_stop','exit_time','exit_index','exit_price','exit_reason','exit_at_open']
    def compare(f,family,variant,name):
        actual=run(f,InitialBalance(family=family,variant=variant),'NAS').trades
        expected,_=enumerate_ib(f,'NAS',variant,family)
        pd.testing.assert_frame_equal(actual[cols],expected[cols],check_dtype=False,rtol=1e-10,atol=1e-10)
        rec(name,True,'entire independent raw-minute ledger matches hand-fixture execution, not inferred from actual fills')
    for k,(family,after,variants) in enumerate(collections):
        for short in (False,True):
            f=ib_fixture(after);f=mirror(f) if short else f
            for variant in variants:compare(f,family,variant,f'ledger_{k}_{short}_{variant}')
    for family,after in [('A',a[:3]),('B',b[:3])]:
        for short in (False,True):
            z=ib_fixture(after);z.loc[73,['open','high','low','close']]=[94,94,93,94] if family=='A' else [99,99,98,99]
            z=z.drop(index=72).reset_index(drop=True);z=mirror(z) if short else z
            compare(z,family,'main',f'gap_{family}_{short}')
            z=ib_fixture(after);z=mirror(z) if short else z
            for variant in ('main','hold'):compare(z,family,variant,f'close_{family}_{short}_{variant}')
    # Positive B-dir after exactly20 complete H1; independently rebuild its H1.
    z=ib_fixture(b[:2]+[[97,98,96,97]],day='2025-01-07')
    for ix in range(85,100):z.loc[ix,['open','high','low','close']]=[98,99,95,97]
    prefix=fixture([[80,80,80,80]]*(18*60+30),day='2025-01-06',start='15:00')
    compare(pd.concat([prefix,z],ignore_index=True),'B','dir','dir_warmup_positive')
    for family,after,close,extreme in [('A',a,93,88),('B',b,97,93)]:
        for short in (False,True):
            z=ib_fixture(after);z.loc[70,['open','high','low','close']]=[93.5,96,93,95] if family=='A' else [97.5,101,97,100]
            z=mirror(z) if short else z;t=run(z,InitialBalance(family=family),'NAS').trades.iloc[0]
            expected=(200-extreme)+(200-close)*.000001 if short else extreme-close*.000001
            rec(f'buffer_signal_C_{family}_{short}',abs(t.initial_stop-expected)<1e-10 and 0<t.gross_r<2,'buffer uses signal C, not actual E; target stays IB mid/end rather than2R')
    # Actual session-C null: only10:40 entry is eligible,15:00 has no O quote.
    f=fixture([[100,100,100,100]]*260,start='10:40');f.loc[259,['high','close']]=120
    f=prepare_ib_minutes(f);f['signal_day']=False;f.loc[0,'signal_day']=True
    profile=pd.DataFrame(dict(direction=[1],hold_minutes=[260.],exit_reason=['session_close']))
    dist=matched_ib_distribution(f,profile)
    rec('null_C_endpoint',np.allclose(dist,.2,rtol=0,atol=1e-12),'1000 returns120/100-1=.2; use14:59 C endpoint, never fabricate15:00 O')
    times=pd.to_datetime(['2025-01-06 15:40Z','2025-01-06 15:42Z','2025-01-06 15:43Z','2025-01-06 19:59Z'])
    f=pd.DataFrame(dict(timestamp=times,open=[100.,110.,120.,130.],high=[100.,110.,120.,130.],low=[100.,110.,120.,130.],close=[100.,110.,120.,130.],signal_day=True))
    f=prepare_ib_minutes(f);f['signal_day']=False;f.loc[0,'signal_day']=True
    p=pd.DataFrame(dict(direction=[1],hold_minutes=[2.],exit_reason=['data_gap_administrative']))
    rec('null_ends_on_restore_O',np.allclose(matched_ib_distribution(f,p),.1,rtol=0,atol=1e-12),'10:40->10:42 first restored O110 ends exactly at administrative boundary, return10%')
    for duration,reason in [(3.,'stop'),(260.,'session_close')]:
        p=pd.DataFrame(dict(direction=[1],hold_minutes=[duration],exit_reason=[reason]))
        try:matched_ib_distribution(f,p)
        except ValueError:blocked=True
        else:blocked=False
        rec('null_no_cross_'+reason,blocked,'cannot continue past first restore O, including later session C endpoint; empty pool staysNA')
    f=prepare_ib_minutes(fixture([[100,100,100,100]]*4,start='14:59'));f['signal_day']=False;f.loc[0,'signal_day']=True
    p=pd.DataFrame(dict(direction=[1],hold_minutes=[2.],exit_reason=['stop']))
    try:matched_ib_distribution(f,p)
    except ValueError:blocked=True
    else:blocked=False
    rec('null_no_cross_daily_close',blocked,'14:59 +2minutes has15:01 quote, but crosses15:00 policy boundary and is invalid')
    (ROOT/'tests'/'ib_oracle_evidence.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print('IB_ORACLE_TESTS',len(checks),'passed',flush=True)
    return True

if __name__=='__main__':run_ib_oracle_tests()
