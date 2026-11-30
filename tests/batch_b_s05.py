"""S05 synthetic fixtures and UTC01 anchor tests."""
from collections import deque
import numpy as np
import pandas as pd
from tests.batch_b_s06 import Feed,bar,context

def test_s05_utc01_anchor():
    from engine.bars import resample
    from tests.acceptance import fixture
    for day in ['2025-01-06','2025-07-07']:
        f=fixture(480,start=day+' 01:00');p=np.arange(480,dtype=float)+100
        f['open']=p;f['high']=p+2;f['low']=p-1;f['close']=p+1
        b=resample(f,'4h_utc01','utc0')
        assert b.open_time.dt.strftime('%H:%M').to_list()==['01:00','05:00']
        assert b.close_time.dt.strftime('%H:%M').to_list()==['05:00','09:00']
        np.testing.assert_allclose(b[['open','high','low','close']],[[100,341,99,340],[340,581,339,580]],rtol=0,atol=0)
        assert (b.minute_count==240).all() and b.complete_coverage.all()
        missing=resample(f.drop(index=300),'4h_utc01','utc0')
        assert missing.complete_coverage.tolist()==[True,False]
    f=fixture(300,start='2025-01-06 00:00');b=resample(f,'4h_utc01','utc0')
    assert b.open_time.dt.strftime('%Y-%m-%d %H:%M').tolist()==['2025-01-05 21:00','2025-01-06 01:00']
    assert b.complete_coverage.tolist()==[False,True]

def test_s05_ema_atr_chandelier_hand():
    from strategies.common import Smooth,ATR
    from strategies.s05_ema_pullback import EMAPullback
    z=Smooth(50,2/51);vals=[z.add(x) for x in range(1,52)]
    assert vals[:49]==[None]*49;assert vals[49:]==[25.5,26.5]
    atr=ATR(22);actual=[]
    for tr in range(1,24):actual.append(atr.add(bar(100,100+tr/2,100-tr/2)))
    assert actual[:21]==[None]*21
    np.testing.assert_allclose(actual[21:],[11.5,(11.5*21+23)/22],rtol=0,atol=1e-12)
    s=EMAPullback(timeframe='1min');s.ema=Feed([100]*23)
    for tr in range(1,24):s.on_close(context(bar(100,100+tr/2,100-tr/2,k=tr-1)))
    np.testing.assert_allclose([s.long_stop,s.short_stop],[111.5-3*actual[-1],88.5+3*actual[-1]],rtol=0,atol=1e-12)

BASE=[(99,100,98,99),(101,106,100,105),(106,110,105,109),
      (108,112,104,107),(107,111,102,106),(106,113,100,111)]

def make(n,variant='main'):
    from strategies.s05_ema_pullback import EMAPullback
    s=EMAPullback(variant=variant,timeframe='1min');s.ema=Feed([100]*n);s.atr=Feed([1]*n)
    s.highs=deque([100]*22,maxlen=22);s.lows=deque([100]*22,maxlen=22)
    s.ranges=deque([10]*20,maxlen=20);return s

def drive(s,rows,position=None,broken_at=None):
    from engine.api import Context
    out=[];first=getattr(s,'test_index',0)
    for j,(o,h,l,c) in enumerate(rows):
        b=bar(c,h,l,o=o,k=first+j)
        ctx=context(b,position)
        if j==broken_at:ctx=Context(b.close_time,ctx.history,position,False,True,False)
        out.append(s.on_close(ctx))
    s.test_index=first+len(rows)
    return out

def mirrored(rows):return [(200-o,200-l,200-h,200-c) for o,h,l,c in rows]

def test_s05_state_and_fixed_level():
    s=make(len(BASE));q=drive(s,BASE)
    assert q[:-1]==[None]*(len(BASE)-1) and q[-1].target==1
    assert s.break_level==110 # excludes p1 H112 and never redraws to later highs
    assert q[-1].stop==110 and q[-1].rr==2 and q[-1].take_profit is None
    s=make(len(BASE));q=drive(s,mirrored(BASE))[-1]
    assert q.target==-1 and q.stop==90 and q.rr==2
    equality=[(100,101,99,100)]+BASE[1:]
    assert drive(make(len(equality)),equality)[-1].target==1
    assert drive(make(len(equality)),mirrored(equality))[-1].target==-1
    s=make(2);drive(s,[BASE[0],(100,101,99,100)]);assert s.direction==0
    # A single red candle followed by doji/green is not two back-to-back reds.
    lone=BASE[:4]+[(107,111,103,107),BASE[-1]]
    assert all(q is None for q in drive(make(len(lone)),lone))
    # Equality is not a breakout; next strict close can use the same retained level.
    seq=BASE[:-1]+[(106,111,100,110),(106,113,100,110.000001)]
    q=drive(make(len(seq)),seq);assert q[-2] is None and q[-1].target==1
    # Actual-fill callback consumes; a rejected attempt leaves a ready setup.
    seq=BASE+[BASE[-1],BASE[-1]];s=make(len(seq));assert drive(s,seq[:6])[-1].target==1
    assert drive(s,seq[6:7])[0].target==1
    s.on_entry(pd.Timestamp('2025-01-06',tz='UTC'));assert drive(s,seq[7:])[0] is None

