"""New acceptance oracles; independent expected numbers, no relaxed old thresholds."""
import json
import traceback
from unittest.mock import patch
import numpy as np
import pandas as pd
from engine.expansion import adjust_splits,synthesize,exclude_dates
from engine.bars import resample,NY
from engine.core import run
from engine.api import Strategy,Intent
from engine.safety import ROOT
from .acceptance import fixture,assert_close

def test_split():
    days=[]
    for date,price in [('2025-01-06',100.),('2025-01-07',20.),('2025-01-08',22.)]:
        t=pd.date_range(date+' 09:30',periods=390,freq='min',tz=NY).tz_convert('UTC')
        days.append(pd.DataFrame({'timestamp':t,**{c:price for c in ['open','high','low','close']}}))
    f=pd.concat(days,ignore_index=True)
    with patch.dict('engine.expansion.KNOWN_SPLITS',{'FAKE':{'2025-01-07':5}}):
        a,events=adjust_splits(f,'FAKE')
    assert len(events)==1 and events[0]['integer_ratio']==5
    assert_close(a.close.iloc[[0,389,390,779,780]],[20,20,20,20,22])
    assert_close(a.close.iloc[-1]/a.close.iloc[0]-1,.1)
    assert_close(a.close.rolling(30).mean().iloc[389:780],np.full(391,20.))
    # Missing split-day minutes prohibit an inferred factor; segment marks administrative exit.
    broken=f.drop(index=range(400,420)).reset_index(drop=True)
    with patch.dict('engine.expansion.KNOWN_SPLITS',{'FAKE':{'2025-01-07':5}}):
        b,ev=adjust_splits(broken,'FAKE')
    assert ev[0]['factor'] is None and b.segment.iloc[390]==1
    return {'ratio':'1:5','manual_return':.1,'indicator_cliff':False,'incomplete_fallback':True}

def test_cross():
    a=fixture(4);b=fixture(4)
    a.loc[:,'close']=[2,4,6,8];b.loc[:,'close']=[2,2,3,4];b=b.drop(index=1)
    div=synthesize(a,b,'divide');mul=synthesize(a,b,'multiply')
    assert len(div)==3 and a.timestamp.iloc[1] not in set(div.timestamp)
    assert_close(div.close,[1,2,2]);assert_close(mul.close,[4,18,32])
    assert_close(div.open,div.close);assert_close(div.high,div.low)
    return {'inner_join_minutes':3,'missing_not_filled':True,'division':[1,2,2],'multiplication':[4,18,32]}

def test_excluded():
    a=fixture(3,start='2020-12-17 15:00');b=fixture(3,start='2020-12-18 15:00');c=fixture(3,start='2020-12-21 15:00')
    f=exclude_dates(pd.concat([a,b,c],ignore_index=True),'TSLA')
    assert len(f)==6
    class Once(Strategy):
        strict_rules=True;timeframes=('1min',);day_mode='utc0'
        def on_close(self,ctx):
            if len(ctx.history['1min'])==1:return Intent(1)
    r=run(f,Once(),symbol='TSLA')
    assert len(r.trades)==1
    forbidden=pd.Timestamp('2020-12-18').date()
    assert all(x.tz_convert(NY).date()!=forbidden for x in r.signals.signal_time)
    assert all(x.tz_convert(NY).date()!=forbidden for x in r.events.time)
    assert np.isfinite(r.trades.net_return).all()
    return {'signals_on_excluded_day':0,'fills_on_excluded_day':0,'position_gap_safe':True}

def test_three_hour():
    f=fixture(540,start='2025-01-06 00:00');p=np.arange(540,dtype=float)+100
    f['open']=p;f['high']=p+2;f['low']=p-1;f['close']=p+1
    r=resample(f,'3h','utc0')
    assert len(r)==3
    assert_close(r.open,[100,280,460]);assert_close(r.high,[281,461,641])
    assert_close(r.low,[99,279,459]);assert_close(r.close,[280,460,640])
    assert (r.minute_count==180).all()
    r.to_csv(ROOT/'tests/three_hour_manual.csv',index=False)
    return {'bars':3,'minutes_each':180,'OHLC_manual_equal':True}

def test_strict():
    class Every(Strategy):
        strict_rules=True;timeframes=('5min',);day_mode='utc0'
        def on_close(self,ctx):
            if ctx.position is None and ctx.allow_entry:return Intent(1,stop_distance=5,rr=2)
    f=fixture(31);f=f.drop(index=[5,11]).reset_index(drop=True)
    r=run(f,Every())
    assert not ((r.trades.entry_time==pd.Timestamp('2025-01-06 00:06',tz='UTC'))).any()
    assert not r.primary_bars.open_time.isin([pd.Timestamp('2025-01-06 00:05',tz='UTC'),pd.Timestamp('2025-01-06 00:10',tz='UTC')]).any()
    class Sample(Strategy):
        strict_rules=True;timeframes=('1min',);day_mode='utc0'
        def on_close(self,ctx):
            if len(ctx.history['1min'])==1:return Intent(1,stop_distance=2,rr=1)
    f=fixture(4);f.loc[2,['open','high','low','close']]=105.
    r=run(f,Sample(),symbol='EURGBP')
    assert r.trades.entry_time.iloc[0]==f.timestamp.iloc[1]+pd.Timedelta(minutes=1)
    assert r.trades.exit_price.iloc[0]==105. and r.trades.exit_time.iloc[0]==f.timestamp.iloc[2]+pd.Timedelta(minutes=1)
    class MovingTarget(Strategy):
        strict_rules=True;timeframes=('1min',);day_mode='utc0'
        def on_close(self,ctx):
            k=len(ctx.history['1min'])
            if k==1:return Intent(1,take_profit=110)
            if k==2:return Intent(take_profit=120)
    f=fixture(5);f.loc[2,['open','high','low','close']]=115.;f.loc[3,['open','high','low','close']]=120.
    r=run(f,MovingTarget())
    assert len(r.trades)==1 and r.trades.exit_index.iloc[0]==3 and r.trades.exit_price.iloc[0]==120.
    from engine.random_control import matched_distribution_exact
    f=fixture(4)
    for col in ('open','high','low','close'):f[col]=[100.,110.,120.,130.]
    t=pd.DataFrame({'hold_minutes':[2.],'direction':[1]})
    dist=matched_distribution_exact(f,t,1000,eligible_mask=np.array([True,False,False,False]))
    assert_close(dist,np.full(1000,.2))
    try:matched_distribution_exact(f,pd.DataFrame({'hold_minutes':[10.],'direction':[1]}),1000)
    except ValueError:pass
    else:raise AssertionError('empty exact-duration pool must not invent prices')
    return {'incomplete_buckets_removed':True,'missing_start_cancels':True,'sampled_close_time_and_price':True}

def run_new():
    rows=[]
    for name,fn in [('split_adjustment',test_split),('synthetic_fx',test_cross),('excluded_days',test_excluded),('three_hour_bars',test_three_hour),('strict_execution',test_strict)]:
        try:detail=fn();passed=True
        except Exception:detail={'error':traceback.format_exc()};passed=False
        rows.append(dict(name=name,passed=passed,detail=detail))
        print('NEW_TEST',name,passed,flush=True)
    (ROOT/'tests/expansion_evidence.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    return all(r['passed'] for r in rows)
