"""S10 synthetic hand tests. Daily body bias, strict confirmed swings,
H1 SFP then next-hour M5 first gap/retrace; a.high101/c.low102, SL99, E105 TP117.
"""
import json
from types import MappingProxyType
import pandas as pd
import numpy as np
from engine.api import Bar,History,Context,PositionView
from engine.safety import ROOT

NY='America/New_York'
def bar(when,width=5,o=100,h=105,l=95,c=100):
    a=pd.Timestamp(when).tz_localize(NY).tz_convert('UTC') if pd.Timestamp(when).tzinfo is None else pd.Timestamp(when).tz_convert('UTC')
    return Bar(a,a+pd.Timedelta(minutes=width),o,max(h,o,c),min(l,o,c),c,width,True)
def daily(day,o=100,h=110,l=90,c=105):return bar(day+' 17:00',1440,o,h,l,c)
def prior_hours(mirror=False):
    v=[bar('2025-01-06 '+t,60,l=lo) for t,lo in [('05:00',95),('06:00',90),('07:00',95),('13:00',95),('14:00',92),('15:00',95)]]
    return [flip(b) for b in v] if mirror else v
def flip(b):return Bar(b.open_time,b.close_time,200-b.open,200-b.low,200-b.high,200-b.close,b.minute_count,b.complete_coverage)
def context(five,hours=None,days=None,pos=None,**kw):
    now=five[-1].close_time;hist={}
    for tf,values in [('5min',five),('1h',hours or []),('1D',days or [])]:
        h=History()
        for b in values:
            if b.close_time<=now:h._append_closed(b)
        hist[tf]=h
    return Context(now,MappingProxyType(hist),pos,**kw)
def ready(variant='main',mirror=False):
    from strategies.s10_daily_sweep import DailySweep
    s=DailySweep(variant=variant,symbol='NAS');hs=prior_hours(mirror)
    ds=[daily('2025-01-04',h=104,l=96,c=100),daily('2025-01-05')]
    if mirror:ds=[flip(b) for b in ds]
    m=[bar('2025-01-07 09:25')]
    if mirror:m=[flip(b) for b in m]
    s.on_close(context(m,hs,ds))
    sweep=bar('2025-01-07 09:00',60,h=106,l=89,c=93)
    if mirror:sweep=flip(sweep)
    hs=hs+[sweep];m.append(bar('2025-01-07 09:55',c=93) if not mirror else flip(bar('2025-01-07 09:55',c=93)))
    s.on_close(context(m,hs,ds));assert s.qual is not None
    return s,m,hs,ds

def daily_points():
    from strategies.s10_daily_sweep import DailySweep
    s=DailySweep(symbol='NAS');hs=prior_hours();ds=[daily('2025-01-04',h=104,l=96,c=100),daily('2025-01-05')]
    s.on_close(context([bar('2025-01-07 09:25')],hs,ds))
    assert s.bias==1 and [p[1] for p in s.points]==[90,92]
    # Equal low is no strict three-candle swing.
    hs=[bar('2025-01-06 05:00',60,l=90),bar('2025-01-06 06:00',60,l=90),bar('2025-01-06 07:00',60,l=95)]
    s=DailySweep(symbol='NAS');s.on_close(context([bar('2025-01-07 09:25')],hs,ds));assert not s.points
    for variant,c,expected in [('main',100,0),('altA',104,0),('altA',104.01,1)]:
        s=DailySweep(variant=variant,symbol='NAS');d=[ds[0],daily('2025-01-05',c=c)]
        s.on_close(context([bar('2025-01-07 09:25')],prior_hours(),d));assert s.bias==expected
    return dict(strict_swings=[90,92],equal_low_rejected=True,doji_no_bias=True,altA_equal_H_no_bias=True)

