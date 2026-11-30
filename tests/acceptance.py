"""Eight acceptance groups, independent numerical oracles, fixed statistical thresholds."""
import json
import time
import traceback
from pathlib import Path
import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal
from engine.api import Strategy,Intent
from engine.core import run,reprice
from engine.data import load,read_source,file_sha,OHLC
from engine.bars import resample,utc_index,NY,LONDON,TZ_BACKEND,session_mask
from engine.metrics import buy_hold,equity_curves,score_tables
from engine.random_control import matched_distribution,percentile,SEED
from engine.safety import ROOT,SOURCES,verify_rule
from engine.verdict import instrument_label,strategy_label
from strategies.sma_cross import SMACross
from tests.supertrend_fixture import Supertrend

OUT = ROOT/'tests'


def fixture(count=32, price=100., start='2025-01-06 00:00'):
    return pd.DataFrame({'timestamp':pd.date_range(start,periods=count,freq='min',tz='UTC'),
        **{c:np.full(count,float(price)) for c in OHLC}})


def setbar(frame,index,o,h=None,l=None,c=None):
    frame.loc[index,OHLC] = [o,o if h is None else h,o if l is None else l,o if c is None else c]


class Script(Strategy):
    timeframes = ('1min',)
    def __init__(self,plan):
        self.plan = plan
    def on_close(self,ctx):
        return self.plan.get(len(ctx.history[self.timeframes[0]])-1)


def assert_close(actual,expected,atol=1e-12):
    np.testing.assert_allclose(actual,expected,rtol=0,atol=atol)


