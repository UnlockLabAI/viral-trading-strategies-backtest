# S10-R1,S10-V2,S10-D01 -> freeze: latest CLOSED NY17 daily C/O; altA previous H/L.
# S10-R2,S10-V3,S10-D02 -> freeze: strict 1-left/1-right confirmed H1 swings,
# centers inside previous completed NY17 day, latest swept time, used only on fill.
# S10-R3,S10-D03 -> hour: same-hour reclaim first, otherwise exactly next H1;
# pending evaluated before fresh raid; confirmation valid only following H1.
# S10-R4,S10-R5,S10-V4,S10-D04 -> on_close: first a/c FVG, altB a/b endpoints;
# all three completed after H1 confirmation, consecutive M5; no IFVG/OB model.
# S10-R6,S10-D05 -> first candle-a low/high, zero buffer, frozen; later j>c
# overlap and strict closing reclaim; touch of SL cancels the waiting gap.
# S10-R7,S10-R8,S10-V5,S10-V6,S10-D06 -> RR2 (altD3), actual-fill count<=2;
# on_exit first net winner stops; author half-risk is a separate R sizing table.
# S10-R9,S10-V1,S10-V7,S10-D07 -> window/entry_mask: NY only; altE08;
# altC London08/NY09:30 each freeze, NY precedence, same NY daily count.
# S10-D08 -> core strict next M5 opening M1, missing first minute cancels, expiry.
# S10-D09,S10-D10 -> core SL/TP/gap ordering and strict fill risk validity.
# S10-D11 -> on_close position guard, on_entry consumption, on_exit clears;
# no cached holding setup or direct reverse; core blocks same-time reversal.
# S10-D12 -> core fixed nominal; delivery author_half_risk.csv alone sizes by R.
# S10-D13 -> existing ny17 D1/UTC H1/UTC M5; complete intraday buckets;
# begin/reset clears setups on administrative gap; E2 applied in preparation.
# S10-D14 -> true OHLC, minimum one completed D1 (altA2) and confirmed H1 point;
# no arbitrary indicator warmup or extra candle-color/volume filters.
# S10-D15 -> existing BASE_COST_BPS/reprice; no result-based parameter changes.
# S10-D16 -> local calendar conversion, weekday/right-open windows; no end-window
# position liquidation, only cancellation; core sample-end administrative close.
from bisect import bisect_left,bisect_right
import pandas as pd
import numpy as np
from engine.api import Intent
from engine.bars import NY,LONDON
from strategies.common import V2

def local_time(day,hour,minute=0,zone=NY):
    return (pd.Timestamp(day)+pd.Timedelta(hours=hour,minutes=minute)).tz_localize(zone).tz_convert('UTC')

