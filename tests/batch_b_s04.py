"""S04 hand-priced synthetic fixtures."""
from types import SimpleNamespace as N
import numpy as np
import pandas as pd
from tests.batch_b_s06 import bar,context,Feed
from dataclasses import replace

def ha(o,h,l,c):return N(open=o,high=h,low=l,close=c)
RED1=ha(11,11,9,9.5)
RED2=ha(9.5,9.5,7,7.5)
DOJI=ha(7.5,9,6,7.6)
GREEN1=ha(7.55,10,7.55,9.5)
IGNORED=ha(9.5,11,9,10)
GREEN2=ha(9.75,13,9.75,12)

def mirror(x):return ha(20-x.open,20-x.low,20-x.high,20-x.close)

def test_ha_hand():
    from strategies.indicators_b import HeikinAshi
    z=HeikinAshi()
    actual=[z.add(b) for b in [bar(9,12,8,o=10),bar(9,10,6,o=8),bar(10,11,8,o=9)]]
    # HA_O starts (10+9)/2=9.5; closes 9.75,8.25,9.5.
    np.testing.assert_allclose([[b.open,b.high,b.low,b.close] for b in actual],
        [[9.5,12,8,9.75],[9.625,10,6,8.25],[8.9375,11,8,9.5]],rtol=0,atol=1e-12)

def test_stoch_hand():
    from strategies.indicators_b import Stochastic
    z=Stochastic(3,2,2)
    xs=[bar(1,3,0),bar(2,4,1),bar(3,5,2),bar(4,6,3),bar(5,7,4)]
    actual=[z.add(b) for b in xs]
    assert actual[:2]==[(None,None)]*2
    # raw bar3=60, bar4=(4-1)/(6-1)*100=60, bar5=60; K2=60, D2=60.
    assert actual[2]==(None,None);assert actual[3]==(60,None);assert actual[4]==(60,60)
    z=Stochastic(2,1,2)
    assert z.add(bar(10,10,10))==(None,None)
    assert z.add(bar(10,10,10))==(50,None)
    assert z.add(bar(10,10,10))==(50,50)
    z=Stochastic(14,1,3)
    vals=[z.add(bar(1,2,0)) for _ in range(16)]
    assert vals[12]==(None,None) and vals[13]==(50,None) and vals[15]==(50,50)
    # Different raw values explicitly prove smoothing order (K first, D second).
    z=Stochastic(1,2,2)
    vals=[z.add(bar(c,10,0)) for c in [2,6,10,4]]
    assert vals==[(None,None),(40,None),(80,60),(70,75)]

def make(seq,st=None,variant='main'):
    from strategies.s04_ha_stochastic import HAStochastic
    s=HAStochastic(variant=variant,timeframe='1min');s.ha=Feed(seq)
    s.stoch=Feed(st or [(10,10)]*len(seq))
    return s

def drive(s,n,position=None):
    qs=[]
    first=getattr(s,'test_index',0)
    for k in range(first,first+n):
        b=bar(100,101,5,k=k);b=replace(b,open_time=b.open_time+pd.Timedelta(hours=15),close_time=b.close_time+pd.Timedelta(hours=15))
        qs.append(s.on_close(context(b,position)))
    s.test_index=first+n
    return qs

def test_s04_sequence():
    seq=[RED1,RED2,DOJI,GREEN1,IGNORED,GREEN2]
    s=make(seq,[(10,10)]*3+[(90,90)]*3);q=drive(s,len(seq))
    assert q[:5]==[None]*5 and q[-1].target==1
    assert q[-1].stop is None and q[-1].take_profit is None  # no invented fixed exits
    s=make([mirror(x) for x in seq],[(90,90)]*3+[(10,10)]*3)
    q=drive(s,len(seq));assert q[-1].target==-1
    # altD alone adds the true signal-doji low, not HA_L=6.
    s=make(seq,variant='altD');q=drive(s,len(seq));assert q[-1].stop==5
    # Rejection is represented by no on_entry callback: a later clean confirmation
    # can still use unconsumed valid qualification; actual fill consumes it.
    s=make(seq+[GREEN2,GREEN2]);q=drive(s,len(seq));assert q[-1].target==1
    assert drive(s,1)[0].target==1
    s.on_entry(pd.Timestamp('2025-01-06',tz='UTC'));assert drive(s,1)[0] is None

