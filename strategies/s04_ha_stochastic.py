# Complete rule crosswalk, v2/04 section 4:
# S04-R1,D02,D03 -> classify + on_close prior continuous strong HA run >=2.
# S04-R2 -> on_close opposite-color doji, two qualified reverse HA confirmations;
#   same-color weak/double-wick ignored, wrong color/new doji cancels.
# S04-R3,V1,D04 -> reset Stochastic14/1/3 REAL OHLC; doji K,D <20 / >80
#   locked in setup, never rechecked during confirmation; no K/D crossover.
# S04-D01,D83 -> frozen plan/factory NVDA M5 proxy; altA1m/B15m/E TSLA5m.
# S04-D05 -> reverse complete signal target0, no fixed SL/TP main;
#   altD only initial doji REAL L/H fixed stop, not synthetic HA L/H.
# S04-D06 -> no invented weak-momentum filter.
# S04-D07 -> core strict next bucket first real M1 O; entry_session RTH.
# S04-D08,D09 -> core real-price protection/gap/invalid E checks.
# S04-D10 -> flat-only entry; holding permits exit qualification only;
#   on_entry consumes actual fill, no reject consumption; core same-time block.
# S04-D11,D14 -> core.finish/reprice, metrics, fixed nominal and three costs.
# S04-D12,D81 -> expansion RTH/splits/known bad dates, E1/E2/E5 override;
#   discontinuity clears pending shape but indicators continue until long reset.
# S04-D13 -> indicators_b HeikinAshi first/recursive O and Stochastic SMA seeds.
# S04-D15 -> NY daily DST session; 16:00 cancels entry settings, no forced exit;
#   core sample-end/gap close on REAL C.
import math
from engine.api import Intent
from engine.bars import NY,session_mask
from .common import V2
from .indicators_b import HeikinAshi,Stochastic

def classify(h,fraction=.1):
    span=h.high-h.low;body=abs(h.close-h.open)
    color=1 if h.close>h.open else -1 if h.close<h.open else 0
    upper=h.high-max(h.open,h.close);lower=min(h.open,h.close)-h.low
    flat_low=math.isclose(h.low,min(h.open,h.close),rel_tol=1e-10,abs_tol=0)
    flat_high=math.isclose(h.high,max(h.open,h.close),rel_tol=1e-10,abs_tol=0)
    big=span>0 and body>=.5*span
    strong=color if big and ((color==1 and flat_low) or (color==-1 and flat_high)) else 0
    doji=span>0 and body<=fraction*span and upper>0 and lower>0
    confirm=strong if (strong==1 and upper>0) or (strong==-1 and lower>0) else 0
    return dict(color=color,strong=strong,doji=doji,confirm=confirm,span=span,body=body,upper=upper,lower=lower)

class HAStochastic(V2):
    timeframes=('5min',);day_mode='ny_session';decision_session_only=True
    entry_session=dict(start='09:30',end='16:00',zone=NY,weekdays=True)
    def reset(self):
        self.ha=HeikinAshi();self.stoch=Stochastic();self.run_color=0;self.run_count=0
        self.clear_setup()
    def clear_setup(self):self.setup=0;self.count=0;self.doji_stop=None
    def on_entry(self,when):self.clear_setup()
    def on_close(self,ctx):
        b=self.begin(ctx);h=self.ha.add(b);k,d=self.stoch.add(b)
        if ctx.discontinuity:self.clear_setup();self.run_color=0;self.run_count=0
        v=classify(h,.2 if self.variant=='altC' else .1);trigger=0;stop=None
        if v['doji']:
            self.clear_setup()
            desired=-self.run_color
            filtered=k is not None and d is not None and ((desired==1 and k<20 and d<20) or (desired==-1 and k>80 and d>80))
            if self.run_count>=2 and v['color']==desired and filtered:
                if ctx.position is None or ctx.position.direction!=desired:
                    self.setup=desired;self.doji_stop=b.low if desired==1 else b.high
        elif self.setup:
            if v['color']!=self.setup:self.clear_setup()
            elif v['confirm']==self.setup:
                self.count+=1
                if self.count>=2:trigger=self.setup;stop=self.doji_stop
        if v['strong']:
            self.run_count=self.run_count+1 if self.run_color==v['strong'] else 1
            self.run_color=v['strong']
        else:self.run_color=0;self.run_count=0
        self.log(ctx,ha_open=h.open,ha_high=h.high,ha_low=h.low,ha_close=h.close,k=k,d=d,
            doji=v['doji'],strong=v['strong'],qualification=self.setup,confirmations=self.count,trigger=trigger,doji_real_stop=stop)
        local=ctx.now.tz_convert(NY);clock=local.hour*60+local.minute
        inside=local.weekday()<5 and 570<=clock<960
        if not inside:self.clear_setup();self.run_color=0;self.run_count=0
        if ctx.position is not None:
            if trigger==-ctx.position.direction:
                self.clear_setup();return Intent(0,reason='ha_reverse')
            if self.setup==ctx.position.direction:self.clear_setup()
            return None
        if trigger and ctx.allow_entry and inside:return Intent(trigger,stop=stop if self.variant=='altD' else None)

def create(**kwargs):return HAStochastic(**kwargs)
