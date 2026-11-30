"""S17 synthetic hand examples. No historical prices.
Flat 200 bars O=C100,H101,L99: SMA200=100, ATR20=2, U20=101.
Next C101 equals U: no breakout. C101.01: breakout, E102, SL97.998.
At next hour D20=99: L99 equal must hold; L98.99 exits99.
"""
import json
from dataclasses import replace
from types import MappingProxyType
import pandas as pd
from engine.api import Bar, History, Context, PositionView, Intent, Strategy
from engine.safety import ROOT

def context_bars(values, timeframe='1h'):
    h=History(); start=pd.Timestamp('2025-01-06',tz='UTC')
    for i,(o,hi,lo,c) in enumerate(values):
        a=start+pd.Timedelta(hours=i)
        h._append_closed(Bar(a,a+pd.Timedelta(hours=1),o,hi,lo,c,60,True))
    return Context(h[-1].close_time,MappingProxyType({timeframe:h}),None)

def feed(s, values):
    h=History();a=pd.Timestamp('2025-01-06',tz='UTC');q=None
    for i,(o,hi,lo,c) in enumerate(values):
        t=a+pd.Timedelta(hours=i);h._append_closed(Bar(t,t+pd.Timedelta(hours=1),o,hi,lo,c,60,True))
        q=s.on_close(Context(h[-1].close_time,MappingProxyType({'1h':h}),None))
    return q

def entry_edges():
    from strategies.s17_twenty_breakout import TwentyBreakout
    base=[(100,101,99,100)]*200
    assert feed(TwentyBreakout(),base[:199]) is None
    assert feed(TwentyBreakout(),base+[(100,102,99,101)]) is None
    q=feed(TwentyBreakout(),base+[(100,102,99,101.01)])
    assert q.target==1 and abs(q.stop_distance-4.1)<1e-10
    # Signal H102 must not be included in U20=101.
    s=TwentyBreakout();feed(s,base+[(100,102,99,101.01)])
    ctx=context_bars(base+[(100,103,99,102.01)])
    assert s.on_close(ctx) is None  # ongoing true condition does not retrigger
    # Above channel but below long-term SMA: no entry.
    assert feed(TwentyBreakout(),[(110,111,109,110)]*180+[(100,101,99,100)]*20+[(100,102,99,101.01)]) is None
    # The last199 closes sum19900, so C100 makes the inclusive SMA exactly100.
    equal_ma=[(100,101,99,100),(120,121,119,120)]+[(100,101,99,100)]*178+[(99,99.5,98.5,99)]*20
    assert feed(TwentyBreakout(),equal_ma+[(100,100.5,99,100)]) is None
    assert feed(TwentyBreakout(),equal_ma+[(100,100.5,99,100.01)]).target==1
    low_roll=base.copy();low_roll[180]=(100,101,90,100)
    assert feed(TwentyBreakout(),low_roll+[(100,102,99,101.01)]).channel_exit==99
    assert feed(TwentyBreakout(),base+[(100,101,98,98.99)]) is None
    q=feed(TwentyBreakout(variant='short'),base+[(100,101,98,98.99)])
    assert q.target==-1 and abs(q.stop_distance-4.1)<1e-10
    q=feed(TwentyBreakout(variant='closeanchor'),base+[(100,102,99,101.01)])
    assert abs(q.stop-96.91)<1e-10 and q.stop_distance is None
    q=feed(TwentyBreakout(variant='atrma'),base+[(100,102,99,101.01)])
    assert abs(q.stop_distance-4.005)<1e-10
    return {'equal_U_no_entry':True,'strict_breakout':True,'ATR_SMA20':2.05,'ATR_double_SMA':2.0025}