def test_hand_calculation():
    rows=[]
    def case(name,frame,plan,expected):
        r=run(frame,Script(plan),cost_bps=2.)
        assert len(r.trades)==len(expected),(name,r.trades)
        for k,(entry_i,exit_i,ep,xp,d,reason) in enumerate(expected):
            t=r.trades.iloc[k]
            assert (t.entry_index,t.exit_index,t.direction,t.exit_reason)==(entry_i,exit_i,d,reason),(name,t)
            assert_close([t.entry_price,t.exit_price,t.gross_return,t.net_return],
                [ep,xp,d*(xp/ep-1),d*(xp/ep-1)-.0002])
            rows.append({'case':name,**t.to_dict(),'expected_gross':d*(xp/ep-1)})
        return r
    f=fixture();setbar(f,1,110);setbar(f,2,120)
    case('next_open',f,{0:Intent(1),1:Intent(0)},[(1,2,110,120,1,'indicator')])
    f=fixture();setbar(f,1,100,110,90,100)
    r=case('both_stop_first',f,{0:Intent(1,stop_distance=5,rr=1)},[(1,1,100,95,1,'stop')])
    assert_close(r.trades.net_r,[-1.004])
    nom,risk=equity_curves(f,r.trades);assert_close([nom[-1],risk[-1]],[.9498,.98996])
    f=fixture();setbar(f,1,100,101,99,100);setbar(f,2,90,92,89,90)
    case('gap_stop',f,{0:Intent(1,stop_distance=5)},[(1,2,100,90,1,'stop_gap')])
    f=fixture();setbar(f,1,100,110,99,108);setbar(f,2,108,109,104,106)
    case('trailing_effective_next_minute',f,{0:Intent(1,trail_distance=5)},[(1,2,100,105,1,'stop')])
    f=fixture();setbar(f,4,115)
    case('deadline',f,{0:Intent(1,exit_at=f.timestamp.iloc[4])},[(1,4,100,115,1,'time')])
    case('max_hold',f,{0:Intent(1,max_hold_minutes=3)},[(1,4,100,115,1,'time')])
    case('max_bars',f,{0:Intent(1,max_bars=3)},[(1,4,100,115,1,'max_bars')])
    f=fixture();setbar(f,1,100,104,98,102);setbar(f,2,102,107,101,106);setbar(f,5,110)
    case('breakout',f,{0:Intent(1,order_type='stop',price=105,stop_distance=10,exit_at=f.timestamp.iloc[5])},
        [(2,5,105,110,1,'time')])
    f=fixture();setbar(f,1,110,112,108,110);setbar(f,2,107,108,104,106);setbar(f,5,110)
    case('limit',f,{0:Intent(1,order_type='limit',price=105,exit_at=f.timestamp.iloc[5])},[(2,5,105,110,1,'time')])
    f=fixture();setbar(f,1,110);setbar(f,2,115)
    case('breakout_gap',f,{0:Intent(1,order_type='stop',price=105),1:Intent(0)},[(1,2,110,115,1,'indicator')])
    f=fixture();setbar(f,1,100);setbar(f,3,110);setbar(f,4,100);setbar(f,5,90)
    case('reverse',f,{0:Intent(1),2:Intent(-1),4:Intent(0)},[(1,3,100,110,1,'reverse'),(3,5,110,90,-1,'indicator')])
    f=fixture();setbar(f,1,100,110,90,100)
    case('short_both',f,{0:Intent(-1,stop_distance=5,rr=1)},[(1,1,100,105,-1,'stop')])
    f=fixture();setbar(f,1,100,101,99,100);setbar(f,2,110)
    case('short_gap',f,{0:Intent(-1,stop_distance=5)},[(1,2,100,110,-1,'stop_gap')])
    f=fixture();setbar(f,1,100,101,90,92);setbar(f,2,92,96,91,94)
    case('short_trailing',f,{0:Intent(-1,trail_distance=5)},[(1,2,100,95,-1,'stop')])
    f=fixture();setbar(f,1,100,106,99,105)
    case('fixed_RR_target',f,{0:Intent(1,stop_distance=2,rr=3)},[(1,1,100,106,1,'take_profit')])
    # Expiration/cancellation and no-pyramiding are observable behavior, not private state tests.
    f=fixture()
    r=run(f,Script({0:Intent(1,order_type='stop',price=105,expires_at=f.timestamp.iloc[2])}),cost_bps=0)
    assert r.trades.empty and (r.events.kind=='expired').sum()==1
    r=run(f,Script({0:Intent(1),1:Intent(1),3:Intent(0)}),cost_bps=0)
    assert len(r.trades)==1
    class LastPartial(Strategy):
        def on_close(self,ctx):
            assert len(ctx.history['1h'])==1
            return Intent(1)
    partial=run(fixture(65),LastPartial(),cost_bps=0)
    assert len(partial.trades)==1 and partial.trades.entry_index.iloc[0]==60
    assert len(partial.signals)==1  # Five minutes of the final hour never become a signal bar.
    # Mark-to-market drawdown includes a loss of floating profit, not just closed losses.
    f=fixture(6,start='2024-12-31 23:58')
    for i,p in enumerate([100,100,120,110,90,90]):
        setbar(f,i,p)
    ledger=run(f,Script({0:Intent(1),2:Intent(-1),4:Intent(0)}),cost_bps=2).trades
    scores,years,curves=score_tables(f,ledger,'XAU')
    full=scores.loc[(scores.side=='all')&(scores.period=='all')].iloc[0]
    assert_close(full.total_return,.1+20/110-.0004)
    assert_close(full.max_drawdown,(1.2-1.0998)/1.2)
    assert_close(curves['all'][0][-1],1+ledger.net_return.sum())
    assert years.loc[(years.side=='all')&(years.year==2025),'trades'].iloc[0]==2
    assert ((scores.exposure_calendar>=0)&(scores.exposure_calendar<=1)).all()
    # Verdict boundary tests: strict >95 and the frozen death precedence.
    assert instrument_label(1,1,95,1,1,100)=='说不清'
    assert instrument_label(1,1,95.1,1,1,100)=='活'
    assert instrument_label(1,1,99,1,1,99)=='说不清'
    assert instrument_label(0,1,99,1,1,99)=='死'
    assert strategy_label({'XAU':'活','BTC':'活','NAS':'死','EURUSD':'死'},'XAU')=='半死不活'
    pd.DataFrame(rows).to_csv(OUT/'hand_ledger.csv',index=False)
    return {'cases':len(set(r['case'] for r in rows)),'trades_checked':len(rows),
        'max_abs_error':max(abs(r['gross_return']-r['expected_gross']) for r in rows),'cost_bps':2.}