def sfp_edges():
    from strategies.s10_daily_sweep import DailySweep
    for mirror in [False,True]:
        s,m,hs,ds=ready(mirror=mirror);assert s.qual['level']==(108 if mirror else 92)
        assert s.qual['at']==pd.Timestamp('2025-01-07 10:00',tz=NY).tz_convert('UTC')
    def one(low,close):
        s=DailySweep(symbol='NAS');hs=prior_hours();ds=[daily('2025-01-05')];m=[bar('2025-01-07 09:25')]
        s.on_close(context(m,hs,ds));r=bar('2025-01-07 09:00',60,l=low,c=close)
        m.append(bar('2025-01-07 09:55',c=close));s.on_close(context(m,hs+[r],ds));return s,m,hs+[r],ds
    s,_,_,_=one(92,93);assert s.qual is None  # touching newest92, never raiding it
    s,m,hs,ds=one(91.99,92);assert s.qual is None and s.pending is not None
    r=bar('2025-01-07 10:00',60,l=93,c=93);m.append(bar('2025-01-07 10:55',c=93))
    s.on_close(context(m,hs+[r],ds));assert s.qual['level']==92
    s,m,hs,ds=one(91.99,91.9)
    r=bar('2025-01-07 10:00',60,l=92,c=92);hs.append(r);m.append(bar('2025-01-07 10:55',c=92));s.on_close(context(m,hs,ds))
    r=bar('2025-01-07 11:00',60,l=92,c=93);hs.append(r);m.append(bar('2025-01-07 11:55',c=93));s.on_close(context(m,hs,ds));assert s.qual is None
    return dict(latest_point=92,short_mirror=108,equal_sweep_no_signal=True,equal_reclaim_waits=True,only_next_H1_reclaim=True)

def fvg_case(variant='main',mirror=False,retrace_low=101.5,retrace_close=103,c_low=102):
    s,m,hs,ds=ready(variant,mirror)
    bars=[bar('2025-01-07 10:00',o=100,h=101,l=99,c=100),
        bar('2025-01-07 10:05',o=103,h=103,l=102,c=102.5),
        bar('2025-01-07 10:10',o=103,h=104,l=c_low,c=103)]
    q=None
    for b in bars:
        m.append(flip(b) if mirror else b);q=s.on_close(context(m,hs,ds));assert q is None
    b=bar('2025-01-07 10:15',o=max(103,retrace_low),h=max(104,retrace_close),l=retrace_low,c=retrace_close)
    m.append(flip(b) if mirror else b);q=s.on_close(context(m,hs,ds))
    return s,q,m,hs,ds
def fvg_and_risk():
    for mirror in [False,True]:
        s,q,_,_,_=fvg_case(mirror=mirror)
        assert q.target==(-1 if mirror else 1) and q.stop==(101 if mirror else 99) and q.rr==2
    assert fvg_case(retrace_low=102)[1] is not None
    assert fvg_case(retrace_low=102.01)[1] is None
    assert fvg_case(retrace_close=102)[1] is None
    assert fvg_case(c_low=101)[1] is None
    assert fvg_case(retrace_low=99)[1] is None  # SL touch invalidates, including equal
    s,q,m,hs,ds=fvg_case(retrace_low=104,retrace_close=104)
    assert q is None and s.fvg['sl']==99 and s.fvg['lo']==101
    m.append(bar('2025-01-07 10:20',o=103,h=104,l=101.5,c=103));q=s.on_close(context(m,hs,ds));assert q.stop==99
    return dict(first_gap_fixed_SL=99,retrace_after_third_only=True,gap_touch_inclusive=True,close_strict=True,SL_touch_cancels=True)

