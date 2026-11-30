# S16-R01,V05,D12 -> on_close: twelve complete consecutive NY09:30..10:25 M5,
#   sixty real M1; range only available10:30, never updated by later bars.
# S16-R02 -> mid=(upper+lower)/2, fixed for the NY day.
# S16-R03,R04,D01,D02 -> signal_a: strict close-out excursion, first strict-inside
#   recovery consumes shape even if invalid; opposite outside close starts new side.
# S16-R05,R06,D03,D04 -> signal_b: IB O/C bias, post-IB arm then midpoint rejection;
#   every touch consumes arm, clean same-side M5 needed after touch/cross.
# S16-R04,R05,D05 -> A excursion extrema / B signal+previous extrema, +/-C*1e-6.
# S16-R07,V02,D08 -> completed M5 only, core strict next M5 start real M1 O.
# S16-R08,D07 -> entry_session10:30..15; separate decision_window includes IB;
#   core S16_CLOSE_C uses14:59C, hold variant only changes deadline to15:59C.
# S16-R09,D11 -> core fixed nominal/R; report separate $200 price-unit example.
# S16-V01,V03,V04,D14 -> batch normalize: CFD/XAU proxies, not MNQ/MGC; no Asian
#   night setup, no M15 override; daily NY timezone conversion.
# S16-D01 wick -> only add specified same-bar single-side wick+inside recovery;
#   double-sided same-bar sweep clears; all other main state rules retained.
# S16-D03 dir -> direction_h1: twenty complete H1 closed by M5 START; bias change
#   clears arm. UTC integer-hour grid equals NY integer-hour grid on workdays.
# S16-D05 stop -> only signal-bucket extreme, same buffer/target/window.
# S16-D06 -> on_entry: actual fill count only, including first-minute exits.
# S16-D09 -> core.enter/protect: SL<E<TP, entry-minute SL-first, adverse gaps.
# S16-D10 -> flat/count guards, no cached entry while holding, A/B separate factory.
# S16-D12 -> ib_support endpoint gate, complete buckets; reset shapes on holes;
#   core S16_RESTORE_EXIT reuses original shared02 next visible O exit; >72h reset.
# S16-D13 -> unchanged core costs / batch three tiers.
import pandas as pd
from engine.api import Intent
from engine.bars import NY
from .common import V2

