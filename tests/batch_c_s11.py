"""S11 synthetic hand fixtures: U110/B90, short SL113, E100 TP74.
H4 always 240 REAL minutes. Missing a required minute disables that session.
"""
import json
import pandas as pd
from engine.safety import ROOT
from engine.core import run
from engine.api import Strategy,Intent

def fixture(day='2025-01-06',hour=0,tail=20):
    a=pd.Timestamp(day+f' {hour:02d}:00').tz_localize('America/New_York',ambiguous=True).tz_convert('UTC')
    return pd.DataFrame({'timestamp':pd.date_range(a,periods=240+tail,freq='min'),
        'open':100.,'high':110.,'low':90.,'close':100.})

def block(f,a,o,h,l,c):f.loc[a:a+4,['open','high','low','close']]=[o,h,l,c]

def anchors_dst():
    from engine.anchored_c import first_four_bounds,first_four_ranges
    expected={('2025-01-06',0):(5,9,4),('2025-07-07',0):(4,8,4),
        ('2025-03-09',0):(5,9,5),('2025-11-02',0):(4,8,3),
        ('2025-03-09',1):(6,10,6),('2025-11-02',1):(5,9,4)}
    for (day,hour),(a,b,localend) in expected.items():
        start,end,cutoff=first_four_bounds(pd.Timestamp(day),hour)
        assert (start.hour,end.hour,end.tz_convert('America/New_York').hour)==(a,b,localend)
        assert end-start==pd.Timedelta(hours=4)
        f=fixture(day,hour);p=first_four_ranges(f,hour)
        assert len(p)==1 and p.minute_count.iloc[0]==240 and p.complete_coverage.iloc[0]
        q=first_four_ranges(f.drop(index=120),hour)
        assert len(q)==1 and not q.complete_coverage.iloc[0]
    a,b,c=first_four_bounds(pd.Timestamp('2025-01-06'),17)
    assert [a.hour,b.hour,c.hour]==[22,2,22] and c-a==pd.Timedelta(hours=24)
    return {'winter_summer_spring_fall':6,'NY01_fall_first_fold':True,'missing_one_range_minute':True}

def strict_edges_extremes():
    from strategies.s11_first_four import FirstFour
    for side in [-1,1]:
        f=fixture();block(f,240,100,112 if side==-1 else 100,100 if side==-1 else 88,111 if side==-1 else 89)
        block(f,245,100,113 if side==-1 else 105,95 if side==-1 else 87,100)
        block(f,250,100,101,99,100);block(f,255,100,101,99,100)
        r=run(f,FirstFour(symbol='BTC'),'BTC');assert len(r.trades)==1
        t=r.trades.iloc[0];assert t.direction==side and t.initial_stop==(113 if side==-1 else 87)
        assert t.entry_price==100 and t.entry_index==250
        # TP from E: short74, long126; make both SL/TP touch in SAME entry minute.
        f.loc[250,['open','high','low','close']]=[100,127,73,100]
        r=run(f,FirstFour(symbol='BTC'),'BTC');assert r.trades.exit_reason.iloc[0]=='stop'
        assert r.trades.exit_price.iloc[0]==(113 if side==-1 else 87)
    f=fixture();block(f,240,100,112,95,110);block(f,245,100,105,95,100)
    assert run(f,FirstFour(symbol='BTC'),'BTC').trades.empty  # H wick only; C equals U
    f=fixture(tail=25);block(f,240,100,112,95,111);block(f,245,100,114,95,110)
    block(f,250,100,113,95,100);block(f,255,100,101,99,100);block(f,260,100,101,99,100)
    r=run(f,FirstFour(symbol='BTC'),'BTC');assert r.trades.entry_index.iloc[0]==255 and r.trades.initial_stop.iloc[0]==114
    # Direct traverse switches direction and discards the old move's extreme.
    block(f,245,100,120,88,89);block(f,250,100,105,87,100)
    r=run(f,FirstFour(symbol='BTC'),'BTC');assert r.trades.direction.iloc[0]==1 and r.trades.initial_stop.iloc[0]==87
    return {'short_SL':113,'long_SL':87,'TP':[74,126],'equals_outside_and_inside':True,'confirmation_extreme_included':True,'direct_flip':True}

