# Explicit rule crosswalk: rule ID -> implementing function(s).
# | rule | code |
# | S12-R1 | MACDZero.on_close: directional cross and strict both-line zero side |
# | S12-R2 | MACDZero.on_close: close versus EMA200 chart bars |
# | S12-R3 | MACDZero.on_close: fixed signal EMA +/- q stop and rr1.5 |
# | S12-R4 | MACDZero.on_close: confirmed 2-left/2-right fractal and retouch |
# | S12-R5 | MACDZero.on_close: active level plus EMA and MACD requirements |
# | S12-V1 | engine.batch.factory: ETH M15 row |
# | S12-V2 | MACDZero.reset/on_close: EMA12/26/9 |
# | S12-V3 | MACDZero.reset/on_close: EMA200 close |
# | S12-F1 | MACDZero.on_close; common.Smooth SMA seeds |
# | S12-D04 | MACDZero.on_close: confirmed cross, strict zero inequalities |
# | S12-D05 | MACDZero.on_close/on_entry: fractal activation, cancel, consume; altB bypass |
# | S12-D06 | MACDZero.on_close: fixed stop q or altA zero buffer, rr1.5 |
# | S12-D07 | engine.core.run strict next-bucket scheduling |
# | S12-D08 | engine.core.run protect/finish |
# | S12-D09 | engine.core.run enter/protect |
# | S12-D10 | on_close flat check; engine.core.run single position/on_entry |
# | S12-D11 | engine.core.finish/reprice; engine.metrics.score_tables |
# | S12-D12 | engine.expansion.prepare_minutes; engine.core.run complete bars/gap reset |
# | S12-D13 | reset/on_close; strategies.common.Smooth/ATR |
# | S12-D14 | engine.core.BASE_COST_BPS/reprice; engine.batch.run_row |
# | S12-D15 | engine.bars.session_mask; engine.core.run deadline/end_data |
# Rule map (v2/specs/12):
# S12-R1,D04 -> on_close cross and strict both-lines zero-side tests.
# S12-R2,V3 -> EMA200 close (200 chart bars).
# S12-R3,D06 -> fixed signal EMA +/- q, rr=1.5; altA q=0.
# S12-R4,R5,D05 -> confirmed strict 2-left/2-right fractal; nearest level activation,
# cancellation, consumed level, no hindsight; altB removes only this filter.
# S12-V1 -> M15 ETH configured; V2,F1,D13 -> EMA12/26 and nested EMA9 SMA seeds.
# S12-D07,D08,D09,D10,D15 -> core strict execution; D11,D14 -> core/metrics/cost.
# S12-D12 -> expansion signal_day + strict complete buckets, gap suppression/reset.
from collections import deque
from engine.api import Intent
from .common import V2,Smooth,cross

class MACDZero(V2):
    timeframes=('15min',)
    def reset(self):
        self.e12=Smooth(12,2/13);self.e26=Smooth(26,2/27);self.sig=Smooth(9,2/10);self.e200=Smooth(200,2/201)
        self.pm=self.ps=None;self.recent=deque(maxlen=5);self.support=self.resistance=None
        self.active_long=self.active_short=None;self.used=set();self.ordered_level=None
    def on_close(self,ctx):
        b=self.begin(ctx);e12=self.e12.add(b.close);e26=self.e26.add(b.close);ema=self.e200.add(b.close)
        macd=None if e12 is None or e26 is None else e12-e26
        signal=self.sig.add(macd);direction=cross(macd,signal,self.pm,self.ps);self.pm=macd;self.ps=signal
        self.recent.append(b)
        if len(self.recent)==5:
            bars=list(self.recent);m=bars[2]
            if all(m.low<x.low for j,x in enumerate(bars) if j!=2):self.support=(m.close_time,m.low)
            if all(m.high>x.high for j,x in enumerate(bars) if j!=2):self.resistance=(m.close_time,m.high)
        if ctx.discontinuity:self.active_long=self.active_short=None
        if ema is not None:
            if self.active_long and (b.close<self.active_long[1] or b.close<=ema):self.active_long=None
            if self.active_short and (b.close>self.active_short[1] or b.close>=ema):self.active_short=None
            if self.support and self.support[0] not in self.used and b.low<=self.support[1]<=b.close and b.close>ema:
                self.active_long=self.support
            if self.resistance and self.resistance[0] not in self.used and b.high>=self.resistance[1]>=b.close and b.close<ema:
                self.active_short=self.resistance
        # Shared rule D10: indicators/confirmed levels can evolve while holding,
        # but a fresh entry setup must not be cached during that holding.
        if ctx.position is not None:self.active_long=self.active_short=None
        long=bool(ema is not None and signal is not None and direction==1 and macd<0 and signal<0 and b.close>ema and
            (self.variant=='altB' or self.active_long is not None))
        short=bool(ema is not None and signal is not None and direction==-1 and macd>0 and signal>0 and b.close<ema and
            (self.variant=='altB' or self.active_short is not None))
        self.log(ctx,close=b.close,macd=macd,signal=signal,ema200=ema,cross=direction,
            support=None if self.support is None else self.support[1],resistance=None if self.resistance is None else self.resistance[1],
            active_long=None if self.active_long is None else self.active_long[1],
            active_short=None if self.active_short is None else self.active_short[1],long=long,short=short)
        if ctx.position is not None or not ctx.allow_entry:return None
        if long==short:return None
        d=1 if long else -1
        level=self.active_long if long else self.active_short
        self.ordered_level=level
        q=.00001 if self.symbol in ('EURUSD','EURGBP') else .001 if 'JPY' in self.symbol else .01
        return Intent(d,stop=ema-d*(0 if self.variant=='altA' else q),rr=1.5)

    def on_entry(self,when):
        if self.ordered_level:self.used.add(self.ordered_level[0])
        self.active_long=self.active_short=None

def create(**kwargs):return MACDZero(**kwargs)
