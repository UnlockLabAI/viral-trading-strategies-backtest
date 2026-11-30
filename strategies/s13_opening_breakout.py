# Explicit rule crosswalk: rule ID -> implementing function(s).
# | rule | code |
# | S13-R1 | OpeningBreakout.on_close: complete NY09:30 M15 high/low |
# | S13-R2 | OpeningBreakout.on_close: newly completed M5 qualification |
# | S13-R3 | OpeningBreakout.on_close: breakout model only, no retest/reversal model |
# | S13-R4 | OpeningBreakout.on_close: M1 FVG, middle extreme stop, rr2 |
# | S13-R5 | OpeningBreakout.on_close: requires FVG, no subjective strength threshold |
# | S13-R6 | OpeningBreakout.entry_session/on_close: NY11:30 new-entry cutoff |
# | S13-V1 | engine.batch.factory; OpeningBreakout.timeframes: TSLA M5 layer |
# | S13-V2 | engine.batch.factory; OpeningBreakout.timeframes: TSLA M1 layer |
# | S13-V3 | engine.batch.factory; OpeningBreakout.timeframes: NVDA M15 layer |
# | S13-V4 | engine.batch.factory; OpeningBreakout.timeframes: NVDA M1 layer |
# | S13-V5 | engine.batch.factory; OpeningBreakout.timeframes: QQQ M1 layer |
# | S13-D02 | OpeningBreakout.on_close: only breakout/FVG model |
# | S13-D03 | OpeningBreakout.on_close: FVG linkage; altA middle-outside relaxation |
# | S13-D04 | OpeningBreakout.on_close/on_entry: qualification cancel and actual-fill daily count |
# | S13-D05 | OpeningBreakout.on_close expires_at and entry_session; no forced cutoff exit |
# | S13-D06 | engine.core.run strict next-bucket scheduling |
# | S13-D07 | engine.core.run protect/finish |
# | S13-D08 | engine.core.run enter/protect |
# | S13-D09 | on_close flat check; engine.core.run single position/on_entry |
# | S13-D10 | engine.core.finish/reprice; engine.metrics.score_tables |
# | S13-D11 | engine.expansion.prepare_minutes; engine.core.run complete bars/gap reset |
# | S13-D12 | reset/on_close; strategies.common.Smooth/ATR |
# | S13-D13 | engine.core.BASE_COST_BPS/reprice; engine.batch.run_row |
# | S13-D14 | engine.bars.session_mask; engine.core.run deadline/end_data |
# | S13-D81 | engine.expansion.prepare_new/exclude_dates/adjust_splits; engine.core gap reset |
# Rule map (v2/specs/13):
# S13-R1,V3 -> on_close first complete NY09:30 M15 range.
# S13-R2,V1 -> latest NEW completed M5 outside range, qualification time.
# S13-R3,R4,R5,D02,D03,V2,V4,V5 -> consecutive M1 FVG, middle color/outside,
# third close after M5; middle low/high stop, rr=2. altA only middle-outside relaxed.
# S13-R6,D05 -> NY09:30-11:30 session and expires_at, no deadline liquidation.
# S13-D04 -> invalidate at M1 close touching near boundary; main 1 executed trade/day,
# altB unlimited but single position, new M5 after each signal.
# S13-D06,D07,D08,D09,D14 -> core strict next-minute/protect/session/single position.
# S13-D10,D13 -> core/metrics/cost; D11,D12 -> complete bars/quality/reset.
# S13-D81 -> expansion stock filtering/split adjustment, reset if event day incomplete.
import pandas as pd
from engine.api import Intent
from engine.bars import NY
from .common import V2

