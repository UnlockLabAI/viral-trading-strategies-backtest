"""Regression oracles with independently recomputed expectations.

Review inputs are read only. Expectations are recomputed here, not read from
the implementation's outputs. Each group checks a specific regression.
"""
import json
import traceback
from unittest.mock import patch
import numpy as np
import pandas as pd
from engine.safety import ROOT
from engine.api import Strategy, Intent
from engine.core import run
from engine.bars import NY, resample

REVIEW=ROOT/'tests'/'review_fixtures'

def read(name):
    f=pd.read_csv(REVIEW/(name+'_input.csv'))
    f['timestamp']=pd.to_datetime(f.timestamp,utc=True)
    return f

def frame(times,price=100.):
    return pd.DataFrame({'timestamp':times,**{c:price for c in ('open','high','low','close')}})

class Script(Strategy):
    strict_rules=True;day_mode='utc0'
    def __init__(self,plan,tf='1min'):
        self.plan=plan;self.timeframes=(tf,)
    def on_close(self,ctx):return self.plan.get(ctx.now)

def s13(name):
    from strategies.s13_opening_breakout import OpeningBreakout
    f=read(name);s=OpeningBreakout(symbol='QQQ');s.day_mode='ny_session';s.trace=True
    return f,s,run(f,s,'QQQ',cost_bps=0)

def c1():
    f,s,r=s13('E05')
    # 102 < 102.5; middle green 101 -> 103.5, L101; E103 -> TP107.
    assert 102<102.5 and 103+2*(103-101)==107
    assert len(r.trades)==1, r.trades.to_dict('records')
    t=r.trades.iloc[0]
    assert t.entry_time==pd.Timestamp('2025-01-06 14:55Z')
    assert (t.entry_price,t.initial_stop)==(103.,101.)
    z=pd.DataFrame(s.audit).query("time == @t.entry_time").iloc[0]
    assert z.qualification_time==pd.Timestamp('2025-01-06 14:50Z')
    from engine.self_audit import independent_entry
    oracle=independent_entry({'策略':'S13','品种':'QQQ'},f,r,pd.DataFrame(index=range(len(r.primary_bars))),24,pd.DataFrame(s.audit))
    assert oracle['direction']==1 and oracle['qualification_time']==pd.Timestamp('2025-01-06 14:50Z')
    return dict(entry=103,stop=101,target=107,qualification='09:50 NY')

def c2():
    from engine.expansion import adjust_splits
    def day(d,p):return frame(pd.date_range(d+' 09:30',periods=390,freq='min',tz=NY).tz_convert('UTC'),p)
    f=pd.concat([day('2025-01-06',100.),day('2025-01-07',50.)],ignore_index=True)
    a,events=adjust_splits(f,'QQQ')
    assert len(events)==0 and a.open.iloc[0]==100. and a.open.iloc[390]/a.close.iloc[389]-1==-.5
    a,events=adjust_splits(pd.concat([day('2022-06-03',100.),day('2022-06-06',5.75)],ignore_index=True),'AMZN')
    assert events[0]['factor']==5.75/100==.0575
    np.testing.assert_allclose(a.open.iloc[0],5.75)
    return dict(unlisted_return=-.5,listed_factor=.0575)

def c3():
    from strategies.s01_bollinger_rsi import BollingerRSI
    f=frame(pd.date_range('2025-01-01',periods=30*1440,freq='min',tz='UTC'))
    f.loc[29*1440:,['open','high','low','close']]=50.
    f=pd.concat([f,frame(pd.to_datetime(['2025-02-04 00:00Z']),50.)],ignore_index=True)
    mid=(29*100+50)/30
    std=np.sqrt((29*(100-mid)**2+(50-mid)**2)/30)
    assert np.isclose(mid,98.33333333333333) and np.isclose(std,8.975274678557506)
    r=run(f,BollingerRSI(symbol='XAU'),'XAU',cost_bps=0)
    assert len(r.trades)==0,r.trades.to_dict('records')
    # Pending stop and daily signal at segment boundaries are also invalid.
    g=frame(pd.to_datetime(['2025-01-06 00:00Z','2025-01-06 00:01Z','2025-01-10 00:00Z']),100.)
    g.loc[2,['open','high','low','close']]=110.
    r=run(g,Script({g.timestamp.iloc[1]:Intent(1,order_type='stop',price=105,stop=90)}),'XAU')
    assert len(r.trades)==0
    return dict(mid=mid,std=std,rsi=0,trades=0)

def c4():
    f=read('E01')
    for mirrored in (False,True):
        g=f.copy();d=1;sl=95.;expected=95.
        if mirrored:
            g.loc[:,['open','high','low','close']]=200-f[['open','low','high','close']].to_numpy()
            d=-1;sl=105.;expected=105.
        r=run(g,Script({g.timestamp.iloc[1]:Intent(d,stop=sl,rr=1)}),cost_bps=0)
        assert r.trades.exit_price.iloc[0]==expected and r.trades.exit_reason.iloc[0]=='stop',r.trades.to_dict('records')
    _,_,r=s13('E01b')
    assert r.trades.exit_price.iloc[0]==101. and r.trades.exit_reason.iloc[0]=='stop'
    return dict(long_stop=95,short_stop=105,S13_stop=101)