def execution_channels():
    from engine.channel import ChannelIntent
    from engine.core import run
    class Script(Strategy):
        timeframes=('1min',);strict_rules=True;day_mode='utc0'
        def __init__(self,d=1,levels=(95,95)):self.d=d;self.levels=levels
        def on_close(self,ctx):
            k=len(ctx.history['1min'])
            if k==1:return ChannelIntent(self.d,stop=90 if self.d==1 else 110,channel_exit=self.levels[0])
            if k==2 and ctx.position:return ChannelIntent(channel_exit=self.levels[1])
    def trial(row,d=1,levels=(95,95)):
        prices=[(100,100,100,100),(100,101,99,100),row]
        f=pd.DataFrame(prices,columns=['open','high','low','close'])
        f.insert(0,'timestamp',pd.date_range('2025-01-06',periods=3,freq='min',tz='UTC'))
        return run(f,Script(d,levels),'XAU').trades.iloc[0]
    t=trial((100,101,95,100));assert t.exit_reason=='end_data'
    t=trial((100,101,94.99,100));assert t.exit_reason=='channel' and t.exit_price==95
    t=trial((94,100,93,99));assert t.exit_reason=='channel_gap' and t.exit_price==94 and t.exit_at_open
    t=trial((94,101,89,100));assert t.exit_reason=='stop' and t.exit_price==90
    t=trial((100,101,94,100),levels=(98,93));assert t.exit_reason=='end_data'  # channel can loosen
    t=trial((100,105,99,100),-1,(105,105));assert t.exit_reason=='end_data'
    t=trial((100,105.01,99,100),-1,(105,105));assert t.exit_reason=='channel' and t.exit_price==105
    return {'equal_hold':True,'strict_cross':95,'gap':94,'SL_priority':90,'loosened':True,'short_mirror':True}

def state_and_variants():
    from strategies.s17_twenty_breakout import TwentyBreakout
    base=[(100,101,99,100)]*200
    ctx=context_bars(base+[(100,102,99,101.01)])
    s=TwentyBreakout();feed(s,base)
    assert s.on_close(replace(ctx,allow_entry=False)) is None
    s=TwentyBreakout();feed(s,base)
    pos=PositionView(1,ctx.now-pd.Timedelta(hours=2),100,90,None)
    q=s.on_close(replace(ctx,position=pos));assert q.target is None and q.channel_exit==99
    # The holding signal is not saved; an ongoing breakout after exit cannot reenter.
    assert s.on_close(context_bars(base+[(100,103,99,102.01)])) is None
    s=TwentyBreakout(variant='exitclose');feed(s,base)
    q=s.on_close(replace(context_bars(base+[(100,101,98,98.99)]),position=pos))
    assert q.target==0
    s=TwentyBreakout();feed(s,base)
    assert s.on_close(replace(ctx,reset_required=True)) is None
    assert TwentyBreakout(variant='m1').timeframes==('1min',)
    s=TwentyBreakout(variant='d55');assert s.timeframes==('1D',) and s.upper_length==55
    return {'warmup_reset':True,'no_cache_while_holding':True,'exitclose':True,'m1_d55':True}

def daily_E2():
    from strategies.s17_twenty_breakout import TwentyBreakout
    s=TwentyBreakout(variant='d55',symbol='BTC')
    ts=pd.date_range('2025-01-01',periods=3*1440,freq='min',tz='UTC')
    f=pd.DataFrame({'timestamp':ts,'open':100.,'high':101.,'low':99.,'close':100.})
    f=f.drop(index=list(range(1368,1440))+list(range(1440+1367,2880))).reset_index(drop=True)
    p=s.build_frames(f)['1D']
    assert p.minute_count.tolist()==[1368,1440]
    from engine.core import run
    class DailyProbe(Strategy):
        timeframes=('1D',);day_mode='utc0';strict_rules=True;exact_daily_entry=True
        def on_close(self,ctx):
            if len(ctx.history['1D'])==1:return Intent(1,stop=90)
    f=pd.DataFrame({'timestamp':pd.date_range('2025-01-01',periods=2880,freq='min',tz='UTC'),
        'open':100.,'high':101.,'low':99.,'close':100.}).drop(index=1440).reset_index(drop=True)
    assert run(f,DailyProbe(),'BTC').trades.empty
    old=DailyProbe();old.exact_daily_entry=False
    assert run(f,old,'BTC').trades.entry_time.iloc[0]==pd.Timestamp('2025-01-02 00:01',tz='UTC')
    return {'1368_accepted':True,'1367_rejected':True,'missing_UTC00_entry_cancelled_not_delayed':True}

def run_s17_tests():
    rows=[]
    for name,fn in [('S17_entry_edges',entry_edges),('S17_channel_execution',execution_channels),('S17_state_variants',state_and_variants),('S17_daily_E2',daily_E2)]:
        try:detail=fn();rows.append(dict(test=name,passed=True,detail=detail))
        except Exception:
            import traceback
            rows.append(dict(test=name,passed=False,error=traceback.format_exc()))
        print('BATCH_C_TEST',rows[-1],flush=True)
    (ROOT/'tests'/'s17_evidence.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    return all(r['passed'] for r in rows)
