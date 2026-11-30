# Complete rule crosswalk, v2/08 section 4:
# S08-R1,V3,D01,D13 -> reset EMA100 SMA seed, on_close HA_C input;
#   altA switches only EMA input to real C, side filter still uses HA_C.
# S08-R2,D05 -> HA_C strictly versus EMA, equality rejects; no invented chop filter.
# S08-R3,D03 -> same-color pullback run with >=2 flat-side bars, dirty same-color
#   ignored; opposite non-doji starts a new run; doji may have either color.
# S08-R4,D02 -> is_doji, range strictly greater than prior1 OR prior2;
#   no actual volume input; long wicks >=body and >0, body<=10% (altB20%).
# S08-R5,V2,V5,D07 -> close confirms, core next REAL minute O; never HA fill.
# S08-R6,D04 -> fixed signal HA_L-q / HA_H+q; altD zero q only.
# S08-R7,V6 -> fixed planned endpoint P=HA_H/HA_L, TP=2P-SL, not E-based1R.
# S08-R8,D11 -> finish_b author_position_simulation_* Q=1000/abs(real E-SL);
#   all frozen verdict columns remain fixed nominal 1, no compounding.
# S08-V1 -> frozen plan/factory NAS CFD proxy for MNQ M1, not original contract.
# S08-V4,D06,D15 -> NY10:00<=real entry<12:00, DST conversion; no timed flat;
#   altC removes only window; S08 not in weekday-only S10/13/14/15 list.
# S08-D08,D09 -> core REAL OHLC SL-first, gap SL O / TP target; invalid E rejects.
# S08-D10 -> flat-only; no setting accumulated while holding; actual on_entry
#   consumes run; rejected order retains pullback for a fresh qualifying doji.
# S08-D12 -> expansion/core quality E1/E2/E5, complete buckets/discontinuity/reset;
#   all available quotes feed HA/EMA, window only limits new orders.
# S08-D14 -> core costs/reprice and metrics; fixed nominal, separate author PnL.
from collections import deque
from math import isclose
from engine.api import Intent
from engine.bars import NY
from .common import V2,Smooth
from .indicators_b import HeikinAshi

def is_doji(h,fraction=.1):
    span=h.high-h.low;body=abs(h.close-h.open)
    upper=h.high-max(h.open,h.close);lower=min(h.open,h.close)-h.low
    return span>0 and body<=fraction*span and upper>=body and lower>=body and upper>0 and lower>0

class HAEMA100(V2):
    timeframes=('1min',)
    entry_session=dict(start='10:00',end='12:00',zone=NY,weekdays=False)
    def reset(self):
        self.ha=HeikinAshi();self.ema=Smooth(100,2/101);self.ranges=deque(maxlen=2)
        self.clear_setup()
        self.entry_session=None if self.variant=='altC' else dict(start='10:00',end='12:00',zone=NY,weekdays=False)
    def clear_setup(self):self.pull_color=0;self.clean_count=0
    def on_entry(self,when):self.clear_setup()
    def on_close(self,ctx):
        b=self.begin(ctx);h=self.ha.add(b);ema=self.ema.add(b.close if self.variant=='altA' else h.close)
        span=h.high-h.low;doji=is_doji(h,.2 if self.variant=='altB' else .1)
        color=1 if h.close>h.open else -1 if h.close<h.open else 0
        local=ctx.now.tz_convert(NY);clock=local.hour*60+local.minute
        inside=self.variant=='altC' or 600<=clock<720
        after_end=self.variant!='altC' and clock>=720
        if ctx.discontinuity:self.clear_setup()
        trigger=0;stop=target=None
        larger=len(self.ranges)==2 and (span>self.ranges[-1] or span>self.ranges[-2])
        if ctx.position is not None or after_end:self.clear_setup()
        else:
            if doji:
                if self.clean_count>=2 and ema is not None and larger:
                    if self.pull_color==-1 and h.close>ema:trigger=1
                    elif self.pull_color==1 and h.close<ema:trigger=-1
                    if trigger:
                        q=.00001 if self.symbol in ('EURUSD','EURGBP') else .001 if 'JPY' in self.symbol else .01
                        if self.variant=='altD':q=0
                        stop=h.low-q if trigger==1 else h.high+q
                        plan=h.high if trigger==1 else h.low
                        target=2*plan-stop
            elif color:
                if color!=self.pull_color:self.pull_color=color;self.clean_count=0
                clean=isclose(h.high,max(h.open,h.close),rel_tol=1e-10,abs_tol=0) if color==-1 else isclose(h.low,min(h.open,h.close),rel_tol=1e-10,abs_tol=0)
                if clean:self.clean_count+=1
        self.ranges.append(span)
        if inside or ctx.position is not None or ema is None:
            self.log(ctx,ha_open=h.open,ha_high=h.high,ha_low=h.low,ha_close=h.close,ema100=ema,
                doji=doji,larger=larger,pull_color=self.pull_color,clean_count=self.clean_count,trigger=trigger,
                planned_stop=stop,planned_target=target,window=inside)
        if ctx.position is None and trigger and ctx.allow_entry and inside and stop>0 and target>0:
            return Intent(trigger,stop=stop,take_profit=target)

def create(**kwargs):return HAEMA100(**kwargs)
