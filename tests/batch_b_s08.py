"""S08 synthetic hand cases; no real-market scores."""
import numpy as np
import pandas as pd
from types import SimpleNamespace as N
from tests.batch_b_s06 import Feed,bar,context
from tests.batch_b_s04 import ha,mirror,drive

R1=ha(13,13,11,12)          # span2, flat top, red
R2=ha(12.5,12.5,7.5,12.4) # span5, very small body but still clean red
D=ha(11,13,9,11.1)        # span4>2 OR 4>5; only one comparison true
NEUTRAL=ha(11,12,10,11)

def make(seq,emas=None,variant='main',symbol='NAS'):
    from strategies.s08_ha_ema100 import HAEMA100
    s=HAEMA100(variant=variant,symbol=symbol)
    s.ha=Feed(seq);s.ema=Feed(emas or [10]*len(seq));return s

def test_s08_ema_source_seed():
    from strategies.s08_ha_ema100 import HAEMA100
    for variant,expected in [('main',90),('altA',100)]:
        s=HAEMA100(variant=variant)
        for k in range(100):
            q=s.on_close(context(bar(100,120,60,o=80,k=k)))
            assert q is None
            if k<99:assert s.ema.value is None
        assert s.ema.value==expected

def test_s08_pattern_and_targets():
    s=make([R1,R2,D]);q=drive(s,3)
    assert q[:2]==[None,None] and q[-1].target==1
    np.testing.assert_allclose([q[-1].stop,q[-1].take_profit],[8.99,17.01],rtol=0,atol=1e-12)
    # Doji color is not a required reversal; both signs may confirm this setup.
    s=make([R1,R2,ha(11.2,13,9,11.1)]);assert drive(s,3)[-1].target==1
    s=make([mirror(x) for x in [R1,R2,D]])
    q=drive(s,3)[-1];assert q.target==-1
    np.testing.assert_allclose([q.stop,q.take_profit],[11.01,2.99],rtol=0,atol=1e-12)
    s=make([R1,R2,D],variant='altD');q=drive(s,3)[-1]
    assert q.stop==9 and q.take_profit==17
    # Same-color dirty bar is ignored, opposite-color non-doji resets.
    dirty=ha(13,13.5,10.5,11)
    s=make([R1,dirty,R2,D]);assert drive(s,4)[-1].target==1
    s=make([R1,R2,ha(11,14,11,13),D]);assert all(q is None for q in drive(s,4))
    s=make([R1,D]);assert all(q is None for q in drive(s,2))
    s=make([R1,R2,D],emas=[10,10,11.1]);assert all(q is None for q in drive(s,3))

def test_s08_shape_boundaries():
    from strategies.s08_ha_ema100 import is_doji
    assert is_doji(ha(10,15,5,11),.1)
    assert not is_doji(ha(10,15,5,11.000001),.1)
    assert is_doji(ha(10,15,5,11.000001),.2)
    assert is_doji(ha(10,22,9,11),.1) # lower wick exactly equals body
    assert not is_doji(ha(10,22,9.000001,11),.1)
    assert not is_doji(ha(10,12,10,10),.1) # lower wick must be >0
    assert not is_doji(ha(10,10,10,10),.1)
    # Strict larger-than versus either predecessor; equality with both fails.
    same1=ha(13,13,9,12);same2=ha(12.5,12.5,8.5,11.5)
    s=make([same1,same2,D]);assert all(q is None for q in drive(s,3))
    # Wide positive-price doji could imply a negative short target: reject it.
    s=make([ha(1,1.2,1,1.1),ha(1.1,1.3,1.1,1.2),ha(1.1,3,1,1.2)],emas=[2]*3)
    assert all(q is None for q in drive(s,3))

def test_s08_reject_consumption_and_holding():
    from engine.api import PositionView
    # First order is not filled: next fresh larger doji may use retained pullback.
    second=ha(11,13.1,8.9,11.1)
    s=make([R1,R2,D,second,second]);assert drive(s,3)[-1].target==1
    assert drive(s,1)[0].target==1
    s.on_entry(pd.Timestamp('2025-01-06',tz='UTC'));assert drive(s,1)[0] is None
    p=PositionView(1,pd.Timestamp('2025-01-06',tz='UTC'),12,8.99,17.01)
    s=make([R1,R2,D,D]);assert all(q is None for q in drive(s,3,p));assert drive(s,1)[0] is None