def synthetic_hours(count=420,kind='mixed'):
    h=np.arange(count,dtype=float)
    if kind=='trend':
        values=np.where(h<100,100+5*np.sin(h*2*np.pi/40),100+(h-100)*.7+1.5*np.sin(h*2*np.pi/13))
    elif kind=='range':
        values=100+10*np.sin(h*2*np.pi/40)
    else:
        values=150+12*np.sin(h*2*np.pi/55)+8*np.sin(h*2*np.pi/97)+h*.015
    prices=np.repeat(values,60)
    f=fixture(len(prices));f['open']=prices;f['close']=prices
    f['high']=prices+.2;f['low']=prices-.2
    return f


def perturb(frame,cut,seed):
    f=frame.copy()
    mask=f.timestamp>=cut
    rng=np.random.default_rng(seed)
    o=rng.uniform(60,300,int(mask.sum()));c=rng.uniform(60,300,int(mask.sum()))
    f.loc[mask,'open']=o;f.loc[mask,'close']=c
    f.loc[mask,'high']=np.maximum(o,c)+rng.uniform(0,5,len(o))
    f.loc[mask,'low']=np.minimum(o,c)-rng.uniform(0,5,len(o))
    return f


def prefix_equal(a,b,cut):
    def prefix(df,column,inclusive=False):
        if df.empty:
            return df
        mask=df[column]<=cut if inclusive else df[column]<cut
        return df.loc[mask].reset_index(drop=True)
    try:
        assert_frame_equal(prefix(a.signals,'signal_time',True),prefix(b.signals,'signal_time',True),check_dtype=False)
        assert_frame_equal(prefix(a.events,'time'),prefix(b.events,'time'),check_dtype=False)
        return True
    except AssertionError:
        return False


def test_no_future():
    f=synthetic_hours()
    cuts=[f.timestamp.iloc[h*60+30] for h in (90,211,330)]
    rows=[]
    for cls in (SMACross,Supertrend):
        baseline=run(f,cls())
        assert len(baseline.trades)>0
        for k,cut in enumerate(cuts):
            altered=run(perturb(f,cut,100+k),cls())
            assert prefix_equal(baseline,altered,cut),(cls.__name__,cut)
            rows.append({'strategy':cls.__name__,'cutoff':str(cut),'signals_before':int((baseline.signals.signal_time<=cut).sum()),
                'fills_before':int((baseline.events.time<cut).sum()),'identical':True})
    # Context must offer no unclosed bar even in multiple timeframe use.
    class Multi(Strategy):
        timeframes=('1h','4h','1D')
        def on_close(self,ctx):
            for hist in ctx.history.values():
                assert all(b.close_time<=ctx.now for b in hist)
                try:
                    hist[len(hist)]
                except IndexError:
                    pass
                else:
                    raise AssertionError('future index accessible')
            return None
    run(f.iloc[:3*1440].copy(),Multi())
    pd.DataFrame(rows).to_csv(OUT/'future_invariance.csv',index=False)
    return {'comparisons':6,'rows':rows,'multi_timeframe_guard':True}