def test_s04_boundaries():
    seq=[RED1,RED2,DOJI,GREEN1,GREEN2]
    for kd in [(20,19.999),(19.999,20),(20.001,10)]:
        s=make(seq,[(10,10)]*2+[kd]+[(10,10)]*2)
        assert all(q is None for q in drive(s,len(seq)))
    s=make(seq,[(10,10)]*2+[(19.999,19.999)]+[(90,90)]*2)
    assert drive(s,len(seq))[-1].target==1
    for bad in [[RED1,DOJI,GREEN1,GREEN2], # one trend candle is insufficient
                [RED1,RED2,mirror(DOJI),GREEN1,GREEN2], # wrong-color doji
                [RED1,RED2,DOJI,GREEN1,RED1,GREEN2], # old color cancels
                [RED1,RED2,DOJI,GREEN1,DOJI,GREEN2]]: # another doji resets count
        assert all(q is None for q in drive(make(bad),len(bad)))
    # Exactly 10% body qualifies; just above fails main but passes altC20%.
    from strategies.s04_ha_stochastic import classify
    assert classify(ha(10,15,5,11),.1)['doji']
    assert not classify(ha(10,15,5,11.000001),.1)['doji']
    assert classify(ha(10,15,5,11.000001),.2)['doji']
    assert not classify(ha(10,10,10,10),.1)['doji']
    # Large-body boundary and floating relative no-wick tolerance.
    assert classify(ha(10,12,10,11),.1)['strong']==1
    assert classify(ha(10,12,10,10.999999),.1)['strong']==0

def test_s04_exit_and_gap():
    from engine.api import PositionView,Context
    p=PositionView(-1,pd.Timestamp('2025-01-06',tz='UTC'),100,None,None)
    seq=[RED1,RED2,DOJI,GREEN1,GREEN2]
    s=make(seq);q=drive(s,len(seq),p);assert q[-1].target==0 and q[-1].reason=='ha_reverse'
    # Same-direction settings formed while holding never survive as new entries.
    p=PositionView(1,p.entry_time,100,None,None);s=make(seq+[GREEN2])
    assert all(q is None for q in drive(s,len(seq),p));assert drive(s,1)[0] is None
    s=make(seq);drive(s,3)
    b=bar(100,101,99);s.on_close(Context(b.close_time,{'1min':[b]},None,False,True,False))
    assert drive(s,1)[0] is None

def test_s04_window():
    from engine.bars import NY,session_mask
    from strategies.s04_ha_stochastic import HAStochastic
    session=HAStochastic().entry_session
    for day,utc_open in [('2025-01-06','14:30'),('2025-07-07','13:30')]:
        t=pd.DatetimeIndex([pd.Timestamp(day+' '+x,tz=NY) for x in ['09:29','09:30','15:59','16:00']]).tz_convert('UTC')
        assert t[1].strftime('%H:%M')==utc_open
        assert session_mask(t,**session).tolist()==[False,True,True,False]
    # Filter is for new orders only; after-window price is still an exit venue.
    from engine.api import Strategy,Intent
    from engine.core import run
    from tests.acceptance import fixture
    class Once(Strategy):
        strict_rules=True;day_mode='utc0';timeframes=('1min',);entry_session=session
        def on_close(self,ctx):
            if len(ctx.history['1min'])==1:return Intent(1)
    f=fixture(5,start='2025-01-06 20:58')
    r=run(f,Once(),'XAU');assert len(r.trades)==1
    assert r.trades.exit_reason.iloc[0]=='end_data' and r.trades.exit_time.iloc[0]>pd.Timestamp('2025-01-06 21:00Z')

def test_s04_full_manual():
    from strategies.s04_ha_stochastic import HAStochastic
    from engine.core import run
    from engine.oracle_s04 import enumerate_s04
    from tests.acceptance import fixture
    # 16 falling real bars seed Stoch. HA_O15=74-1/8192 by geometric recursion.
    # Next doji HA_O=(74-1/8192+70)/2; real O=C=A+.1,H=A+1,L=A-1,
    # giving HA_C=A+.05, positive doji and real-price K,D<20.
    a=(74-1/8192+70)/2
    bars=[[v,v+.1,v-.1,v] for v in range(100,68,-2)]
    bars += [[a+.1,a+1,a-1,a+.1],[a+3,a+3.5,a+2.5,a+3],
        [a+6,a+6.5,a+5.5,a+6],[a+7,a+7.5,a+6.5,a+7]]
    for direction in [1,-1]:
        f=fixture(100,start='2025-01-06 14:30')
        values=np.repeat(np.asarray(bars),5,axis=0)
        if direction<0:values=200-values[:,[0,2,1,3]]
        f[['open','high','low','close']]=values;f['signal_day']=True
        s=HAStochastic(symbol='XAU');r=run(f,s,'XAU')
        assert len(r.trades)==1
        t=r.trades.iloc[0];assert t.entry_index==95 and t.direction==direction
        np.testing.assert_allclose(t.entry_price,a+7 if direction>0 else 200-a-7,rtol=0,atol=1e-12)
        assert pd.isna(t.initial_stop) and t.exit_reason=='end_data'
        row={'策略':'S04','周期':'M5','规则套':'S04-main','品种':'XAU'}
        expected=enumerate_s04(row,f)[3]
        pd.testing.assert_frame_equal(r.trades[expected.columns],expected,check_dtype=False,rtol=1e-10,atol=1e-10)

TESTS=[test_ha_hand,test_stoch_hand,test_s04_sequence,test_s04_boundaries,test_s04_exit_and_gap,test_s04_window,test_s04_full_manual]