class OpeningBreakout(V2):
    timeframes=('1min','5min','15min')
    decision_session_only=True
    entry_session=dict(start='09:30',end='11:30',zone=NY,weekdays=True)
    def reset(self):
        if not hasattr(self,'correction_counts'):
            self.correction_counts={'C1':0,'C6':0};self.correction_impacts={'C1':0,'C6':0}
        self.qualification_rejected=False
        self.day=None;self.upper=self.lower=None;self.qual=0;self.qual_time=None
        self.last5=None;self.entries=0;self.last_entry=None;self.used_through=None
    def on_close(self,ctx):
        b=self.begin(ctx);local=b.open_time.tz_convert(NY);day=local.date();clock=local.hour*60+local.minute
        if self.day!=day:
            self.qualification_rejected=False
            self.day=day;self.upper=self.lower=None;self.qual=0;self.qual_time=None
            self.last5=None;self.entries=0;self.used_through=None
        if ctx.position and ctx.position.entry_time!=self.last_entry:
            if ctx.position.entry_time.tz_convert(NY).date()==day:self.entries+=1
            self.last_entry=ctx.position.entry_time
        # A trade can finish in its first minute, before on_close sees a position.
        # Core on_entry callback increments executed-entry count, including such trades.
        for r in reversed(ctx.history['15min'][-2:]):
            start=r.open_time.tz_convert(NY)
            if start.date()==day and start.hour==9 and start.minute==30 and r.complete_coverage:
                self.upper=r.high;self.lower=r.low;break
        if ctx.discontinuity:self.qual=0;self.qual_time=None;self.qualification_rejected=False
        h5=ctx.history['5min']
        if h5 and h5[-1].close_time!=self.last5:
            r=h5[-1];self.last5=r.close_time
            if self.upper is not None and r.open_time.tz_convert(NY).date()==day and r.open_time.tz_convert(NY).time()>=pd.Timestamp('09:45').time():
                if self.used_through is None or r.close_time>self.used_through:
                    d5=1 if r.close>self.upper else -1 if r.close<self.lower else 0
                    if d5 and self.qual==d5:
                        # C1: an unconsumed qualification retains its first close.
                        self.correction_counts['C1']+=1
                    elif d5:self.qual=d5;self.qual_time=r.close_time
        if self.upper is not None:
            if self.qual==1 and b.close<=self.upper:self.qual=0;self.qualification_rejected=False
            if self.qual==-1 and b.close>=self.lower:self.qual=0;self.qualification_rejected=False
        if ctx.position is not None:
            self.qual=0;self.qual_time=None;self.used_through=ctx.now
        direction=0;stop=None;fvg=False;middle_out=False;consecutive=False
        bars=ctx.history['1min']
        if len(bars)>=3 and self.upper is not None:
            a,m,c=bars[-3:]
            consecutive=a.close_time==m.open_time and m.close_time==c.open_time
            if self.qual==1:
                fvg=a.high<c.low and m.close>m.open and c.close>self.upper
                middle_out=m.close>self.upper;stop=m.low
            elif self.qual==-1:
                fvg=a.low>c.high and m.close<m.open and c.close<self.lower
                middle_out=m.close<self.lower;stop=m.high
            if consecutive and fvg and (middle_out or self.variant=='altA') and self.qual_time is not None and ctx.now>self.qual_time:
                direction=self.qual
        available=clock>=585 and ctx.now.tz_convert(NY).hour*60+ctx.now.tz_convert(NY).minute<690
        one_ok=self.entries==0 or self.variant=='altB'
        self.log(ctx,close=b.close,upper=self.upper,lower=self.lower,qualification=self.qual,
            qualification_time=self.qual_time,fvg=fvg,middle_out=middle_out,consecutive=consecutive,
            entries=self.entries,window=available,one_ok=one_ok,trigger=direction,stop=stop)
        if ctx.position is None and ctx.allow_entry and available and one_ok and direction:
            self.pending_c1=ctx.now==self.last5 and self.qual_time!=self.last5
            self.pending_c6=getattr(self,'qualification_rejected',False)
            deadline=pd.Timestamp(day,tz=NY)+pd.Timedelta(hours=11,minutes=30)
            return Intent(direction,stop=stop,rr=2,expires_at=deadline)
    def on_entry(self,when):
        # C6: only an actual fill consumes eligibility (reject leaves it intact).
        self.correction_impacts['C1']+=int(getattr(self,'pending_c1',False))
        self.correction_impacts['C6']+=int(getattr(self,'pending_c6',False))
        self.qual=0;self.qual_time=None;self.used_through=when
        self.qualification_rejected=False
        if when!=self.last_entry:
            self.entries+=1;self.last_entry=when

def create(**kwargs):return OpeningBreakout(**kwargs)