def counts_and_sessions():
    from strategies.s10_daily_sweep import DailySweep
    s,q,m,hs,ds=fvg_case();assert not s.counts and not s.used
    point=s.qual['point'];s.on_entry(m[-1].close_time);assert s.counts[s.day]==1 and point in s.used
    s.on_exit(dict(entry_time=m[-1].close_time,exit_time=m[-1].close_time+pd.Timedelta(minutes=1),net_return=.01))
    m.append(bar('2025-01-07 10:20',o=103,h=104,l=101.5,c=103));assert s.on_close(context(m,hs,ds)) is None
    assert s.won.get(s.day)
    s=DailySweep(symbol='NAS');dates=pd.to_datetime(['2025-01-06 14:29Z','2025-01-06 14:30Z','2025-01-06 21:00Z','2025-07-07 13:30Z','2025-07-06 13:30Z'])
    assert s.entry_mask(dates).tolist()==[False,True,False,True,False]
    s=DailySweep(variant='altC',symbol='NAS')
    dates=pd.to_datetime(['2025-03-10 07:59Z','2025-03-10 08:00Z','2025-03-31 07:00Z','2025-03-31 20:00Z'])
    assert s.entry_mask(dates).tolist()==[False,True,True,False]
    assert s._window(pd.Timestamp('2025-03-10 13:30Z'))[0]=='NY'
    s=DailySweep(variant='altC',symbol='NAS');hs=prior_hours();ds=[daily('2025-01-05')]
    s.on_close(context([bar('2025-01-07 02:55')],hs,ds));assert s.session[0]=='London'
    day=s.day;s.counts[day]=1;used=s.points[0][0];s.used.add(used)
    s.qual=dict(point=used,level=90,at=pd.Timestamp('2025-01-07 08:00Z'),until=pd.Timestamp('2025-01-07 16:00Z'))
    s.on_close(context([bar('2025-01-07 09:25')],hs,ds))
    assert s.session[0]=='NY' and s.qual is None and s.counts[day]==1 and used in s.used
    s,q,m,hs,ds=fvg_case();saved_qual=dict(s.qual);saved_gap=dict(s.fvg)
    s.on_entry(m[-1].close_time);s.on_exit(dict(entry_time=m[-1].close_time,net_return=-.01))
    s.pending_point=s.points[0][0];s.on_entry(m[-1].close_time+pd.Timedelta(minutes=1))
    s.on_exit(dict(entry_time=m[-1].close_time,net_return=-.01));s.qual=saved_qual;s.fvg=saved_gap
    m.append(bar('2025-01-07 10:20',o=103,h=104,l=101.5,c=103))
    assert s.on_close(context(m,hs,ds)) is None and s.counts[s.day]==2
    return dict(actual_fill_counts=True,rejected_does_not_count=True,used_point_consumed_on_fill=True,first_win_stops=True,
        NY_winter_summer_weekend=True,UK_US_different_DST=True,NY_priority=True)

def variants_and_layers():
    from strategies.s10_daily_sweep import DailySweep
    assert fvg_case(c_low=100.5)[1] is None
    assert fvg_case(variant='altB',c_low=100.5)[1].stop==99
    assert fvg_case(variant='altD')[1].rr==3
    s=DailySweep(variant='altE',symbol='NAS');t=pd.to_datetime(['2025-01-07 12:59Z','2025-01-07 13:00Z'])
    assert s.entry_mask(t).tolist()==[False,True]
    s,q,m,hs,ds=fvg_case();m.append(bar('2025-01-07 10:55',o=103,h=104,l=101.5,c=103))
    assert s.on_close(context(m,hs,ds)) is None  # next-hour end exclusive
    s,m,hs,ds=ready();pos=PositionView(1,m[-1].close_time,100,95,110)
    s.on_close(context(m,hs,ds,pos=pos));assert s.qual is None and s.fvg is None and s.pending is None
    # Single-position trade example at actual E105, fixed candle-a SL99 => TP117.
    from engine.api import Strategy,Intent
    from engine.core import run
    class Execute(Strategy):
        strict_rules=True;timeframes=('1min',)
        def on_close(self,ctx):
            if len(ctx.history['1min'])==1:return Intent(1,stop=99,rr=2)
    f=pd.DataFrame({'timestamp':pd.date_range('2025-01-07',periods=3,freq='min',tz='UTC'),
        'open':[100.,105,118],'high':[100.,106,119],'low':[100.,104,98],'close':[100.,105,110]})
    r=run(f,Execute(),'NAS');assert r.trades.initial_stop.iloc[0]==99 and r.trades.exit_price.iloc[0]==99 and r.trades.exit_reason.iloc[0]=='stop'
    f.loc[2,'low']=100.;r=run(f,Execute(),'NAS');assert r.trades.exit_price.iloc[0]==117
    return dict(altB_only_endpoints=True,altD_RR3=True,altE_08=True,expiry_right_open=True,holding_clears=True,E105_SL99_TP117_both_SL_first=True)

