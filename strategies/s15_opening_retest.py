# S15-R1,V1 -> on_close: complete fixed NY09:30..09:34 range; first strict M1 external close.
# S15-R2,R3,D01 -> on_close normal path: later boundary touch, strict color/external C.
# S15-R4,D02 -> on_close: signal extreme stop with zero buffer, actual-E 2R.
# S15-R5 -> variant altA: only replace stop by immutable initial breakout extreme.
# S15-R6,D04 -> on_close: immediate-next-bar return inside switches to two consecutive
#   external closes; second completed close signals without color or another retest.
# S15-R7,D05 -> entry_session/expires_at/on_entry:11:00 new-entry cutoff,1 actual fill/day;
#   no time liquidation, SPY underlying only, no option/ES multiplier.
# S15-D03 -> altB signal-time observed RTH high/low; core S15_MIN_TARGET_R checks
#   reward>=2*actual-fill risk. Only this target choice differs from main.
# S15-D06 -> core.run strict next-minute O, no missing-minute chase.
# S15-D07 -> core.run protect: entry-minute protection, same-minute SL first.
# S15-D08 -> core.run enter/protect: actual quote validity, adverse SL gap/target-only TP.
# S15-D09 -> on_close flat/holding guard; on_entry actual consumption; core single/no reversal.
# S15-D10 -> core.finish/reprice/metrics fixed nominal accounting.
# S15-D11 -> reset/begin, complete range; expansion E1/E2/E5; core gap/reset/complete bars.
# S15-D12 -> no indicators; minimum warmup is complete opening range.
# S15-D13 -> core.BASE_COST_BPS/reprice/batch three tiers.
# S15-D14 -> NY daily timezone, weekday entry_session; core gap/end_data; cutoff not liquidation.
# S15-D81 -> expansion.prepare_new/exclude_dates/adjust_splits/stock_quality.
import pandas as pd
from engine.api import Intent
from engine.bars import NY
from .common import V2

class OpeningRetest(V2):
    timeframes=('1min','5min')
    decision_session_only=True
    entry_session=dict(start='09:30',end='11:00',zone=NY,weekdays=True)
    def __init__(self,**kwargs):
        super().__init__(**kwargs)
        self.minimum_target_rr=2 if self.variant=='altB' else None
    def reset(self):
        self.day=None;self.upper=self.lower=None;self.high_day=self.low_day=None
        self.entries=0;self.last_entry=None;self.end=None;self.clear_setup()
    def clear_setup(self):
        self.qual=0;self.b0=None;self.reconfirm=False;self.consecutive=0
    def on_entry(self,when):
        if self.last_entry!=when:self.entries+=1;self.last_entry=when
        self.clear_setup()
    def on_close(self,ctx):
        b=self.begin(ctx);local=b.open_time.tz_convert(NY);day=local.date()
        if day!=self.day:
            self.day=day;self.upper=self.lower=None;self.high_day=self.low_day=None
            self.entries=0;self.clear_setup();self.end=pd.Timestamp(str(day)+' 11:00',tz=NY)
        self.high_day=b.high if self.high_day is None else max(self.high_day,b.high)
        self.low_day=b.low if self.low_day is None else min(self.low_day,b.low)
        if self.upper is None:
            for r in reversed(ctx.history['5min'][-2:]):
                t=r.open_time.tz_convert(NY)
                if t.date()==day and t.hour==9 and t.minute==30 and r.complete_coverage:
                    self.upper=r.high;self.lower=r.low;break
        if ctx.discontinuity:self.clear_setup()
        available=local.weekday()<5 and local.hour*60+local.minute>=575 and ctx.now<self.end
        if not available or ctx.position is not None or self.entries:
            self.clear_setup();self.log(ctx,trigger=0,entries=self.entries,reason='holding_count_or_window');return
        direction=0;stop=None;path='';touch=False
        if self.upper is not None:
            if (self.qual==1 and b.close<=self.lower) or (self.qual==-1 and b.close>=self.upper):self.clear_setup()
            if not self.qual:
                d=1 if b.close>self.upper else -1 if b.close<self.lower else 0
                if d:self.qual=d;self.b0=b
            elif b.open_time>self.b0.open_time:
                d=self.qual;level=self.upper if d==1 else self.lower
                outside=d*(b.close-level)>0
                if not self.reconfirm and b.open_time==self.b0.close_time and not outside:
                    self.reconfirm=True;self.consecutive=0
                if self.reconfirm:
                    self.consecutive=self.consecutive+1 if outside else 0
                    if self.consecutive>=2:direction=d;path='two_close_reconfirm'
                else:
                    touch=b.low<=level<=b.high
                    if touch and outside and d*(b.close-b.open)>0:direction=d;path='normal_retest'
                if direction:
                    ref=self.b0 if self.variant=='altA' else b
                    stop=ref.low if d==1 else ref.high
        target=(self.high_day if direction==1 else self.low_day) if direction else None
        self.log(ctx,upper=self.upper,lower=self.lower,qualification=self.qual,
            b0=None if self.b0 is None else self.b0.open_time,reconfirm=self.reconfirm,
            consecutive=self.consecutive,touch=touch,path=path,trigger=direction,stop=stop,
            known_high=self.high_day,known_low=self.low_day,entries=self.entries)
        if ctx.allow_entry and direction:
            if self.variant=='altB':return Intent(direction,stop=stop,take_profit=target,expires_at=self.end)
            return Intent(direction,stop=stop,rr=2,expires_at=self.end)

def create(**kwargs):return OpeningRetest(**kwargs)