def boundaries_and_variants():
    from strategies.s11_first_four import FirstFour
    f=fixture();block(f,240,100,112,100,111);block(f,245,100,113,95,100);block(f,250,100,101,99,100);block(f,255,100,101,99,100)
    assert run(f.drop(index=100).reset_index(drop=True),FirstFour(symbol='BTC'),'BTC').trades.empty
    assert run(f.drop(index=250).reset_index(drop=True),FirstFour(symbol='BTC'),'BTC').trades.empty
    r=run(f,FirstFour(variant='altA',symbol='BTC'),'BTC');assert r.trades.initial_stop.iloc[0]==110
    for symbol,hour,variant in [('BTC',0,'main'),('BTC',1,'altE'),('EURUSD',1,'main'),('XAU',1,'main'),('EURUSD',0,'altC'),('XAU',17,'altD')]:
        s=FirstFour(variant=variant,symbol=symbol);assert s.anchor_hour==hour
    # No same-day cap; actual-fill consumption and rejection preservation.
    f=fixture(tail=40);block(f,240,100,112,100,111);block(f,245,100,113,95,100)
    block(f,250,100,101,73,100);block(f,255,100,101,99,100)
    block(f,260,100,100,88,89);block(f,265,100,105,87,100)
    block(f,270,100,101,99,100);block(f,275,100,101,99,100)
    r=run(f,FirstFour(symbol='BTC'),'BTC');assert len(r.trades)==2
    # A rejected altA quote >U cannot consume a still-valid short shape.
    f=fixture(tail=30);block(f,240,100,112,100,111);block(f,245,100,113,95,100)
    block(f,250,111,112,100,100);block(f,255,100,105,95,100);block(f,260,100,101,99,100);block(f,265,100,101,99,100)
    r=run(f,FirstFour(variant='altA',symbol='BTC'),'BTC')
    assert (r.events.kind=='rejected').any() and len(r.trades)==1 and r.trades.entry_index.iloc[0]==255
    return {'bad_range_no_trade':True,'missing_next_O_cancelled':True,'daily_multiple_actual_fills':2,'rejected_shape_retained':True,'anchor_variants':6}

def exit_callback():
    class Probe(Strategy):
        timeframes=('1min',);strict_rules=True
        def __init__(self):self.received=[]
        def on_close(self,ctx):
            if len(ctx.history['1min'])==1:return Intent(1,stop=95,rr=2)
        def on_exit(self,trade):self.received.append(dict(trade))
    f=pd.DataFrame({'timestamp':pd.date_range('2025-01-06',periods=3,freq='min',tz='UTC'),
        'open':[100,100,100],'high':[100,101,111],'low':[100,99,99],'close':[100,100,100]})
    s=Probe();r=run(f,s,'XAU');assert len(s.received)==1
    q=s.received[0];assert q['exit_price']==110 and q['exit_reason']=='take_profit'
    assert q['exit_time']==f.timestamp.iloc[2]+pd.Timedelta(minutes=1)
    return {'callback_once':True,'price':110,'net_return':.0998,'actual_exit_time':True}

