# S14-R1,V2 -> on_close: exact complete NY[09:30,09:35) range.
# S14-R2 -> on_close: first strict outside M1 close, immutable b0.
# S14-R3,V3 -> on_close: consecutive a,b0,c direct FVG; Intent rr=2.
# S14-R4,D03,D04 -> on_close: failed direct, boundary retest then new FVG;
#   strict positive gap partially outside; opposite close cancels setup.
# S14-R5,D05 -> on_close: original b0 extreme, zero buffer, no size filter.
# S14-R6 -> on_close: strict >0 FVG without extra threshold.
# S14-V1,D01 -> batch.factory/timeframes: NAS CFD proxy, M5/M1.
# S14-D02 -> entry_session/on_entry:16:00 (altA11:00),1 fill/day (altB unlimited).
# S14-D06 -> core.run strict next-minute O, expires_at cancels cutoff orders.
# S14-D07 -> core.run protect: actual E 2R, entry minute SL priority.
# S14-D08 -> core.run enter/protect: invalid risk rejects, adverse SL gap.
# S14-D09 -> on_close flat guard/on_entry consumption; core single/no same-time reverse.
# S14-D10 -> core.finish/reprice, metrics.score_tables fixed nominal returns.
# S14-D11 -> complete range, begin/reset; expansion E1/E2/E5, core complete buckets.
# S14-D12 -> no indicators; range completion is minimal warmup.
# S14-D13 -> core.BASE_COST_BPS/reprice, batch three cost tiers.
# S14-D14 -> NY zone entry_session weekdays; cutoff not liquidation; core end/gap.
# S14-D81 -> expansion.prepare_new/exclude_dates/adjust_splits/stock_quality.
import pandas as pd
from engine.api import Intent
from engine.bars import NY
from .common import V2

class OpeningGap(V2):
    timeframes=('1min','5min')
    decision_session_only=True
    entry_session=dict(start='09:30',end='16:00',zone=NY,weekdays=True)
    def __init__(self,**kwargs):
        super().__init__(**kwargs)
        self.entry_session=dict(self.entry_session,end='11:00' if self.variant=='altA' else '16:00')
    def reset(self):
        self.day=None;self.upper=self.lower=None;self.entries=0;self.last_entry=None
        self.clear_setup()
    def clear_setup(self):
        self.qual=0;self.b0=None;self.retest=None;self.direct_gap=False
    def on_entry(self,when):
        if when!=self.last_entry:self.entries+=1;self.last_entry=when
        self.clear_setup()
    def on_close(self,ctx):
        b=self.begin(ctx);local=b.open_time.tz_convert(NY);day=local.date()
        if day!=self.day:
            self.day=day;self.upper=self.lower=None;self.entries=0;self.clear_setup()
        if self.upper is None:
            for r in reversed(ctx.history['5min'][-2:]):
                t=r.open_time.tz_convert(NY)
                if t.date()==day and t.hour==9 and t.minute==30 and r.complete_coverage:
                    self.upper=r.high;self.lower=r.low;break
        if ctx.discontinuity:self.clear_setup()
        end=pd.Timestamp(str(day)+' '+self.entry_session['end'],tz=NY)
        available=local.weekday()<5 and local.hour*60+local.minute>=575 and ctx.now<end
        if not available or ctx.position is not None:
            self.clear_setup()
            self.log(ctx,trigger=0,reason='holding_or_window',entries=self.entries)
            return
        direction=0;stop=None;path='';consecutive=False;gap=False
        if self.upper is not None:
            if (self.qual==1 and b.close<=self.lower) or (self.qual==-1 and b.close>=self.upper):self.clear_setup()
            if not self.qual:
                d=1 if b.close>self.upper else -1 if b.close<self.lower else 0
                if d:self.qual=d;self.b0=b
            elif b.open_time>self.b0.open_time:
                d=self.qual;level=self.upper if d==1 else self.lower
                h=ctx.history['1min']
                if len(h)>=3:
                    a,m,c=h[-3:]
                    consecutive=a.close_time==m.open_time and m.close_time==c.open_time
                    gap=(a.high<c.low and c.close>self.upper and c.low>self.upper) if d==1 else (a.low>c.high and c.close<self.lower and c.high<self.lower)
                    direct=m.open_time==self.b0.open_time
                    if direct:self.direct_gap=consecutive and gap
                    later=not self.direct_gap and self.retest is not None and b.open_time>self.retest
                    if consecutive and gap and (direct or later):
                        direction=d;stop=self.b0.low if d==1 else self.b0.high
                        path='direct' if direct else 'retest'
                # A retest is strictly after b0. It cannot authorize an earlier/same c.
                if self.retest is None and b.low<=level<=b.high:self.retest=b.open_time
        self.log(ctx,upper=self.upper,lower=self.lower,qualification=self.qual,
            b0=None if self.b0 is None else self.b0.open_time,retest=self.retest,
            entries=self.entries,trigger=direction,stop=stop,path=path,gap=gap,consecutive=consecutive)
        if ctx.allow_entry and direction and (self.entries==0 or self.variant=='altB'):
            return Intent(direction,stop=stop,rr=2,expires_at=end)

def create(**kwargs):return OpeningGap(**kwargs)
