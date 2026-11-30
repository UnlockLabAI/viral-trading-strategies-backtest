"""Four errata acceptance groups: fabricated quotes and independent hand values."""
import json,traceback
from unittest.mock import patch
import numpy as np
import pandas as pd
from engine.safety import ROOT
from engine.api import Intent,Strategy
from engine.core import run
from engine.bars import NY,resample
from engine.gaps import gap_after
from engine.self_audit import oracle_gap_after,independent_indicators
from strategies.common import V2,Smooth
from .acceptance import assert_close

def stock_fixture():
    removed={'2025-02-17','2025-03-06','2025-03-07','2025-03-18','2025-03-19','2025-03-20'}
    days=[d for d in pd.bdate_range('2025-01-06','2025-04-30') if str(d.date()) not in removed]
    parts=[]
    for i,d in enumerate(days):
        t=pd.date_range(str(d.date())+' 09:30',periods=390,freq='min',tz=NY).tz_convert('UTC')
        parts.append(pd.DataFrame({'timestamp':t,**{c:100.+i for c in ('open','high','low','close')}}))
    return pd.concat(parts,ignore_index=True)

class Probe(V2):
    timeframes=('1D',);day_mode='ny_session'
    def reset(self):self.sma=Smooth(20)
    def on_close(self,ctx):
        b=self.begin(ctx);v=self.sma.add(b.close)
        self.log(ctx,sma=v,reset=ctx.reset_required)
        if ctx.allow_entry and ctx.position is None and v is not None:return Intent(1)

def test_holidays():
    f=stock_fixture();s=Probe(symbol='TSLA');s.trace=True;r=run(f,s,'TSLA')
    tr=pd.DataFrame(s.audit);days=r.primary_bars.open_time.dt.tz_convert(NY).dt.strftime('%Y-%m-%d')
    vals=r.primary_bars.close.to_list()
    for target in ('2025-02-18','2025-03-10'):
        k=list(days).index(target);manual=sum(vals[k-19:k+1])/20
        assert_close(tr.sma.iloc[k],manual,atol=0);assert not tr.reset.iloc[k]
        assert tr.position.iloc[k]==1
    t=r.trades.iloc[0]
    assert t.entry_time<pd.Timestamp('2025-02-17',tz=NY) and t.exit_time>pd.Timestamp('2025-03-10',tz=NY)
    assert t.exit_reason=='gap_administrative'
    return dict(three_day_weekend_held=True,two_weekdays_closed_held=True,manual_sma20_equal=True)

def test_three_weekdays():
    f=stock_fixture();s=Probe(symbol='TSLA');s.trace=True;r=run(f,s,'TSLA')
    gaps=gap_after(f,'TSLA');assert gaps==oracle_gap_after(f,'TSLA') and len(gaps)==1
    i=next(iter(gaps));assert str(f.timestamp.iloc[i].tz_convert(NY).date())=='2025-03-17'
    assert (r.trades.exit_reason=='gap_administrative').sum()==1
    assert r.trades.exit_time.iloc[0]==f.timestamp.iloc[i]+pd.Timedelta(minutes=1)
    tr=pd.DataFrame(s.audit);days=r.primary_bars.open_time.dt.tz_convert(NY).dt.strftime('%Y-%m-%d')
    k=list(days).index('2025-03-21');assert tr.reset.iloc[k] and tr.sma.iloc[k:k+19].isna().all()
    assert_close(tr.sma.iloc[k+19],sum(r.primary_bars.close.iloc[k:k+20])/20,atol=0)
    ind=independent_indicators(f,r.primary_bars,'TSLA');assert_close(ind.sma20.iloc[k+19],tr.sma.iloc[k+19],atol=0)
    assert len(gap_after(f,'XAU'))>len(gaps)
    split=f.copy();split['segment']=(split.timestamp>=pd.Timestamp('2025-02-18 00:00',tz='UTC')).astype(int)
    assert len(gap_after(split,'TSLA'))==2
    return dict(three_weekdays_force_exit=True,reset_and_20_day_rewarm=True,oracle_agrees=True,split_and_nonstock_preserved=True)

def test_crypto_quality():
    from engine.expansion import prepare_minutes
    t=pd.date_range('2025-01-06',periods=2880,freq='min',tz='UTC')
    f=pd.DataFrame({'timestamp':t,**{c:100. for c in ('open','high','low','close')}})
    f=f.drop(index=list(range(100,130))+list(range(1540,1640))).reset_index(drop=True)
    row={'品种':'BTC','起始日期':'2025-01-06','截止日期':'2025-01-07'}
    with patch('engine.expansion.load',return_value=f):out=prepare_minutes(row)
    assert out.signal_day.iloc[:1410].all() and not out.signal_day.iloc[1410:].any()
    bars=resample(out,'15min','utc0')
    invalid_count=192-int(bars.complete_coverage.sum())
    assert invalid_count==11 # Includes entirely absent buckets as well as partial buckets.
    class Log(Strategy):
        strict_rules=True;timeframes=('15min',);day_mode='utc0'
        def __init__(self):self.rows=[]
        def on_close(self,ctx):self.rows.append((ctx.history['15min'][-1].open_time,ctx.allow_entry))
    s=Log();r=run(out,s,'BTC');assert r.primary_bars.complete_coverage.all()
    assert not dict(s.rows)[pd.Timestamp('2025-01-06 02:15',tz='UTC')]
    assert dict(s.rows)[pd.Timestamp('2025-01-06 02:30',tz='UTC')]
    return dict(missing30_eligible=True,missing100_ineligible=True,invalid_buckets=11,first_after_gap_blocked=True)

def test_close_endpoint():
    from engine.close_control import matched_close_distribution
    from engine.random_control import matched_distribution_exact
    t=pd.date_range('2025-01-06 09:30',periods=390,freq='min',tz=NY).tz_convert('UTC')
    f=pd.DataFrame({'timestamp':t,**{c:100. for c in ('open','high','low','close')}})
    f.loc[389,['high','close']]=120.
    class Once(Strategy):
        strict_rules=True;timeframes=('1min',);day_mode='ny_session'
        def on_close(self,ctx):
            if len(ctx.history['1min'])==1:return Intent(1)
    r=run(f,Once(),'TSLA');assert len(r.trades)==1
    assert r.trades.hold_minutes.iloc[0]==389 and not r.trades.exit_at_open.iloc[0]
    eligible=np.arange(len(f))==1
    dist=matched_close_distribution(f,r.trades,cost_bps=1.,eligible_mask=eligible)
    assert_close(dist,np.full(1000,.2-.0001))
    try:matched_distribution_exact(f,r.trades,eligible_mask=eligible)
    except ValueError:pass
    else:raise AssertionError('old open-only endpoint unexpectedly exists')
    return dict(unique_pair_entry='09:31 NY',exit='16:00 NY last-minute C',gross=.2,net=.1999,all_1000_hand_equal=True)

def run_errata():
    rows=[]
    for name,fn in [('E1_holidays',test_holidays),('E1_three_weekdays',test_three_weekdays),('E2_crypto95',test_crypto_quality),('E3_close_endpoint',test_close_endpoint)]:
        try:detail=fn();passed=True
        except Exception:detail={'error':traceback.format_exc()};passed=False
        rows.append(dict(name=name,passed=passed,detail=detail));print('ERRATA_TEST',name,passed,detail,flush=True)
    (ROOT/'tests/errata_evidence.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    return all(r['passed'] for r in rows)