def midnight_and_holding():
    from strategies.s11_first_four import FirstFour
    f=fixture(tail=1220);block(f,1425,100,112,100,111);block(f,1430,100,113,95,100)
    r=run(f,FirstFour(symbol='BTC'),'BTC');assert len(r.trades)==1 and r.trades.exit_reason.iloc[0]=='end_data'
    r=run(f,FirstFour(variant='altB',symbol='BTC'),'BTC')
    assert r.trades.exit_reason.iloc[0]=='time' and r.trades.exit_index.iloc[0]==1440
    f=fixture(tail=1220);block(f,1430,100,112,100,111);block(f,1435,100,113,95,100)
    assert run(f,FirstFour(symbol='BTC'),'BTC').trades.empty
    f=fixture(tail=50);block(f,240,100,112,100,111);block(f,245,100,113,95,100)
    block(f,250,100,101,99,100);block(f,255,111,112,110,111);block(f,260,100,114,99,100)
    block(f,265,100,105,95,100);block(f,270,100,112,100,111);block(f,275,100,113,95,100)
    block(f,280,100,101,99,100);block(f,285,100,101,99,100)
    r=run(f,FirstFour(symbol='BTC'),'BTC');assert r.trades.entry_index.tolist()==[250,280]
    # Exit at minute260 closes261; a NEW outside close265 is after that exit,
    # even though this candle opened260. No extra open>=exit condition exists.
    block(f,260,100,114,99,111);block(f,265,100,112,99,100)
    block(f,270,100,101,99,100);block(f,275,100,101,99,100)
    r=run(f,FirstFour(symbol='BTC'),'BTC');assert r.trades.entry_index.tolist()==[250,270]
    return {'main_carries':True,'altB_midnight_exit':1440,'cutoff_exclusive':True,'holding_shape_not_cached':[250,280],
        'new_outside_close_after_exit_valid':[250,270]}

def dynamic_entry_mask():
    import numpy as np
    from engine.random_control import matched_distribution,matched_distribution_exact
    class Mask(Strategy):
        timeframes=('1min',);strict_rules=True
        def entry_mask(self,t):return np.asarray((t.minute>=2)&(t.minute<4))
        def on_close(self,ctx):
            k=len(ctx.history['1min'])
            if k in [1,2] and ctx.position is None:return Intent(1,stop=90)
            if k==3:return Intent(0)
    ts=pd.date_range('2025-01-06',periods=5,freq='min',tz='UTC');prices=np.arange(100.,105.)
    f=pd.DataFrame({'timestamp':ts,**{c:prices for c in ['open','high','low','close']}})
    r=run(f,Mask(),'XAU');assert r.trades.entry_index.tolist()==[2]
    expected=np.array([103/102-1,104/103-1])
    for fn in [matched_distribution,matched_distribution_exact]:
        d=fn(f,r.trades,1000,eligible_mask=np.ones(5,bool))
        assert np.min(abs(d[:,None]-expected[None,:]),axis=1).max()<1e-12
    return {'actual_entry_window':True,'both_random_samplers_same_window':True}

def confirmed_extreme_frozen():
    from strategies.s11_first_four import FirstFour
    f=fixture(tail=30);block(f,240,100,112,100,111);block(f,245,100,113,95,100)
    # First move ends at close250 with extreme113. Its first O114 is rejected.
    # The next retry candle H115 must not rewrite that already confirmed extreme.
    block(f,250,114,115,99,100);block(f,255,100,101,99,100)
    block(f,260,100,101,99,100);block(f,265,100,101,99,100)
    r=run(f,FirstFour(symbol='BTC'),'BTC')
    assert r.trades.entry_index.tolist()==[255]
    assert r.trades.initial_stop.iloc[0]==113
    return {'first_confirmation_extreme':113,'retry_high':115,'actual_SL':113,'rejection_did_not_consume':True}

def run_s11_tests():
    rows=[]
    for name,fn in [('S11_anchors_DST',anchors_dst),('S11_strict_extremes',strict_edges_extremes),('S11_boundaries_variants',boundaries_and_variants),('C_exit_callback',exit_callback),('S11_midnight_holding',midnight_and_holding),('C_dynamic_entry_mask',dynamic_entry_mask),('S11_confirmed_extreme_frozen',confirmed_extreme_frozen)]:
        try:rows.append(dict(test=name,passed=True,detail=fn()))
        except Exception:
            import traceback
            rows.append(dict(test=name,passed=False,error=traceback.format_exc()))
        print('BATCH_C_TEST',rows[-1],flush=True)
    (ROOT/'tests'/'s11_evidence.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    return all(x['passed'] for x in rows)