def test_s08_real_execution():
    from engine.core import run
    from tests.acceptance import fixture
    for direction in (1,-1):
        for case in ['target_gap','both','open_target_then_stop','stop_gap']:
            f=fixture(6,price=12,start='2025-01-06 15:00')
            f[['open','high','low','close']]=[12,13,11,12]
            vals={'target_gap':[18,19,10,18],'both':[12,18,8,12],
                'open_target_then_stop':[18,19,8,12],'stop_gap':[8,10,7,8]}[case]
            f.loc[4,['open','high','low','close']]=vals
            seq=[R1,R2,D,NEUTRAL,NEUTRAL,NEUTRAL]
            if direction<0:
                f[['open','high','low','close']]=20-f[['open','low','high','close']].to_numpy()
                seq=[mirror(x) for x in seq]
            r=run(f,make(seq),'NAS');assert len(r.trades)==1
            t=r.trades.iloc[0];assert t.entry_index==3 and t.entry_price==(12 if direction>0 else 8)
            expected=17.01 if case=='target_gap' else 8 if case=='stop_gap' else 8.99
            if direction<0:expected=20-expected
            np.testing.assert_allclose(t.exit_price,expected,rtol=0,atol=1e-12)
            assert t.exit_reason==('take_profit' if case=='target_gap' else 'stop_gap' if case=='stop_gap' else 'stop')
            assert t.entry_price!=(13 if direction>0 else 7)  # fill never HA endpoint
            # Risk simulation must use E=12/8 to SL, not the drawn P=13/7.
            np.testing.assert_allclose(t.stop_distance,3.01,rtol=0,atol=1e-12)
            np.testing.assert_allclose(1000/t.stop_distance*abs(t.entry_price-t.initial_stop),1000,rtol=0,atol=1e-9)

def test_s08_window():
    from engine.bars import NY,session_mask
    from strategies.s08_ha_ema100 import HAEMA100
    from engine.core import run
    from tests.acceptance import fixture
    for day,utc_open in [('2025-01-06','15:00'),('2025-07-07','14:00')]:
        session=HAEMA100().entry_session
        t=pd.DatetimeIndex([pd.Timestamp(day+' '+x,tz=NY) for x in ['09:59','10:00','11:59','12:00']]).tz_convert('UTC')
        assert t[1].strftime('%H:%M')==utc_open
        assert session_mask(t,**session).tolist()==[False,True,True,False]
        for clock,expected in [('09:57',1),('11:57',0),('11:56',1)]:
            start=pd.Timestamp(day+' '+clock,tz=NY).tz_convert('UTC')
            f=fixture(6,12,start=str(start));f[['open','high','low','close']]=[12,13,11,12]
            r=run(f,make([R1,R2,D,NEUTRAL,NEUTRAL,NEUTRAL]),'NAS')
            assert len(r.trades)==expected
            if expected:assert r.trades.exit_reason.iloc[0]=='end_data' # 12:00 is not a forced close
    session=HAEMA100().entry_session
    assert session_mask(pd.DatetimeIndex([pd.Timestamp('2025-01-11 10:00',tz=NY)]),**session)[0]
    assert HAEMA100(variant='altC').entry_session is None

def test_s08_full_manual():
    from engine.core import run
    from engine.oracle_s08 import enumerate_s08
    from strategies.s08_ha_ema100 import HAEMA100
    from tests.acceptance import fixture
    # Exact recursive HA_O after 20 up bars, two red pullbacks and the doji.
    a=108-10/(2**22)
    values=[[v,v+.5,v-.5,v] for v in ([100]*100+[110]*20+[108,107])]
    values += [[a+.1,a+2,a-2,a+.1],[a+.2,a+.5,a,a+.2],[a+7,a+8,a+1,a+7]]
    for direction in [1,-1]:
        f=fixture(125,start='2025-01-06 13:00');v=np.asarray(values)
        if direction<0:v=220-v[:,[0,2,1,3]]
        f[['open','high','low','close']]=v;f['signal_day']=True
        result=run(f,HAEMA100(symbol='NAS'),'NAS');assert len(result.trades)==1
        t=result.trades.iloc[0];assert t.entry_index==123 and t.exit_index==124 and t.direction==direction
        expected=[a+.2,a-2.01,a+6.01] if direction>0 else [220-a-.2,220-a+2.01,220-a-6.01]
        np.testing.assert_allclose([t.entry_price,t.initial_stop,t.exit_price],expected,rtol=0,atol=1e-9)
        assert t.exit_reason=='take_profit'
        row={'策略':'S08','周期':'M1','规则套':'S08-main','品种':'NAS'}
        oracle=enumerate_s08(row,f)[3]
        pd.testing.assert_frame_equal(result.trades[oracle.columns],oracle,check_dtype=False,rtol=1e-9,atol=1e-9)

TESTS=[test_s08_ema_source_seed,test_s08_pattern_and_targets,test_s08_shape_boundaries,
    test_s08_reject_consumption_and_holding,test_s08_real_execution,test_s08_window,test_s08_full_manual]
