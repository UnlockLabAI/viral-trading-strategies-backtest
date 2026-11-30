"""Frozen rulings: explicit hand expectations with synthetic prices."""
import json,sys,traceback,ast
from itertools import product
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pandas as pd
from engine.safety import ROOT
from engine.api import Strategy,Intent
from engine.core import run

class ExitScript(Strategy):
    strict_rules=True;timeframes=('1min',);day_mode='utc0'
    def __init__(self,d,kind):self.d=d;self.kind=kind
    def on_close(self,ctx):
        k=len(ctx.history['1min'])
        if k==1:
            return Intent(self.d,stop=90 if self.d==1 else 110,take_profit=110 if self.d==1 else 90,
                exit_at=ctx.now+pd.Timedelta(minutes=2) if self.kind=='time' else None,
                max_bars=2 if self.kind=='max_bars' else None)
        if k==3 and self.kind in ('active','restore'):
            return Intent(0,reason='indicator' if self.kind=='active' else 'data_gap_administrative')

def opening_case(kind,d,walk,sampled):
    values={'open_sl':(89,112,88,100),'open_tp_only':(111,112,99,111),
        'open_tp_then_sl':(111,112,89,100),'neither':(100,112,89,100)}[walk]
    if d==-1:
        o,h,l,c=values;values=(200-o,200-l,200-h,200-c)
    ts=pd.date_range('2025-01-06',periods=5,freq='min',tz='UTC')
    if kind=='restore':ts=ts[:3].append(pd.date_range(ts[3]+pd.Timedelta(minutes=1),periods=2,freq='min'))
    f=pd.DataFrame(dict(timestamp=ts,open=100.,high=100.,low=100.,close=100.))
    f.loc[3,['open','high','low','close']]=values
    r=run(f,ExitScript(d,kind),'AUDJPY' if sampled else 'XAU',cost_bps=0)
    assert len(r.trades)==1
    t=r.trades.iloc[0];tp=110 if d==1 else 90
    if walk=='open_sl':expected=(float(values[0]),'stop_gap',True)
    elif walk.startswith('open_tp'):expected=(float(values[0] if sampled else tp),'take_profit',False)
    else:expected=(100.,{'active':'indicator','restore':'data_gap_administrative'}.get(kind,kind),True)
    actual=(float(t.exit_price),t.exit_reason,bool(t.exit_at_open))
    when=ts[3]+pd.Timedelta(minutes=int(sampled or not expected[2]))
    assert actual==expected and t.exit_time==when,dict(actual=actual,expected=expected,time=str(t.exit_time),expected_time=str(when))
    return dict(actual=actual,exit_time=str(t.exit_time),manual=expected)

def daily_recovery():
    from strategies.s17_twenty_breakout import TwentyBreakout
    from engine.oracle_c import enumerate_s17
    def minutes(start,days):
        return pd.DataFrame(dict(timestamp=pd.date_range(start,periods=days*1440,freq='min',tz='UTC'),open=100.,high=101.,low=99.,close=100.))
    pre=minutes('2024-01-01',200);start=pre.timestamp.iloc[-1].normalize()+pd.Timedelta(days=5)
    post=minutes(start,201).drop(index=0);signal=start+pd.Timedelta(days=200)
    post.loc[post.timestamp>=signal,['open','high','low','close']]=[100.,102.,99.,101.01]
    tail=minutes(signal+pd.Timedelta(days=1),1);tail[['open','high','low','close']]=[102.,103.,101.,102.]
    f=pd.concat([pre,post,tail],ignore_index=True);f['signal_day']=True
    s=TwentyBreakout('d55');s.trace=True;r=run(f,s,'BTC');trace=pd.DataFrame(s.audit)
    first=trace.loc[trace.time==start+pd.Timedelta(days=1)].iloc[0]
    assert pd.isna(first.sma200),('first recovery must reset before ingestion',first.to_dict())
    assert len(r.trades)==1 and r.trades.entry_price.iloc[0]==102
    assert r.trades.entry_time.iloc[0]==signal+pd.Timedelta(days=1)
    assert abs(r.trades.initial_stop.iloc[0]-97.9)<1e-10
    expected,_,_=enumerate_s17(f,{'规则套':'S17-d55','周期':'D1'})
    pd.testing.assert_frame_equal(r.trades[expected.columns],expected,check_dtype=False,rtol=1e-9,atol=1e-9)
    return dict(recovery_minutes=1439,entry=102,stop=97.9,trade_count=1)

def legacy_route(original=False):
    if original:
        tree=ast.parse((ROOT/'tests/legacy_inputs/batch_c_run.py').read_text(encoding='utf-8'))
        route=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and any(isinstance(c,ast.ImportFrom) and c.module=='engine.batch_c' for c in n.body))
        args=SimpleNamespace(task='batch',strategy='S01',category=None,force=False)
        intercepted=eval(compile(ast.Expression(route.test),'<original C routing>','eval'),{'args':args})
        assert not intercepted,'old batch --strategy S01 is intercepted by C'
    else:
        import run as entry
        with patch.object(sys,'argv',['run.py','batch','--strategy','S01']),patch('engine.batch.run_plan') as call:
            assert entry.main()==0
        call.assert_called_once_with('S01',None,force=False)
    return dict(old_S01_batch_preserved=True)