def full_minute_oracle():
    from strategies.s10_daily_sweep import DailySweep
    from engine.oracle_s10_c import PlainDailySweep
    from engine.core import run
    import engine.oracle_sessions_c as oracle
    old=getattr(oracle,'PlainDailySweep',None);oracle.PlainDailySweep=PlainDailySweep
    ts=pd.date_range('2025-01-05 17:00','2025-01-07 11:05',freq='min',tz=NY).tz_convert('UTC')
    f=pd.DataFrame({'timestamp':ts,'open':100.,'high':100.2,'low':99.8,'close':100.})
    def set_range(a,b,values):
        left=pd.Timestamp(a,tz=NY).tz_convert('UTC');right=pd.Timestamp(b,tz=NY).tz_convert('UTC')
        f.loc[(f.timestamp>=left)&(f.timestamp<right),['open','high','low','close']]=values
    for hour,low in [(5,95),(6,90),(7,95),(13,95),(14,92),(15,95)]:
        set_range(f'2025-01-06 {hour:02d}:00',f'2025-01-06 {hour+1:02d}:00',[100,105,low,100])
    set_range('2025-01-06 16:59','2025-01-06 17:00',[100,105,99.8,105])
    set_range('2025-01-07 09:45','2025-01-07 09:46',[100,100.2,89,93])
    set_range('2025-01-07 09:59','2025-01-07 10:00',[100,100.2,92.9,93])
    for a,b,vals in [('10:00','10:05',[100,101,99,100]),('10:05','10:10',[103,103,102,102.5]),
        ('10:10','10:15',[103,104,102,103]),('10:15','10:20',[103,104,101.5,103]),
        ('10:20','10:21',[105,106,104,105]),('10:21','10:22',[118,119,100,118])]:set_range('2025-01-07 '+a,'2025-01-07 '+b,vals)
    try:
        for mirror in [False,True]:
            data=f.copy()
            if mirror:
                data[['open','high','low','close']]=np.column_stack([200-f.open,200-f.low,200-f.high,200-f.close])
            r=run(data,DailySweep(symbol='NAS'),'NAS')
            assert len(r.trades)==1 and r.trades.entry_price.iloc[0]==(95 if mirror else 105)
            assert r.trades.initial_stop.iloc[0]==(101 if mirror else 99) and r.trades.exit_price.iloc[0]==(83 if mirror else 117)
            e,_,_=oracle.enumerate_sessions(data,{'策略':'S10','规则套':'S10-main','品种':'NAS'})
            cols=['entry_index','entry_time','entry_price','direction','initial_stop','exit_index','exit_time','exit_price','exit_reason','exit_at_open']
            pd.testing.assert_frame_equal(r.trades[cols],e[cols],check_dtype=False,rtol=1e-10,atol=1e-10)
    finally:
        if old is None:del oracle.PlainDailySweep
        else:oracle.PlainDailySweep=old
    return dict(raw_M1_to_NY17_H1_M5=True,independent_full_ledger_long_short=True,actual_fill_anchor=[105,95],targets=[117,83])

def run_s10_tests():
    rows=[]
    for name,fn in [('S10_daily_points',daily_points),('S10_SFP_edges',sfp_edges),('S10_FVG_risk',fvg_and_risk),('S10_counts_sessions',counts_and_sessions),('S10_variants_layers',variants_and_layers),('S10_full_minute_oracle',full_minute_oracle)]:
        try:rows.append(dict(test=name,passed=True,detail=fn()))
        except Exception:
            import traceback
            rows.append(dict(test=name,passed=False,error=traceback.format_exc()))
        print('BATCH_C_TEST',rows[-1],flush=True)
    (ROOT/'tests'/'s10_evidence.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    return all(x['passed'] for x in rows)
if __name__=='__main__':
    from engine.safety import install
    install();run_s10_tests()