def test_lag_and_leak():
    f=synthetic_hours(kind='trend')
    a=run(f,SMACross(),cost_bps=2)
    b=run(f,SMACross(),cost_bps=2,delay_bars=1)
    x,y=float(a.trades.net_return.sum()),float(b.trades.net_return.sum())
    assert abs(x-y)>1e-8
    assert a.trades.entry_time.iloc[0]!=b.trades.entry_time.iloc[0]
    class Leaky(Strategy):
        # Deliberate bypass: an illegally supplied full dataframe, never allowed by loader/API.
        def __init__(self,raw):
            self.future=raw.set_index('timestamp').close
        def on_close(self,ctx):
            t=ctx.now+pd.Timedelta(minutes=59)
            if t not in self.future.index:
                return None
            price=float(self.future.loc[t])
            current=ctx.history['1h'][-1].close
            return Intent(target=1 if price>current else -1,stop_distance=price/10)
    caught=[]
    for k,h in enumerate((90,211,330)):
        cut=f.timestamp.iloc[h*60+30]
        other=perturb(f,cut,987+k)
        caught.append(not prefix_equal(run(f,Leaky(f)),run(other,Leaky(other)),cut))
    assert all(caught),'Future-invariance test failed to detect intentional one-bar leak'
    result={'normal_total_return':x,'extra_lag_total_return':y,
        'normal_first_fill':str(a.trades.entry_time.iloc[0]),'delayed_first_fill':str(b.trades.entry_time.iloc[0]),
        'intentional_leak_detected':caught}
    pd.DataFrame([result]).to_csv(OUT/'lag_comparison.csv',index=False)
    return result


def test_buy_hold():
    f=fixture();setbar(f,0,100,103,99,102);setbar(f,len(f)-1,120,125,119,125)
    expected=125/100-1-.0002
    result=buy_hold(f,2,.1)
    assert_close(result['net_return'],expected)
    assert_close(result['exposure_scaled_net_return'],expected*.1)
    return {'expected':expected,'actual':result['net_return'],'error':abs(result['net_return']-expected)}


def test_costs():
    f=synthetic_hours(kind='range')
    a=run(f,SMACross(),cost_bps=0)
    b=run(f,SMACross(),cost_bps=2)
    c=run(f,SMACross(),cost_bps=4)
    assert len(a.trades)>5
    for other,cost in ((b,.0002),(c,.0004)):
        assert_frame_equal(a.trades[['entry_time','exit_time','entry_price','exit_price']],
            other.trades[['entry_time','exit_time','entry_price','exit_price']])
        assert_close(a.trades.net_return-other.trades.net_return,cost,atol=1e-15)
    return {'trades':len(a.trades),'max_error_base':float(np.max(np.abs(a.trades.net_return-b.trades.net_return-.0002))),
        'max_error_double':float(np.max(np.abs(a.trades.net_return-c.trades.net_return-.0004)))}