def test_s05_cancel_and_range_threshold():
    # L exactly EMA is allowed; infinitesimal penetration invalidates even if C>B.
    assert drive(make(len(BASE)),BASE)[-1].target==1
    bad=BASE[:-1]+[(106,113,99.999999,111)]
    assert all(q is None for q in drive(make(len(bad)),bad))
    bad=BASE[:3]+[(108,112,99,107)]+BASE[4:]
    assert all(q is None for q in drive(make(len(bad)),bad))
    # Prior20 mean exactly3: 15*2 + ranges 2,6,5,8,9 =60. Current excluded.
    prefix=BASE[:-1]
    exact=prefix+[(106,111,102,111)] # range9 ==3*3, rejects main, altB4 accepts
    s=make(len(exact));s.ranges=deque([2]*20,maxlen=20)
    assert all(q is None for q in drive(s,exact))
    s=make(len(exact),'altB');s.ranges=deque([2]*20,maxlen=20)
    assert drive(s,exact)[-1].target==1
    near=prefix+[(106,111,102.000001,111)];s=make(len(near));s.ranges=deque([2]*20,maxlen=20)
    assert drive(s,near)[-1].target==1
    four=prefix+[(106,114,102,111)];s=make(len(four),'altB');s.ranges=deque([2]*20,maxlen=20)
    assert all(q is None for q in drive(s,four))
    assert all(q is None for q in drive(make(len(BASE)),BASE,broken_at=4))

def test_s05_timing_and_holding():
    from engine.api import PositionView
    # Crossing bar itself cannot count as pullback candle 1.
    seq=[BASE[0],(106,107,100,105),(107,108,103,106),BASE[-1]]
    assert all(q is None for q in drive(make(len(seq)),seq))
    # Two red gap-up bars can both remain above B; first post-confirmation bar only.
    seq=BASE[:3]+[(115,116,111,113),(114,115,111,112),(112,114,110,111)]
    q=drive(make(len(seq)),seq);assert q[4] is None and q[5].target==1
    p=PositionView(1,pd.Timestamp('2025-01-06',tz='UTC'),112,109,118)
    s=make(len(BASE));assert all(q is None for q in drive(s,BASE,p))
    s=make(1,'altC');q=drive(s,[(120,130,115,125)],p)[0]
    assert q.target is None and q.stop==127
    s=make(1,'altC');assert drive(s,[(110,111,105,108)],p)[0] is None # never loosen

def test_s05_real_and_sampled_execution():
    from engine.core import run
    from tests.acceptance import fixture
    from engine.expansion import synthesize
    # Full rule state is injected only at indicator seeds; execute actual strategy.
    rows=BASE+[(112,113,111,112),(116,117,115,116)]
    for direction in [1,-1]:
        f=fixture(len(rows));v=np.asarray(rows,dtype=float)
        if direction<0:v=200-v[:,[0,2,1,3]]
        f[['open','high','low','close']]=v
        s=make(len(rows));r=run(f,s,'XAU');assert len(r.trades)==1
        t=r.trades.iloc[0];assert t.entry_index==6 and t.direction==direction
        np.testing.assert_allclose([t.entry_price,t.initial_stop,t.exit_price],[112,110,116] if direction>0 else [88,90,84],rtol=0,atol=1e-12)
        assert t.exit_reason=='take_profit'
    # AUDJPY sampled P: target116 crossed at P118, receive118 at minute end.
    prices=[]
    for o,h,l,c in BASE:prices.extend([o,h,l,(o+c)/2,c])
    prices.extend([112,118,112,112,112])
    f=fixture(len(prices))
    for col in ['open','high','low','close']:f[col]=prices
    s=make(7);s.timeframes=('5min',)
    r=run(f,s,'AUDJPY');t=r.trades.iloc[0]
    assert t.entry_time==f.timestamp.iloc[30]+pd.Timedelta(minutes=1)
    assert t.exit_time==f.timestamp.iloc[31]+pd.Timedelta(minutes=1) and t.exit_price==118
    a=fixture(3);b=fixture(3);a['close']=[.7,.8,.9];b['close']=[100,101,102];b=b.drop(index=1)
    out=synthesize(a,b,'multiply');assert len(out)==2
    np.testing.assert_allclose(out[['open','high','low','close']],[[70]*4,[91.8]*4],rtol=0,atol=1e-12)

def test_s05_full_manual():
    from strategies.s05_ema_pullback import EMAPullback
    from engine.oracle_s05 import enumerate_s05
    from engine.core import run
    from tests.acceptance import fixture
    vals=[[100,101,99,100]]*50+[[100,107,99,106],[107,111,105,110],
        [109,113,106,108],[108,112,105,107],[108,114,106,112],[113,145,112,140]]
    f=fixture(len(vals)*240,start='2025-01-06 01:00')
    f[['open','high','low','close']]=np.repeat(np.asarray(vals,dtype=float),240,axis=0);f['signal_day']=True
    atr=2.
    for tr in [8,6,7,7,8]:atr=(21*atr+tr)/22
    stop=114-3*atr;target=113+2*(113-stop)
    r=run(f,EMAPullback(symbol='XAU'),'XAU');assert len(r.trades)==1
    t=r.trades.iloc[0];assert t.entry_index==55*240 and t.exit_index==55*240
    np.testing.assert_allclose([t.entry_price,t.initial_stop,t.exit_price],[113,stop,target],rtol=0,atol=1e-10)
    assert t.exit_reason=='take_profit'
    row={'策略':'S05','周期':'H4','规则套':'S05-main','品种':'XAU'}
    expected=enumerate_s05(row,f)[3]
    pd.testing.assert_frame_equal(r.trades[expected.columns],expected,check_dtype=False,rtol=1e-9,atol=1e-9)

TESTS=[test_s05_utc01_anchor,test_s05_ema_atr_chandelier_hand,test_s05_state_and_fixed_level,
    test_s05_cancel_and_range_threshold,test_s05_timing_and_holding,test_s05_real_and_sampled_execution,test_s05_full_manual]
