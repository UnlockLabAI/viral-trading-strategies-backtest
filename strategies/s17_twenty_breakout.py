# S17 rule crosswalk (v2b/specs/17; every rule-table identifier):
# R01,V04 -> reset/on_close: Close SMA200 inclusive of completed signal bar.
# R02,V01,D06 -> on_close: previous 20 H/L excludes signal, strict boolean edge.
# R03,V02 -> reset/on_close: SMA20(TR), first TR=H-L, not Wilder RMA.
# R04,V03 -> reset/on_close: SMA20(ATR20), always recorded, atrma only reads it.
# R05,V05,D02,D03 -> on_close: fixed 2*ATR, E anchor or closeanchor C anchor.
# R06,D04 -> ChannelIntent + core opt-in channel exit; prior 20 includes last
# completed bar for NEXT bucket, can rise or fall; strict < / >, SL priority.
# R07,D11 -> batch_c supplementary: separate <=2% example; nominal verdict.
# V06,D07 -> d55: UTC D1 + U55 only, D20 unchanged; no session cutoff.
# D01,D14 -> batch_c.plan_c/factory_c: BTC H1 main, authorized quote proxies.
# D05 -> on_close: long only; short variant symmetric, no MA-based exit.
# D08 -> core strict scheduling + exact_daily_entry opt-in, missing O cancels.
# D09 -> core protect/finish; initial SL from E, no TP; channel after SL.
# D10 -> on_close always advances booleans while holding; no cached intent.
# D12 -> build_frames/reset: complete H1/M1; E2 D1 >=1368; gap/reset flags.
# D13 -> core.BASE_COST_BPS/reprice + batch.run_row unchanged costs.
from collections import deque
import pandas as pd
from engine.api import Intent
from engine.channel import ChannelIntent
from engine.bars import resample
from .common import V2, Smooth

class TwentyBreakout(V2):
    timeframes=('1h',)
    exact_daily_entry=True
    def __init__(self,variant='main',timeframe=None,symbol='BTC'):
        if variant=='m1':timeframe='1min'
        if variant=='d55':timeframe='1D'
        self.upper_length=55 if variant=='d55' else 20
        super().__init__(variant,timeframe,symbol)
    def reset(self):
        self.ma=Smooth(200);self.atr=Smooth(20);self.atrma=Smooth(20)
        self.highs=deque(maxlen=self.upper_length);self.lows=deque(maxlen=20)
        self.prev_close=None;self.prev_long=None;self.prev_short=None
    def build_frames(self,f):
        tf=self.timeframes[0];p=resample(f,tf,'utc0')
        if tf=='1D':
            # E2 overrides pre-errata D12's 1440-minute day, not hourly buckets.
            p=p.loc[p.minute_count>=1368].reset_index(drop=True)
        return {tf:p}
    def on_close(self,ctx):
        b=self.begin(ctx)
        u=max(self.highs) if len(self.highs)==self.upper_length else None
        d=min(self.lows) if len(self.lows)==20 else None
        tr=b.high-b.low if self.prev_close is None else max(b.high-b.low,abs(b.high-self.prev_close),abs(b.low-self.prev_close))
        self.prev_close=b.close
        ma=self.ma.add(b.close);atr=self.atr.add(tr);am=self.atrma.add(atr)
        valid=ma is not None and u is not None and d is not None and atr is not None
        long=(b.close>u and b.close>ma) if valid else None
        short=(b.close<d and b.close<ma) if valid else None
        trigger=1 if long and self.prev_long is False else -1 if self.variant=='short' and short and self.prev_short is False else 0
        self.prev_long=long;self.prev_short=short
        self.highs.append(b.high);self.lows.append(b.low)
        # Main U/D20 for subsequent execution, not the excluded-current entry U.
        next_low=min(self.lows) if len(self.lows)==20 else None
        next_high=max(self.highs) if len(self.highs)==self.upper_length else None
        self.log(ctx,close=b.close,sma200=ma,upper=u,lower=d,atr=atr,atrma=am,trigger=trigger,
                 next_low=next_low,next_high=next_high)
        if ctx.position:
            direction=ctx.position.direction
            if self.variant=='exitclose':
                if (direction==1 and d is not None and b.close<d) or (direction==-1 and u is not None and b.close>u):
                    return Intent(0,reason='channel_close')
                return None
            return ChannelIntent(channel_exit=next_low if direction==1 else next_high)
        if not ctx.allow_entry or ctx.discontinuity or not trigger:return None
        a=am if self.variant=='atrma' else atr
        if a is None or a<=0:return None
        kw={'stop':b.close-trigger*2*a} if self.variant=='closeanchor' else {'stop_distance':2*a}
        if self.variant=='exitclose':return Intent(trigger,**kw)
        return ChannelIntent(trigger,channel_exit=next_low if trigger==1 else next_high,**kw)

def create(**kwargs):return TwentyBreakout(**kwargs)