def test_resampling():
    cached=load('XAU')
    f,_=read_source(SOURCES['XAU'][0])
    assert_frame_equal(f,cached)
    del cached
    t=utc_index(f.timestamp)
    raw=f[OHLC].to_numpy()
    rng=np.random.default_rng(20261124)
    checked=[]
    def manual(row,frame=f,times=t,values=raw):
        left=times.searchsorted(row.open_time);right=times.searchsorted(row.close_time)
        block=values[left:right]
        expected=[block[0,0],block[:,1].max(),block[:,2].min(),block[-1,3]]
        assert_close([row.open,row.high,row.low,row.close],expected,atol=0)
        assert right-left==row.minute_count
        checked.append({'open_time':str(row.open_time),'close_time':str(row.close_time),
            'rows':int(row.minute_count),'open':row.open,'high':row.high,'low':row.low,'close':row.close})
    for tf in ('1h','1D'):
        bars=resample(f,tf)
        for index in rng.choice(len(bars),20,replace=False):
            manual(bars.iloc[index])
    dst=[]
    daily=resample(f,'1D')
    for year,spring,autumn in [(2024,'03-10','11-03'),(2025,'03-09','11-02'),(2026,'03-08','11-01')]:
        for day in (spring,autumn):
            center=pd.Timestamp(f'{year}-{day}',tz='UTC')
            selected=daily.loc[(daily.open_time>=center-pd.Timedelta(days=7))&(daily.open_time<center+pd.Timedelta(days=7))]
            for row in selected.iloc[[0,1,-2,-1]].itertuples(index=False):
                manual(row)
                local=row.open_time.tz_convert(NY)
                assert (local.hour,local.minute)==(17,0)
                assert (row.close_time.tz_convert(NY).hour,row.close_time.tz_convert(NY).minute)==(17,0)
                dst.append({'open_time':str(row.open_time),'close_time':str(row.close_time),
                    'ny_open':str(local),'utc_hour':row.open_time.hour})
    # Continuous synthetic data exposes the 23/25-hour day, even when real gold is closed Sunday.
    durations=[]
    for start in ('2025-03-07','2025-10-31'):
        continuous=fixture(5*1440,start=start)
        d=resample(continuous,'1D')
        hours=(d.close_time-d.open_time).dt.total_seconds()/3600
        durations.extend(hours.tolist())
        four=resample(continuous,'4h')
        assert ((four.close_time-four.open_time).dt.total_seconds()<=14400).all()
        for row in four.itertuples(index=False):
            assert row.open_time>=d.open_time.min()
    assert 23 in durations and 25 in durations
    # Test all advertised frequency/mode combinations for source membership/coverage.
    small=fixture(5*1440,start='2025-03-07')
    small['open']=np.arange(len(small))*.01+100
    small['close']=small.open+.002;small['high']=small.open+.003;small['low']=small.open-.003
    for mode in ('ny17','utc0','ny_session'):
        for tf in ('5min','15min','30min','1h','4h','1D'):
            bars=resample(small,tf,mode)
            for row in bars.iloc[::max(1,len(bars)//5)].itertuples(index=False):
                mask=(small.timestamp>=row.open_time)&(small.timestamp<row.close_time)
                if mode=='ny_session':
                    mask &= session_mask(small.timestamp)
                p=small.loc[mask]
                assert_close([row.open,row.high,row.low,row.close],
                    [p.open.iloc[0],p.high.max(),p.low.min(),p.close.iloc[-1]],atol=0)
    conversions=[]
    for date,nyhour,lonhour in [('2025-03-03',14,8),('2025-03-10',13,8),('2025-03-31',13,7),
        ('2025-10-24',13,7),('2025-10-27',13,8),('2025-11-03',14,8)]:
        ny=pd.Timestamp(date+' 09:30').tz_localize(NY).tz_convert('UTC')
        london=pd.Timestamp(date+' 08:00').tz_localize(LONDON).tz_convert('UTC')
        assert (ny.hour,ny.minute)==(nyhour,30) and london.hour==lonhour
        conversions.append({'date':date,'ny0930_utc':str(ny),'london0800_utc':str(london)})
    # Prefix-resampled bars must match full bars once their close is available.
    cut=small.timestamp.iloc[3*1440+137]
    for tf in ('1h','4h','1D'):
        a=resample(small,tf);b=resample(small.loc[small.timestamp<cut],tf)
        assert_frame_equal(a.loc[a.close_time<=cut].reset_index(drop=True),b)
    pd.DataFrame(checked).to_csv(OUT/'resample_manual.csv',index=False)
    pd.DataFrame(dst).to_csv(OUT/'dst_bars.csv',index=False)
    pd.DataFrame(conversions).to_csv(OUT/'timezone_conversion.csv',index=False)
    return {'random_hourly':20,'random_daily':20,'extra_dst_bars':len(dst),
        'continuous_day_hours':sorted(set(durations)),'timezone_backend':TZ_BACKEND,
        'all_frequency_mode_combinations':18,'max_price_error':0.}


def test_known_markets():
    trend=run(synthetic_hours(kind='trend'),SMACross(),cost_bps=2)
    ranging=run(synthetic_hours(kind='range'),SMACross(),cost_bps=2)
    x,y=float(trend.trades.net_return.sum()),float(ranging.trades.net_return.sum())
    assert x>0,('trend must profit',x)
    assert y<0,('range must lose',y)
    return {'trend_total_net':x,'range_total_net':y,'trend_trades':len(trend.trades),'range_trades':len(ranging.trades)}


def test_random_uniformity():
    rng=np.random.default_rng(SEED+800)
    f=fixture(1800)
    prices=100*np.exp(np.cumsum(rng.normal(0,.001,len(f))))
    for col in OHLC:
        f[col]=prices
    rows=[]
    for k in range(200):
        duration=int(rng.integers(5,121))
        # Exclude index 0 to respect the required first close before the first fill.
        entry=int(rng.integers(1,len(f)-duration))
        direction=int(rng.choice([-1,1]))
        actual=run(f,Script({entry-1:Intent(direction,max_hold_minutes=duration)}),cost_bps=1)
        assert len(actual.trades)==1
        assert_close(actual.trades.hold_minutes.iloc[0],duration,atol=0)
        eligible=np.arange(len(f))>0
        distribution=matched_distribution(f,actual.trades,1000,SEED+1000+k,1,eligible_mask=eligible)
        rank=percentile(float(actual.trades.net_return.mean()),distribution)
        rows.append({'repeat':k,'seed':SEED+1000+k,'entry_index':entry,'hold_minutes':duration,
            'direction':direction,'actual_net_bps':float(actual.trades.net_return.mean()*10000),'percentile':rank})
    ranks=np.sort(np.array([r['percentile']/100 for r in rows]))
    ks=float(max(np.max(np.arange(1,201)/200-ranks),np.max(ranks-np.arange(200)/200)))
    histogram=np.histogram(ranks,bins=np.linspace(0,1,11))[0].tolist()
    # Fixed before running: gross nonuniformity guard, not a demand for a perfect histogram.
    assert ks<.15,('random ranks strongly nonuniform',ks,histogram)
    pd.DataFrame(rows).to_csv(OUT/'random_uniformity_200.csv',index=False)
    pd.DataFrame({'percentile_bin':[f'{i*10}-{(i+1)*10}' for i in range(10)],'count':histogram}).to_csv(OUT/'random_histogram.csv',index=False)
    return {'repetitions':200,'null_runs_each':1000,'seed':SEED+800,'histogram_deciles':histogram,
        'ks_distance':ks,'prespecified_ks_limit':.15,'random_strategy_trades_per_repeat':1}


TESTS=[('1_hand',test_hand_calculation),('2_no_future',test_no_future),('3_lag_and_leak',test_lag_and_leak),
    ('4_buy_hold',test_buy_hold),('5_costs',test_costs),('6_resample_dst',test_resampling),
    ('7_known_markets',test_known_markets),('8_random_control',test_random_uniformity)]


def run_all():
    verify_rule()
    results=[]
    for name,fn in TESTS:
        started=time.perf_counter()
        try:
            evidence=fn()
            row={'test':name,'passed':True,'seconds':time.perf_counter()-started,'evidence':evidence}
        except Exception:
            row={'test':name,'passed':False,'seconds':time.perf_counter()-started,'traceback':traceback.format_exc()}
        results.append(row)
        print(f'TEST {name} {"PASS" if row["passed"] else "FAIL"} {row["seconds"]:.2f}s',flush=True)
        if not row['passed']:
            print(row['traceback'],flush=True)
        (OUT/'evidence.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    pd.DataFrame([{k:v for k,v in r.items() if k not in ('evidence','traceback')} for r in results]).to_csv(OUT/'summary.csv',index=False)
    if all(r['passed'] for r in results):
        manifest={str(p.relative_to(ROOT)):file_sha(p) for p in sorted(ROOT.rglob('*.py'))}
        (OUT/'code_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    return all(r['passed'] for r in results)
