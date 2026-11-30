# S11-R1,S11-V1,S11-V2,S11-V4,S11-V5,S11-D01,S11-D83 ->
# anchor_hour/build_frames/bounds + anchored_c: exact elapsed240, fold0, market anchors.
# S11-R2,S11-D02 -> on_close: strict outside/inside, switch when across opposite
# boundary; move extreme contains breakout through confirmation bar inclusive.
# S11-R3,S11-V7,S11-D03 -> on_close: move extreme SL, E-relative fixed2R;
# altA only substitutes corresponding H4 boundary.
# S11-R4 -> on_entry/on_exit: unlimited new complete patterns, no cached holding setup.
# S11-R5 -> on_close: subjective key-level exception intentionally omitted per D03.
# S11-V3,S11-V6 -> timeframes/build_frames: M5 entries, true-price OHLC.
# S11-D04 -> expires_at; altB exit_at only, main holds fixed SL/TP across midnight.
# S11-D05 -> core strict next primary open, missing O cancels; no lookahead.
# S11-D06,S11-D07 -> core protect/enter/finish: same-minute SL first, gaps/invalid risk.
# S11-D08 -> on_entry consumes only actual fill, on_exit clears at actual exit;
# holding on_close clears setup; core prevents same-time reversal.
# S11-D09,S11-D12 -> core.reprice/metrics/batch: fixed nominal, fixed three costs.
# S11-D10 -> complete anchored H4 and M5; discontinuity clears setup; E2 day gate.
# S11-D11 -> no indicators and no arbitrary warmup; needs full H4 first.
# S11-D13 -> independent calendar/DST conversion, expires_at, sample-end core cleanup.
import pandas as pd
import numpy as np
from engine.api import Intent
from engine.anchored_c import first_four_ranges,first_four_bounds
from engine.bars import NY,resample
from .common import V2

class FirstFour(V2):
    timeframes=('5min','4h')
    def __init__(self,variant='main',timeframe=None,symbol='BTC'):
        self.anchor_hour=0 if symbol=='BTC' else 1
        if variant=='altC' and symbol in ('EURUSD','XAU'):self.anchor_hour=0
        if variant=='altD' and symbol in ('EURUSD','XAU'):self.anchor_hour=17
        if variant=='altE' and symbol=='BTC':self.anchor_hour=1
        self.bounds_cache={}
        super().__init__(variant,None,symbol)
    def reset(self):
        self.day=None;self.stage=0;self.extreme=None;self.confirmed_stop=None;self.last_exit=None
    def build_frames(self,f):
        return {'5min':resample(f,'5min','utc0'),'4h':first_four_ranges(f,self.anchor_hour)}
    def entry_mask(self,t):
        wall=t.tz_convert(NY).tz_localize(None)
        ds=(wall-pd.Timedelta(hours=17)).normalize() if self.anchor_hour==17 else wall.normalize()
        unique,codes=np.unique(ds.to_numpy(),return_inverse=True)
        bounds=[first_four_bounds(d,self.anchor_hour) for d in unique]
        ready=np.array([b.value for a,b,c in bounds]);end=np.array([c.value for a,b,c in bounds])
        ns=t.as_unit('ns').asi8
        return (ns>=ready[codes])&(ns<end[codes])
    def bounds(self,when):
        wall=when.tz_convert(NY).tz_localize(None)
        day=(wall-pd.Timedelta(hours=17)).date() if self.anchor_hour==17 else wall.date()
        if day not in self.bounds_cache:self.bounds_cache[day]=first_four_bounds(pd.Timestamp(day),self.anchor_hour)
        return day,self.bounds_cache[day]
    def on_close(self,ctx):
        b=self.begin(ctx);day,(a,ready,cutoff)=self.bounds(b.open_time)
        if self.day!=day:self.day=day;self.stage=0;self.extreme=None;self.confirmed_stop=None
        if ctx.discontinuity:self.stage=0;self.extreme=None;self.confirmed_stop=None
        ranges=ctx.history['4h'];r=ranges[-1] if ranges else None
        valid=r is not None and r.open_time==a and r.complete_coverage
        inside_window=valid and b.open_time>=ready and ctx.now<cutoff
        if ctx.position:
            self.stage=0;self.extreme=None;self.confirmed_stop=None
            self.log(ctx,upper=None if r is None else r.high,lower=None if r is None else r.low,stage=0,trigger=0,window=inside_window)
            return None
        direction=0;stop=None
        if inside_window:
            u,l=r.high,r.low
            if b.close>u:
                self.extreme=max(self.extreme,b.high) if self.stage==1 and self.confirmed_stop is None else b.high
                self.stage=1;self.confirmed_stop=None
            elif b.close<l:
                self.extreme=min(self.extreme,b.low) if self.stage==-1 and self.confirmed_stop is None else b.low
                self.stage=-1;self.confirmed_stop=None
            elif self.stage:
                if self.confirmed_stop is None:self.extreme=max(self.extreme,b.high) if self.stage==1 else min(self.extreme,b.low)
                if l<b.close<u:
                    direction=-self.stage
                    if self.confirmed_stop is None:self.confirmed_stop=(u if direction==-1 else l) if self.variant=='altA' else self.extreme
                    stop=self.confirmed_stop
        else:self.stage=0;self.extreme=None;self.confirmed_stop=None
        self.log(ctx,upper=None if not valid else r.high,lower=None if not valid else r.low,
            stage=self.stage,extreme=self.extreme,trigger=direction,stop=stop,window=inside_window)
        if direction and ctx.allow_entry:
            return Intent(direction,stop=stop,rr=2,expires_at=cutoff,exit_at=cutoff if self.variant=='altB' else None)
    def on_entry(self,when):self.stage=0;self.extreme=None;self.confirmed_stop=None
    def on_exit(self,trade):
        self.stage=0;self.extreme=None;self.confirmed_stop=None;self.last_exit=trade['exit_time']

