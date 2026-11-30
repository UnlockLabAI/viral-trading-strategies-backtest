"""S06 synthetic fixtures with manual answers."""
from types import SimpleNamespace as N
import numpy as np
import pandas as pd
from engine.api import Bar,Context,PositionView

def bar(c=10,h=11,l=9,o=None,k=0):
    t=pd.Timestamp('2025-01-06',tz='UTC')+pd.Timedelta(minutes=k)
    return Bar(t,t+pd.Timedelta(minutes=1),c if o is None else o,h,l,c,1,True)

def context(b,p=None,allow=True,reset=False):
    return Context(b.close_time,{'1min':[b]},p,allow,False,reset)

def test_dema():
    from strategies.indicators_b import DEMA
    z=DEMA(3);actual=[z.add(x) for x in [1,2,3,6,2,8]]
    assert actual[:4]==[None]*4
    np.testing.assert_allclose(actual[4:],[3,6.75],rtol=0,atol=1e-12)
    # EMA1: 2,4,3,5.5; EMA2 seeds at (2+4+3)/3=3 then 4.25.

def test_supertrend():
    from strategies.indicators_b import SuperTrend
    z=SuperTrend(2,1)
    rows=[(11,9,10),(12,10,11),(12,10,10),(10,8,8),(10,8,10),(14,12,14)]
    actual=[z.add(bar(c,h,l)) for h,l,c in rows]
    assert actual[0] is None
    expected=[(1,9,9,13,2),(1,9,9,13,2),(-1,11,9,11,2),(-1,11,7,11,2),(1,10,10,11,3)]
    np.testing.assert_allclose(actual[1:],expected,rtol=0,atol=1e-12)
    # Lower 7 is clamped to 9 while prevC>9; upper 16 clamped to 11.
    # Equality does not flip: C==previous band preserves trend.
    z=SuperTrend(1,1);z.add(bar(10,11,9))
    assert z.add(bar(8,10,8))[0]==1  # equals old lower=8
    # RMA2 TR sequence 2,2,6 ->4 versus SMA2 ->4; fourth TR2 ->3 vs4.
    a=SuperTrend(2,1);b=SuperTrend(2,1,sma=True)
    for x in [bar(10,11,9),bar(10,11,9),bar(10,13,7),bar(10,11,9)]:
        aa=a.add(x);bb=b.add(x)
    assert aa[-1]==3 and bb[-1]==4

class Feed:
    def __init__(self,seq):self.seq=iter(seq)
    def add(self,x):return next(self.seq)

def injected(variant,emas,sts):
    from strategies.s06_dema_supertrend import DEMASuperTrend
    s=DEMASuperTrend(variant=variant,timeframe='1min');s.dema=Feed(emas);s.st=Feed(sts)
    return s

def test_s06_edges():
    up=(1,8,8,12,2);down=(-1,12,8,12,2)
    # ST first, then price strictly crosses DEMA. Equality is false.
    s=injected('main',[10]*4,[up]*4)
    assert s.on_close(context(bar(9))) is None
    assert s.on_close(context(bar(10))) is None
    q=s.on_close(context(bar(10.001)));assert q.target==1 and q.stop==8 and q.take_profit is None
    assert s.on_close(context(bar(11))) is None
    s=injected('main',[10]*3,[down]*3)
    assert s.on_close(context(bar(11))) is None
    assert s.on_close(context(bar(10))) is None
    q=s.on_close(context(bar(9.999)));assert q.target==-1 and q.stop==12
    # First valid DEMA has no valid predecessor: no invented cross at seed.
    s=injected('main',[None,10,10],[up,up,up])
    assert all(s.on_close(context(bar(11))) is None for _ in range(3))
    # AltB requires a fresh ST flip; it drops the later DEMA-only crossing.
    s=injected('altB',[10]*3,[down,up,up])
    assert s.on_close(context(bar(9))) is None
    assert s.on_close(context(bar(9))) is None
    assert s.on_close(context(bar(11))) is None
    s=injected('altB',[10]*2,[down,up]);s.on_close(context(bar(11)))
    assert s.on_close(context(bar(11))).target==1
    # Holding never emits reverse entry. Flip requests next-open exit.
    p=PositionView(1,pd.Timestamp('2025-01-06',tz='UTC'),10,8,None)
    s=injected('main',[10]*3,[up,down,down]);s.on_close(context(bar(11),p))
    assert s.on_close(context(bar(9),p)).target==0
    assert s.on_close(context(bar(9))) is None
    s=injected('altA',[10]*2,[(1,9,9,12,2),(1,7,7,12,2)])
    assert s.on_close(context(bar(11),p)).stop==9
    assert s.on_close(context(bar(11),p)) is None  # never loosen
    s=injected('main',[10]*2,[down,up]);s.on_close(context(bar(9)))
    assert s.on_close(context(bar(11),allow=False)) is None
    s=injected('main',[10]*2,[down,(1,-1,-1,12,20)]);s.on_close(context(bar(9)))
    assert s.on_close(context(bar(11))) is None  # nonpositive protection is invalid

TESTS=[test_dema,test_supertrend,test_s06_edges]
