# Complete rule crosswalk, v2/05 section4:
# S05-R1,V1,D12 -> reset EMA50 real C, common.Smooth shortest SMA seed;
#   chart periods, never an extra daily layer for the spoken "50-day".
# S05-R2,R7,D03 -> on_close cross with valid previous EMA, then consecutive
#   opposite real bodies; freeze B from a..p-1, signal strictly beyond B on a
#   later completed bar after the second pullback. Symmetric shorts.
# S05-R3,V2,D02 -> HH22-3ATR22 / LL22+3ATR22 signal fixed stop; script name
#   is evidence only, not a claim about pipCharlie internals. altC tightens only.
# S05-R4 -> Intent(rr=2), core sets TP from actual REAL E / sampled P fill.
# S05-R5,D05 -> after crossing bar, any waiting L<current EMA (short H>EMA)
#   invalidates before breakout; no extra duration spent below/above EMA.
# S05-R6,D04 -> signal H-L >=3*prior20 SMA rejects; current excluded; altB4.
# S05-V3,D01 -> frozen AUDJPY H4 synthetic row, UTC01 grid; altA H1 UTC00.
# S05-D06 -> core strict next strategy bucket first minute; AUDJPY sampled P+1m.
# S05-D07,D08 -> core real/sampled protection, same-minute SL-first, invalid E.
# S05-D09 -> flat-only, holding clears entry setting; on_entry consumes only
#   actual fill, rejected attempt can wait for a later complete breakout bar.
# S05-D10,D13 -> core.finish/reprice, fixed nominal and costs2bp synthetic.
# S05-D11 -> bars.resample 4h_utc01 NEW isolated branch, core complete bars,
#   discontinuity clears setup; long reset restarts EMA/ATR; E1/E2/E5 overrides.
# S05-D14 -> all valid quotes, no new-entry window; core end/gap administrative C.
# S05-D82 -> existing cache checked against AUDUSD*USDJPY close inner join;
#   core sampled execution at following minute P, timestamp minute end.
from collections import deque
from engine.api import Intent
from .common import V2,Smooth,ATR,cross

class EMAPullback(V2):
    timeframes=('4h_utc01',)
    def reset(self):
        self.ema=Smooth(50,2/51);self.atr=ATR(22)
        self.highs=deque(maxlen=22);self.lows=deque(maxlen=22);self.ranges=deque(maxlen=20)
        self.previous_close=self.previous_ema=None;self.long_stop=self.short_stop=None
        self.clear_setup()
    def clear_setup(self):
        self.direction=0;self.phase='trend';self.count=0;self.running_extreme=None
        self.candidate_level=self.break_level=None
    def on_entry(self,when):self.clear_setup()
    def on_close(self,ctx):
        b=self.begin(ctx);ema=self.ema.add(b.close);atr=self.atr.add(b)
        self.highs.append(b.high);self.lows.append(b.low)
        self.long_stop=max(self.highs)-3*atr if len(self.highs)==22 and atr is not None else None
        self.short_stop=min(self.lows)+3*atr if len(self.lows)==22 and atr is not None else None
        prior_range=sum(self.ranges)/20 if len(self.ranges)==20 else None
        span=b.high-b.low;self.ranges.append(span)
        crossed=cross(b.close,ema,self.previous_close,self.previous_ema)
        self.previous_close=b.close;self.previous_ema=ema
        if ctx.discontinuity:self.clear_setup()
        ready=ema is not None and self.long_stop is not None and self.short_stop is not None and prior_range is not None
        q=None;trigger=0
        if ctx.position is not None:
            self.clear_setup();p=ctx.position
            proposed=self.long_stop if p.direction==1 else self.short_stop
            if self.variant=='altC' and proposed is not None and proposed>0 and p.direction*(proposed-p.stop)>0:q=Intent(stop=proposed)
        elif ready:
            if crossed:
                self.clear_setup();self.direction=crossed
                self.running_extreme=b.high if crossed==1 else b.low
            elif self.direction:
                d=self.direction
                if (b.low<ema if d==1 else b.high>ema):self.clear_setup()
                else:
                    if self.phase=='ready':
                        if d*(b.close-self.break_level)>0:
                            if span>=(4 if self.variant=='altB' else 3)*prior_range:self.clear_setup()
                            else:
                                stop=self.long_stop if d==1 else self.short_stop
                                if stop>0:
                                    trigger=d
                                    if ctx.allow_entry:q=Intent(d,stop=stop,rr=2)
                    elif d*(b.close-b.open)<0:
                        if self.count==0:
                            self.candidate_level=self.running_extreme;self.count=1;self.phase='pulling'
                        else:
                            self.count+=1
                            if self.count>=2:self.break_level=self.candidate_level;self.phase='ready'
                    else:self.count=0;self.candidate_level=None;self.phase='trend'
                    if self.direction:
                        self.running_extreme=max(self.running_extreme,b.high) if d==1 else min(self.running_extreme,b.low)
        self.log(ctx,close=b.close,ema50=ema,atr22=atr,long_stop=self.long_stop,short_stop=self.short_stop,
            crossed=crossed,qualification=self.direction,phase=self.phase,pullback_count=self.count,
            break_level=self.break_level,prior_range20=prior_range,span=span,trigger=trigger)
        return q

def create(**kwargs):return EMAPullback(**kwargs)