def c5():
    f=read('E04')
    r=run(f,Script({pd.Timestamp('2025-01-06 01:00Z'):Intent(1,stop=90),pd.Timestamp('2025-01-06 02:00Z'):Intent(stop=98)},'1h'),cost_bps=0)
    t=r.trades.iloc[0]
    assert t.exit_price==96. and t.exit_reason=='stop_gap' and t.exit_time==pd.Timestamp('2025-01-06 02:01Z'),t.to_dict()
    from strategies.s02_ma_cross import MACross
    r=run(read('E04b'),MACross(symbol='XAU'),'XAU',cost_bps=0)
    assert np.isclose(r.trades.initial_stop.iloc[0],110-3*37/14)
    assert np.isclose(r.signals.stop.iloc[-1],115-3*579/196)
    assert r.trades.exit_price.iloc[0]==105. and r.trades.exit_reason.iloc[0]=='stop_gap'
    return dict(script_exit=96,actual_MACross_exit=105,ATR1=37/14,ATR2=579/196)

def c6():
    _,s,r=s13('E06')
    assert (r.events.kind=='rejected').sum()==1
    assert len(r.trades)==1,r.trades.to_dict('records')
    t=r.trades.iloc[0]
    assert t.entry_time==pd.Timestamp('2025-01-06 14:54Z') and (t.entry_price,t.initial_stop)==(103.,101.)
    return dict(rejected_E=100.75,SL=101,second_E=103,second_TP=107)

def e6():
    from engine.random_control import matched_distribution,matched_distribution_exact
    f=read('E03');duration=(f.timestamp.iloc[1]-f.timestamp.iloc[0]).total_seconds()/60
    assert duration==1051
    t=pd.DataFrame({'hold_minutes':[duration],'direction':[1]})
    for fn in (matched_distribution,matched_distribution_exact):
        try:fn(f,t,repetitions=5,eligible_mask=f.signal_day.to_numpy())
        except (ValueError,RuntimeError):pass
        else:raise AssertionError(fn.__name__+': accepted cross-segment -80% pair')
    # A 4-day gap without a segment column must also reject.
    f=frame(pd.to_datetime(['2025-01-06 00:00Z','2025-01-10 00:00Z']))
    t['hold_minutes']=4*1440
    for fn in (matched_distribution,matched_distribution_exact):
        try:fn(f,t,repetitions=5)
        except (ValueError,RuntimeError):pass
        else:raise AssertionError('accepted >72h gap')
    return dict(split_pairs=0,gap_pairs=0,review_duration=1051)

def e5():
    from engine.expansion import prepare_minutes
    from tests.errata import Probe
    days=pd.bdate_range('2025-10-20','2025-12-05');parts=[];prices={}
    for j,d in enumerate(days):
        ds=str(d.date())
        if ds=='2025-11-27':continue
        count=210 if ds=='2025-11-28' else 370 if ds=='2025-12-02' else 390
        z=frame(pd.date_range(ds+' 09:30',periods=count,freq='min',tz=NY).tz_convert('UTC'),100.+j)
        if ds=='2025-11-26':z=z.drop(index=300)
        parts.append(z);prices[ds]=100.+j
    raw=pd.concat(parts,ignore_index=True)
    with patch('engine.expansion.load',return_value=raw):
        f=prepare_minutes({'品种':'QQQ','起始日期':'2025-10-20','截止日期':'2025-12-05'})
    counts=pd.Series(f.timestamp.dt.tz_convert(NY).dt.strftime('%Y-%m-%d')).value_counts()
    assert counts['2025-11-26']==389 and '2025-11-28' not in counts and '2025-12-02' not in counts
    b=resample(f,'1D','ny_session');ds=b.open_time.dt.tz_convert(NY).dt.strftime('%Y-%m-%d').tolist()
    k=ds.index('2025-11-26');assert b.iloc[k].minute_count==389 and b.iloc[k].close==prices['2025-11-26']
    s=Probe(symbol='QQQ');s.trace=True;r=run(f,s,'QQQ');tr=pd.DataFrame(s.audit)
    k=ds.index('2025-12-01');manual=sum(prices[x] for x in ds[k-19:k+1])/20
    assert tr.sma.iloc[k]==manual and not tr.reset.iloc[k]
    assert not (r.trades.exit_reason=='gap_administrative').any()
    from engine import data
    with patch.object(data,'CACHE',ROOT/'tests'/'nonexistent_stock_cache'):
        try:data.load('QQQ')
        except FileNotFoundError as exc:assert 'E5/C2 require a local rebuilt stock cache' in str(exc)
        else:raise AssertionError('legacy 390-minute stock cache silently reused')
    return dict(accepted=389,rejected=[370,210],thanksgiving_held=True,manual_SMA20=manual)

def e7():
    from engine.batch import verify_acceptance
    from engine import batch
    if hasattr(batch,'verify_code_evidence'):batch.verify_code_evidence()
    p=ROOT/'strategies'/'s13_opening_breakout.py';original=p.read_bytes()
    try:
        p.write_bytes(original+b' ')
        try:verify_acceptance()
        except (AssertionError,RuntimeError) as exc:
            assert 'E7: acceptance code hash differs' in str(exc),str(exc)
            return dict(one_byte_change_rejected=True)
        raise AssertionError('stale acceptance evidence accepted after one-byte code change')
    finally:p.write_bytes(original)

CASES=[('C1',c1),('C2',c2),('C3',c3),('C4',c4),('C5',c5),('C6',c6),('E6',e6),('E5',e5),('E7',e7)]

def run_round3(old=False):
    rows=[]
    for name,fn in CASES:
        try:detail=fn();passed=True
        except Exception:detail={'error':traceback.format_exc()};passed=False
        rows.append(dict(name=name,passed=passed,detail=detail))
        print('ROUND3_TEST',name,passed,detail,flush=True)
    dest=ROOT/'tests'/('round3_old_failures.json' if old else 'round3_evidence.json')
    dest.write_text(json.dumps(rows,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    return all(r['passed'] for r in rows)

if __name__=='__main__':run_round3('--old' in __import__('sys').argv)
