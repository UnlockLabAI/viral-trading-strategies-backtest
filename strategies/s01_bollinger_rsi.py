# Explicit rule crosswalk: rule ID -> implementing function(s).
# | rule | code |
# | S01-R1 | BollingerRSI.reset/on_close: BB30 population std x2 |
# | S01-R2 | BollingerRSI.reset/on_close: Wilder RSI13; 25/75 entry thresholds |
# | S01-R3 | BollingerRSI.on_close: flat-only false-to-true condition |
# | S01-R4 | BollingerRSI.on_close: moving middle-band target / altA close exit |
# | S01-R5 | BollingerRSI.on_close: subjective narrow-band filter explicitly omitted |
# | S01-V1 | engine.batch.factory; expansion.prepare_new: TSLA RTH D1 |
# | S01-V2 | BollingerRSI.on_close: close input, SMA30, std30 x2, offset0 |
# | S01-V3 | BollingerRSI.reset: up/down Smooth13 |
# | S01-V4 | BollingerRSI.on_close: 70/50/30 display lines do not affect entry |
# | S01-D02 | BollingerRSI.reset/on_close; common.Smooth |
# | S01-D03 | BollingerRSI.on_close; core.run target updates |
# | S01-D04 | BollingerRSI.on_close: no main stop; altB ATR14 stop |
# | S01-D05 | BollingerRSI.on_close: no subjective filter |
# | S01-D06 | engine.core.run strict next-bucket scheduling |
# | S01-D07 | engine.core.run protect/finish |
# | S01-D08 | engine.core.run enter/protect |
# | S01-D09 | on_close flat check; engine.core.run single position/on_entry |
# | S01-D10 | engine.core.finish/reprice; engine.metrics.score_tables |
# | S01-D11 | engine.expansion.prepare_minutes; engine.core.run complete bars/gap reset |
# | S01-D12 | reset/on_close; strategies.common.Smooth/ATR |
# | S01-D13 | engine.core.BASE_COST_BPS/reprice; engine.batch.run_row |
# | S01-D14 | engine.bars.session_mask; engine.core.run deadline/end_data |
# | S01-D81 | engine.expansion.prepare_new/exclude_dates/adjust_splits; engine.core gap reset |
# Rule map (v2/specs/01):
# S01-R1,R2,V2,V3,V4,D02,D12 -> reset/on_close + common.Smooth,ATR.
# S01-R3 -> on_close rising-edge long/short booleans, flat-only Intent.
# S01-R4,D03,D04 -> on_close moving take_profit; altA close exit; altB ATR stop.
# S01-R5,D05 -> no subjective narrow-band filter (explicit omission).
# S01-V1,D81 -> expansion STOCKS/exclude_dates/adjust_splits/prepare_new.
# S01-D06,D07,D08,D09,D14 -> core.run strict mode (next quote/protection/single holding).
# S01-D10,D13 -> core.reprice,metrics,BASE_COST_BPS; D11 -> strict resampling/quality/reset.
from collections import deque
import numpy as np
from engine.api import Intent
from .common import V2,Smooth,ATR

class BollingerRSI(V2):
    timeframes=('1D',)
    def reset(self):
        self.prices=deque(maxlen=30);self.up=Smooth(13,1/13);self.down=Smooth(13,1/13)
        self.prev=None;self.was_long=False;self.was_short=False;self.atr=ATR()
    def on_close(self,ctx):
        b=self.begin(ctx);self.prices.append(b.close);atr=self.atr.add(b)
        if self.prev is not None:
            u=self.up.add(max(0,b.close-self.prev));d=self.down.add(max(0,self.prev-b.close))
        else:u=d=None
        self.prev=b.close
        ready=len(self.prices)==30 and u is not None and d is not None
        mid=float(np.mean(self.prices)) if len(self.prices)==30 else None
        std=float(np.std(self.prices)) if len(self.prices)==30 else None
        rsi=None if u is None or d is None else (100*u/(u+d) if u+d else 50.)
        long=bool(ready and b.close<mid-2*std and rsi<25)
        short=bool(ready and b.close>mid+2*std and rsi>75)
        trigger=(1 if long and not self.was_long else -1 if short and not self.was_short else 0)
        self.was_long=long;self.was_short=short
        self.log(ctx,close=b.close,mid=mid,std=std,rsi=rsi,atr=atr,trigger=trigger)
        if not ready:return None
        if ctx.position:
            p=ctx.position
            if self.variant=='altA':
                if p.direction*(b.close-mid)>=0:return Intent(0,reason='middle_close')
            else:return Intent(take_profit=mid)
        elif trigger and ctx.allow_entry:
            return Intent(trigger,take_profit=None if self.variant=='altA' else mid,
                stop_distance=atr if self.variant=='altB' else None)

def create(**kwargs):return BollingerRSI(**kwargs)