class InitialBalance(V2):
    timeframes=('5min',)
    ib_decision_cache=True
    entry_session=dict(start='10:30',end='15:00',zone=NY,weekdays=True)
    def __init__(self,family='A',**kwargs):
        if family not in ('A','B'):raise ValueError(family)
        self.family=family;variant=kwargs.get('variant','main')
        if variant not in (('main','wick','stop','hold') if family=='A' else ('main','dir','stop','hold')):raise ValueError(variant)
        self.close_deadline_clock=960 if variant=='hold' else 900
        self.decision_window=None if variant=='dir' else dict(start='09:30',end='15:00',zone=NY,weekdays=True)
        self.timeframes=('5min','1h') if variant=='dir' else ('5min',)
        super().__init__(**kwargs)
    def reset_shapes(self):
        self.excursion=0;self.exc_low=self.exc_high=None;self.exc_start=None
        self.armed=False;self.need_clean=False;self.last_direction=0
    def reset(self):
        self.day=None;self.upper=self.lower=self.mid=None;self.ib_open=self.ib_close=None
        self.entries=0;self.last_entry=None;self.expiry=None;self.segment_start=None;self.reset_shapes()
    def on_entry(self,when):
        if when!=self.last_entry:self.entries+=1;self.last_entry=when
        self.reset_shapes()
    def signal_a(self,b):
        if self.variant=='wick' and b.low<self.lower and b.high>self.upper:
            self.excursion=0;self.exc_low=self.exc_high=None;self.exc_start=None;return 0,None
        side=1 if b.close<self.lower else -1 if b.close>self.upper else 0
        if self.excursion:
            self.exc_low=min(self.exc_low,b.low);self.exc_high=max(self.exc_high,b.high)
            if side and side!=self.excursion:
                self.excursion=side;self.exc_low=b.low;self.exc_high=b.high;self.exc_start=b.open_time
                return 0,None
            if not (self.lower<b.close<self.upper):return 0,None
            d=self.excursion;lo=self.exc_low;hi=self.exc_high
            self.excursion=0;self.exc_low=self.exc_high=None;self.exc_start=None
        elif side:
            self.excursion=side;self.exc_low=b.low;self.exc_high=b.high;self.exc_start=b.open_time
            return 0,None
        elif self.variant=='wick' and self.lower<b.close<self.upper and (b.low<self.lower or b.high>self.upper):
            d=1 if b.low<self.lower else -1;lo=b.low;hi=b.high
        else:return 0,None
        if d*(self.mid-b.close)<=0:return 0,None
        if self.variant=='stop':lo=b.low;hi=b.high
        return d,(lo-b.close*.000001 if d==1 else hi+b.close*.000001)
    def direction_h1(self,ctx,b):
        known=[h for h in ctx.history['1h'][-21:] if h.close_time<=b.open_time and
            (self.segment_start is None or h.open_time>=self.segment_start)]
        if len(known)<20:return 0
        last=known[-20:];mean=sum(h.close for h in last)/20;c=last[-1].close
        return 1 if c>mean else -1 if c<mean else 0
    def signal_b(self,ctx,b):
        d=self.direction_h1(ctx,b) if self.variant=='dir' else (1 if self.ib_close>self.ib_open else -1 if self.ib_close<self.ib_open else 0)
        if d!=self.last_direction:self.armed=False;self.need_clean=False;self.last_direction=d
        if not d:return 0,None
        h=ctx.history['5min'];previous=h[-2] if len(h)>=2 else None
        connected=previous is not None and previous.close_time==b.open_time
        touch=b.low<=self.mid if d==1 else b.high>=self.mid
        same=d*(b.close-self.mid)>0
        clean=b.low>self.mid if d==1 else b.high<self.mid
        if self.armed:
            if touch:
                self.armed=False;self.need_clean=True
                if same and connected and d*(previous.close-self.mid)>0:
                    lo=b.low if self.variant=='stop' else min(previous.low,b.low)
                    hi=b.high if self.variant=='stop' else max(previous.high,b.high)
                    return d,(lo-b.close*.000001 if d==1 else hi+b.close*.000001)
            elif not same:self.armed=False;self.need_clean=True
        elif same and (clean or not self.need_clean):
            self.armed=True;self.need_clean=False
        elif not same:self.need_clean=True
        return 0,None
    def on_close(self,ctx):
        b=self.begin(ctx);local=b.open_time.tz_convert(NY);day=local.date();clock=local.hour*60+local.minute
        if ctx.reset_required:self.segment_start=b.open_time
        if day!=self.day:
            self.day=day;self.upper=self.lower=self.mid=None;self.ib_open=self.ib_close=None
            self.entries=0;self.reset_shapes();self.expiry=pd.Timestamp(str(day)+' 15:00',tz=NY)
        if ctx.discontinuity:self.reset_shapes()
        if local.weekday()>=5 or clock<570 or clock>=900:
            self.reset_shapes();return
        if self.upper is None and clock==625:
            bars=ctx.history['5min'][-12:]
            if len(bars)==12 and bars[0].open_time.tz_convert(NY).date()==day and bars[0].open_time.tz_convert(NY).strftime('%H:%M')=='09:30' and all(x.complete_coverage and x.minute_count==5 for x in bars) and all(x.close_time==y.open_time for x,y in zip(bars,bars[1:])):
                self.upper=max(x.high for x in bars);self.lower=min(x.low for x in bars);self.mid=(self.upper+self.lower)/2
                self.ib_open=bars[0].open;self.ib_close=bars[-1].close
        if self.upper is None or self.upper<=self.lower or clock<630 or ctx.now>=self.expiry:return
        if ctx.position is not None or self.entries:
            self.reset_shapes();self.log(ctx,trigger=0,entries=self.entries,reason='holding_or_daily_count');return
        direction,stop=self.signal_a(b) if self.family=='A' else self.signal_b(ctx,b)
        target=self.mid if self.family=='A' else self.upper if direction==1 else self.lower
        self.log(ctx,upper=self.upper,lower=self.lower,mid=self.mid,ib_open=self.ib_open,ib_close=self.ib_close,
            excursion=self.excursion,excursion_start=self.exc_start,armed=self.armed,need_clean=self.need_clean,
            trend=self.last_direction,trigger=direction,stop=stop,target=target,entries=self.entries)
        if ctx.allow_entry and direction:return Intent(direction,stop=stop,take_profit=target,expires_at=self.expiry)

def create(**kwargs):return InitialBalance(**kwargs)