class DailySweep(V2):
    timeframes=('5min','1h','1D');day_mode='ny17'
    def reset(self):
        self.day=None;self.counts={};self.won={};self.used=set();self.session=None
        self.bias=0;self.points=[];self.freeze_time=None;self.window_end=None
        self.last_hour=None;self.epoch=None;self.clear_wait()
    def clear_wait(self):self.pending=None;self.qual=None;self.fvg=None;self.pending_point=None
    def clear_qual(self):self.qual=None;self.fvg=None;self.pending_point=None
    def roll_day(self,day):
        if self.day!=day:
            self.day=day;self.used=set();self.session=None;self.bias=0;self.points=[];self.clear_wait()
    def entry_mask(self,t):
        ny=t.tz_convert(NY);clock=np.asarray(ny.hour)*60+np.asarray(ny.minute)
        start=480 if self.variant=='altE' else 570
        mask=(np.asarray(ny.weekday)<5)&(clock>=start)&(clock<960)
        if self.variant=='altC':
            london=t.tz_convert(LONDON);c=np.asarray(london.hour)*60+np.asarray(london.minute)
            mask|=(np.asarray(london.weekday)<5)&(c>=480)&(c<1020)
        return mask
    def _window(self,now):
        ny=now.tz_convert(NY);clock=ny.hour*60+ny.minute;start=480 if self.variant=='altE' else 570
        if ny.weekday()<5 and start<=clock<960:
            return 'NY',local_time(ny.date(),start//60,start%60),local_time(ny.date(),16)
        if self.variant=='altC':
            lo=now.tz_convert(LONDON);c=lo.hour*60+lo.minute
            if lo.weekday()<5 and 480<=c<1020:return 'London',local_time(lo.date(),8,zone=LONDON),local_time(lo.date(),17,zone=LONDON)
        return None
    def freeze(self,ctx,window):
        name,start,end=window;self.session=(name,start);self.freeze_time=start;self.window_end=end
        self.clear_wait();self.bias=0;self.points=[]
        days=ctx.history['1D'];hours=ctx.history['1h']
        k=bisect_right(days,start,key=lambda b:b.close_time)-1
        if k>=0:
            d=days[k]
            valid=self.epoch is None or d.close_time>self.epoch
            if valid:
                if self.variant=='altA':
                    if k>=1 and (self.epoch is None or days[k-1].close_time>self.epoch):
                        self.bias=1 if d.close>days[k-1].high else -1 if d.close<days[k-1].low else 0
                else:self.bias=1 if d.close>d.open else -1 if d.close<d.open else 0
                if self.bias:
                    a=max(1,bisect_left(hours,d.open_time,key=lambda b:b.open_time))
                    for j in range(a,len(hours)-1):
                        p,m,r=hours[j-1:j+2]
                        if m.open_time>=d.close_time:break
                        if r.close_time>start:continue
                        if p.close_time!=m.open_time or m.close_time!=r.open_time:continue
                        if self.bias==1 and m.low<p.low and m.low<r.low:self.points.append(((1,m.open_time),m.low))
                        if self.bias==-1 and m.high>p.high and m.high>r.high:self.points.append(((-1,m.open_time),m.high))
        j=bisect_right(hours,start,key=lambda b:b.close_time)-1
        self.last_hour=hours[j].close_time if j>=0 else None
    def qualify(self,point,level,when):
        if point in self.used:return
        self.qual=dict(point=point,level=level,direction=self.bias,at=when,until=when+pd.Timedelta(hours=1))
        self.fvg=None
    def hour(self,r):
        if not self.bias:return
        if self.pending:
            p=self.pending;self.pending=None
            if r.open_time==p['next'] and (r.close>p['level'] if self.bias==1 else r.close<p['level']):
                self.qualify(p['point'],p['level'],r.close_time)
        swept=[(i,p) for i,p in self.points if i not in self.used and
            (self.qual is None or i!=self.qual['point']) and (r.low<p if self.bias==1 else r.high>p)]
        if swept:
            point,level=max(swept,key=lambda z:z[0][1])
            if r.close>level if self.bias==1 else r.close<level:self.qualify(point,level,r.close_time)
            else:self.pending=dict(point=point,level=level,next=r.close_time)
    def record(self,ctx,reason,trigger=0):
        self.log(ctx,bias=self.bias,point_count=len(self.points),qualification=None if self.qual is None else self.qual['level'],
            qualification_time=None if self.qual is None else self.qual['at'],
            qualification_until=None if self.qual is None else self.qual['until'],
            fvg_low=None if self.fvg is None else self.fvg['lo'],fvg_high=None if self.fvg is None else self.fvg['hi'],
            stop=None if self.fvg is None else self.fvg['sl'],entries=self.counts.get(self.day,0),
            won=self.won.get(self.day,False),trigger=trigger,reason=reason)
    def on_close(self,ctx):
        b=self.begin(ctx)
        if ctx.reset_required:self.epoch=b.open_time
        self.roll_day(ctx.now.tz_convert(NY).date());window=self._window(ctx.now);hours=ctx.history['1h']
        if window is None:
            self.clear_wait();self.session=None
            self.last_hour=hours[-1].close_time if hours else None
            self.record(ctx,'outside window');return None
        if self.session!=(window[0],window[1]):self.freeze(ctx,window)
        if ctx.discontinuity:self.clear_wait()
        if ctx.position or self.counts.get(self.day,0)>=2 or self.won.get(self.day,False):
            self.clear_wait();self.last_hour=hours[-1].close_time if hours else None
            self.record(ctx,'holding or daily limit');return None
        if self.qual and ctx.now>=self.qual['until']:self.clear_qual()
        first=0 if self.last_hour is None else bisect_right(hours,self.last_hour,key=lambda b:b.close_time)
        for r in hours[first:]:
            self.last_hour=r.close_time
            if r.close_time>self.freeze_time:self.hour(r)
        if self.qual and ctx.now>=self.qual['until']:self.clear_qual()
        if self.qual and self.fvg is None:
            h=ctx.history['5min']
            if len(h)>=3:
                a,m,c=h[-3:];e=m if self.variant=='altB' else c
                consecutive=a.close_time==m.open_time and m.close_time==c.open_time
                if consecutive and a.open_time>=self.qual['at']:
                    valid=a.high<e.low if self.bias==1 else a.low>e.high
                    if valid:self.fvg=dict(lo=a.high if self.bias==1 else e.high,
                        hi=e.low if self.bias==1 else a.low,sl=a.low if self.bias==1 else a.high,at=c.close_time)
        if self.fvg and (b.low<=self.fvg['sl'] if self.bias==1 else b.high>=self.fvg['sl']):
            self.clear_qual();self.record(ctx,'waiting SL touched');return None
        trigger=0
        if self.fvg and ctx.now>self.fvg['at']:
            g=self.fvg
            if b.low<=g['hi'] and b.high>=g['lo'] and (b.close>g['hi'] if self.bias==1 else b.close<g['lo']):trigger=self.bias
        self.record(ctx,'gap retrace' if trigger else 'setup incomplete',trigger)
        if trigger and ctx.allow_entry:
            self.pending_point=self.qual['point']
            return Intent(trigger,stop=self.fvg['sl'],rr=3 if self.variant=='altD' else 2,
                expires_at=min(self.window_end,self.qual['until']))
    def on_entry(self,when):
        point=self.pending_point;day=when.tz_convert(NY).date();self.roll_day(day)
        self.counts[day]=self.counts.get(day,0)+1
        if point is not None:self.used.add(point)
        self.clear_wait()
    def on_exit(self,trade):
        day=trade['entry_time'].tz_convert(NY).date()
        if trade['net_return']>0:self.won[day]=True
        self.clear_wait()