def window_reuse():
    from engine.random_control import matched_distribution,matched_distribution_exact
    class AddMask(Strategy):
        timeframes=('1min',);strict_rules=True
        def entry_mask(self,t):return np.asarray(t.minute==1)
        def on_close(self,ctx):return None
    class OldStyle(Strategy):
        timeframes=('1min',);strict_rules=True
        def on_close(self,ctx):
            k=len(ctx.history['1min'])
            if k==1:return Intent(1,stop=90)
            if k==2:return Intent(0)
    prices=[100.,101.,103.,107.]
    f=pd.DataFrame(dict(timestamp=pd.date_range('2025-01-07',periods=4,freq='min',tz='UTC'),**{c:prices for c in ('open','high','low','close')}))
    clean=f.copy();r0=run(clean,OldStyle(),'XAU');reused=f.copy();run(reused,AddMask(),'XAU');r1=run(reused,OldStyle(),'XAU')
    assert 'batch_c_entry_mask' not in reused.attrs,'optional window leaked onto input DataFrame'
    pd.testing.assert_frame_equal(r0.trades,r1.trades)
    for fn in (matched_distribution,matched_distribution_exact):
        a=fn(clean,r0.trades,1000);b=fn(reused,r1.trades,1000)
        np.testing.assert_array_equal(a,b);assert len(np.unique(a))==3
    return dict(same_trades=True,both_nulls_exact=True,no_window_attribute=True)

def side_threshold(count,enabled=True):
    from engine.batch import factory,plan
    from engine.bars import resample
    main=plan().query("代号=='S05-main-AUDJPY-H4'").iloc[0].to_dict()
    side=dict(main,代号='S05-side95-AUDJPY-H4',类型='旁证（口径之外，不计分）')
    s=factory(side if enabled else main)
    f=pd.DataFrame(dict(timestamp=pd.date_range('2025-01-06 01:00',periods=240,freq='min',tz='UTC'),open=100.,high=101.,low=99.,close=100.))
    # Keep the final quote to make the nominal H4 bucket completed; remove interior quotes.
    f=f.drop(index=range(1,241-count)).reset_index(drop=True)
    r=run(f,s,'AUDJPY');expected=int(count>=228 if enabled else count==240)
    assert len(r.primary_bars)==expected,dict(count=count,enabled=enabled,expected=expected,actual=len(r.primary_bars))
    if expected:
        b=r.primary_bars.iloc[0];assert b.minute_count==count and (b.open,b.high,b.low,b.close)==(100,101,99,100)
    if not enabled:
        original=resample(f,'4h_utc01');assert bool(original.complete_coverage.any())==(count==240)
    return dict(minutes=count,enabled=enabled,accepted=bool(expected))

def reviewer_restore(day,short,dual):
    # Synthetic A=IB190..210/M200, with 13:59 missing and14:00 O201.
    from strategies.s16_initial_balance import InitialBalance
    rows=[]
    for o,h,l,c in [[191,210,190,209]]*12+[[191,192,184,188],[193,199,192,195],[196,198,194,196]]:
        rows += [[o,h,l,c]]+[[c]*4]*4
    rows += [[196]*4]*(391-len(rows))
    f=pd.DataFrame(rows,columns=['open','high','low','close'],dtype=float)
    f['timestamp']=pd.date_range(day+' 09:30',periods=391,freq='min',tz='America/New_York').tz_convert('UTC');f['signal_day']=True
    f.loc[270,['open','high','low','close']]=[201,203,183 if dual else 194,201]
    f=f.drop(index=269).reset_index(drop=True)
    if short:f[['open','high','low','close']]=400-f[['open','low','high','close']].to_numpy()
    r=run(f,InitialBalance(),'NAS');t=r.trades.iloc[0]
    assert t.exit_price==200 and t.exit_reason=='take_profit' and not t.exit_at_open,t.to_dict()
    expected=pd.Timestamp(day+' 14:01',tz='America/New_York').tz_convert('UTC')
    assert t.exit_time==expected
    return dict(target=200,exit_time=str(expected),review_source='tests/reference/check_s16.py')

def run_rulings(before=False):
    tests=[(f'R2_open_{kind}_{d}_{walk}_{sampled}',lambda k=kind,v=d,w=walk,s=sampled:opening_case(k,v,w,s))
        for kind,d,walk,sampled in product(('active','time','max_bars','restore'),(1,-1),('open_sl','open_tp_only','open_tp_then_sl','neither'),(False,True))]
    tests += [('R2_S17_daily1439',daily_recovery),('R2_M01_legacy',legacy_route),('R2_M02_window',window_reuse),
        ('R1_side_228',lambda:side_threshold(228)),('R1_side_227',lambda:side_threshold(227)),
        ('R1_default228_unchanged',lambda:side_threshold(228,False)),('R1_default240_unchanged',lambda:side_threshold(240,False))]
    tests += [(f'R3_reviewer_{day}_{short}_{dual}',lambda day=day,s=short,d=dual:reviewer_restore(day,s,d)) for day,short,dual in product(('2025-02-18','2025-08-19'),(False,True),(False,True))]
    if before:tests.append(('R2_M01_original_source',lambda:legacy_route(True)))
    evidence=[]
    for name,fn in tests:
        try:detail=fn();passed=True
        except Exception:detail={'error':traceback.format_exc()};passed=False
        evidence.append(dict(test=name,passed=passed,detail=detail));print('RULING_TEST',name,passed,flush=True)
    dest=ROOT/'tests'/('rulings_before.json' if before else 'rulings_evidence.json')
    dest.write_text(json.dumps(evidence,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    print('RULING_TOTAL',len(evidence),'PASS',sum(x['passed'] for x in evidence),'FAIL',sum(not x['passed'] for x in evidence),flush=True)
    return all(x['passed'] for x in evidence)
if __name__=='__main__':sys.exit(0 if run_rulings('--before' in sys.argv) else 1)
