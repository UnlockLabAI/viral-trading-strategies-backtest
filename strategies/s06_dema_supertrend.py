# Rule crosswalk (v2/06; all unique section-4 IDs):
# S06-R1,V2 -> reset DEMA200 real close, two independent SMA seeds.
# S06-R2,V3,F1,D11 -> indicators_b.SuperTrend: hl2/TR/RMA12 x3,
#   previous-close band clamps, previous-band strict flips, first trend +1.
# S06-R3,R6,R7,D03,D04 -> on_close: valid-predecessor false->true combination;
#   altB only current ST flip, either order otherwise, symmetric shorts.
# S06-R4,D02 -> signal ST fixed SL; altA favorable closing ST updates only.
# S06-R5 -> on_close holding branch: ST flips issue target0, no TP.
# S06-V1,D01 -> batch.factory + frozen plan ETH/BTC M15 proxies, not DOGE/LTC.
# S06-D05 -> core strict next bucket first real M1 O, missing cancels entry.
# S06-D06,D07 -> core enter/protect/finish: real OHLC, gap SL, valid E.
# S06-D08 -> on_close flat-only, conditions evolve while holding; core same-time
#   exit block, no cached entries/no re-use while combination stays true.
# S06-D09,D12 -> core.finish/reprice/BASE_COST_BPS + metrics fixed notional.
# S06-D10 -> expansion.prepare_minutes E2>=1368, core complete buckets/reset;
#   stock E1/E5 override original text; gaps before first new signal suppressed.
# S06-D13 -> bars.session_mask/core end_data; all available quote times.
from engine.api import Intent
from .common import V2
from .indicators_b import DEMA,SuperTrend

class DEMASuperTrend(V2):
    timeframes=('15min',)
    def reset(self):
        self.dema=DEMA(200);self.st=SuperTrend(sma=self.variant=='altC')
        self.previous=None;self.previous_trend=None
    def on_close(self,ctx):
        b=self.begin(ctx);dema=self.dema.add(b.close);st=self.st.add(b)
        ready=dema is not None and st is not None
        combo=(bool(ready and b.close>dema and st[0]==1),bool(ready and b.close<dema and st[0]==-1))
        trigger=0
        if ready and self.previous is not None:
            if self.variant=='altB':
                trigger=1 if combo[0] and self.previous_trend==-1 else -1 if combo[1] and self.previous_trend==1 else 0
            else:trigger=1 if combo[0] and not self.previous[0] else -1 if combo[1] and not self.previous[1] else 0
        self.previous=combo if ready else None
        self.previous_trend=None if st is None else st[0]
        self.log(ctx,close=b.close,dema=dema,trend=None if st is None else st[0],
            st=None if st is None else st[1],lower=None if st is None else st[2],
            upper=None if st is None else st[3],atr=None if st is None else st[4],trigger=trigger)
        if st is None:return None
        if ctx.position is not None:
            p=ctx.position
            if st[0]!=p.direction:return Intent(0,reason='st_flip')
            if self.variant=='altA' and p.direction*(st[1]-p.stop)>0:return Intent(stop=st[1])
        elif trigger and ctx.allow_entry and st[1]>0:return Intent(trigger,stop=st[1])

def create(**kwargs):return DEMASuperTrend(**kwargs)
