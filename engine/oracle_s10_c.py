"""Independent S10 implementation: own raw-minute aggregates, vector fractals,
integer timestamp state. No imports of any strategy or execution functions.
"""
import numpy as np
import pandas as pd
from engine.oracle_c import aggregate
from engine.bars import MINUTE

class PlainDailySweep:
    def __init__(self,f,row,p):
        self.variant=row['规则套'].split('-')[-1];self.symbol=row['品种']
        self.fee={'NAS':1,'BTC':8,'XAU':2,'EURUSD':1}[self.symbol]/10000
        self.p=p;self.starts=p.start.to_numpy();self.ends=p.end.to_numpy()
        self.ph=p.high.to_numpy();self.pl=p.low.to_numpy();self.po=p.open.to_numpy();self.pc=p.close.to_numpy()
        h=aggregate(f,60);h=h.loc[h['count']==60].reset_index(drop=True)
        self.h=h;self.hs=h.start.to_numpy();self.he=h.end.to_numpy();self.hh=h.high.to_numpy();self.hl=h.low.to_numpy();self.hc=h.close.to_numpy()
        self.low_swing=np.zeros(len(h),bool);self.high_swing=np.zeros(len(h),bool)
        if len(h)>2:
            contiguous=(self.he[:-2]==self.hs[1:-1])&(self.he[1:-1]==self.hs[2:])
            self.low_swing[1:-1]=contiguous&(self.hl[1:-1]<self.hl[:-2])&(self.hl[1:-1]<self.hl[2:])
            self.high_swing[1:-1]=contiguous&(self.hh[1:-1]>self.hh[:-2])&(self.hh[1:-1]>self.hh[2:])
        self.confirm=np.r_[self.he[1:],np.iinfo('int64').max]
        times=pd.DatetimeIndex(f.timestamp).tz_convert('America/New_York').tz_localize(None)
        dates=(times-pd.Timedelta(hours=17)).normalize()
        d=f.assign(date=dates.to_numpy()).groupby('date',sort=True).agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'))
        d['start']=(d.index+pd.Timedelta(hours=17)).tz_localize('America/New_York').tz_convert('UTC').as_unit('ns').asi8
        d['end']=(d.index+pd.Timedelta(days=1,hours=17)).tz_localize('America/New_York').tz_convert('UTC').as_unit('ns').asi8
        d=d.loc[d.end<=pd.Timestamp(f.timestamp.iloc[-1]).value+MINUTE]
        self.ds=d.start.to_numpy();self.de=d.end.to_numpy();self.do=d.open.to_numpy();self.dh=d.high.to_numpy();self.dl=d.low.to_numpy();self.dc=d.close.to_numpy()
        local=pd.to_datetime(self.ends,utc=True).tz_convert('America/New_York');lon=pd.to_datetime(self.ends,utc=True).tz_convert('Europe/London')
        self.days=np.array(local.date);self.week=np.asarray(local.weekday);self.clock=np.asarray(local.hour)*60+np.asarray(local.minute)
        self.lon_days=np.array(lon.date);self.lon_week=np.asarray(lon.weekday);self.lon_clock=np.asarray(lon.hour)*60+np.asarray(lon.minute)
        self.windows={};self.epoch=None;self.day=None;self.counts={};self.won={};self.used=set();self.tag=None;self.bias=0;self.points=[]
        self.cursor=0;self.freeze_at=None;self.end_at=None;self.clear()
    def clear(self):self.pending=None;self.q=None;self.gap=None
    def clear_q(self):self.q=None;self.gap=None
    def reset_epoch(self,start):
        self.epoch=start;self.day=None;self.counts={};self.won={};self.used=set();self.tag=None;self.bias=0;self.points=[];self.clear()
    def entered(self,when,order):
        day=pd.Timestamp(when,tz='UTC').tz_convert('America/New_York').date()
        self.counts[day]=self.counts.get(day,0)+1;self.used.add(order['point']);self.clear()
    def exited(self,t):
        day=t['entry_time'].tz_convert('America/New_York').date()
        if t['direction']*(t['exit_price']/t['entry_price']-1)-self.fee>0:self.won[day]=True
        self.clear()
    def window(self,k):
        start=480 if self.variant=='altE' else 570
        if self.week[k]<5 and start<=self.clock[k]<960:
            name='NY';date=self.days[k];zone='America/New_York';lo=start;hi=960
        elif self.variant=='altC' and self.lon_week[k]<5 and 480<=self.lon_clock[k]<1020:
            name='London';date=self.lon_days[k];zone='Europe/London';lo=480;hi=1020
        else:return None
        key=(name,date,lo)
        if key not in self.windows:
            a=(pd.Timestamp(date)+pd.Timedelta(minutes=lo)).tz_localize(zone).tz_convert('UTC').value
            b=(pd.Timestamp(date)+pd.Timedelta(minutes=hi)).tz_localize(zone).tz_convert('UTC').value
            self.windows[key]=(name,a,b)
        return self.windows[key]
    def freeze(self,window):
        name,now,end=window;self.tag=(name,now);self.freeze_at=now;self.end_at=end;self.clear();self.bias=0;self.points=[]
        j=int(np.searchsorted(self.de,now,side='right')-1)
        if j>=0 and (self.epoch is None or self.de[j]>self.epoch):
            if self.variant=='altA':
                if j>=1 and (self.epoch is None or self.de[j-1]>self.epoch):
                    self.bias=1 if self.dc[j]>self.dh[j-1] else -1 if self.dc[j]<self.dl[j-1] else 0
            else:self.bias=1 if self.dc[j]>self.do[j] else -1 if self.dc[j]<self.do[j] else 0
            if self.bias:
                selected=(self.hs>=self.ds[j])&(self.hs<self.de[j])&(self.confirm<=now)&(self.low_swing if self.bias==1 else self.high_swing)
                levels=self.hl if self.bias==1 else self.hh
                self.points=[((self.bias,int(self.hs[a])),float(levels[a])) for a in np.flatnonzero(selected)]
        self.cursor=int(np.searchsorted(self.he,now,side='right'))
    def qualify(self,point,level,now):
        if point not in self.used:self.q=dict(point=point,level=level,at=now,end=now+60*MINUTE);self.gap=None
    def hour(self,j):
        if not self.bias:return
        if self.pending:
            a=self.pending;self.pending=None
            if self.hs[j]==a['next'] and (self.hc[j]>a['level'] if self.bias==1 else self.hc[j]<a['level']):self.qualify(a['point'],a['level'],int(self.he[j]))
        candidates=[]
        for point,level in self.points:
            if point in self.used or self.q is not None and self.q['point']==point:continue
            if self.hl[j]<level if self.bias==1 else self.hh[j]>level:candidates.append((point,level))
        if candidates:
            point,level=max(candidates,key=lambda z:z[0][1])
            if self.hc[j]>level if self.bias==1 else self.hc[j]<level:self.qualify(point,level,int(self.he[j]))
            else:self.pending=dict(point=point,level=level,next=int(self.he[j]))
    def snapshot(self):
        return dict(bias=self.bias,point_count=len(self.points),qualification=None if self.q is None else self.q['level'],
            qualification_time=None if self.q is None else self.q['at'],fvg_low=None if self.gap is None else self.gap['lo'],
            fvg_high=None if self.gap is None else self.gap['hi'],stop=None if self.gap is None else self.gap['sl'],daily_count=self.counts.get(self.day,0))
    def closed(self,b,k,position,broken):
        day=self.days[k]
        if day!=self.day:self.day=day;self.used=set();self.tag=None;self.points=[];self.bias=0;self.clear()
        window=self.window(k)
        if window is None:
            self.tag=None;self.clear();self.cursor=int(np.searchsorted(self.he,b.end,side='right'));return None,'纽约/伦敦交易窗口之外'
        if self.tag!=(window[0],window[1]):self.freeze(window)
        if broken:self.clear()
        if position is not None or self.counts.get(day,0)>=2 or self.won.get(day,False):
            self.clear();self.cursor=int(np.searchsorted(self.he,b.end,side='right'));return None,'持仓、已两笔或首赢停止'
        if self.q and b.end>=self.q['end']:self.clear_q()
        while self.cursor<len(self.he) and self.he[self.cursor]<=b.end:
            j=self.cursor;self.cursor+=1
            if self.he[j]>self.freeze_at:self.hour(j)
        if self.q and b.end>=self.q['end']:self.clear_q()
        if self.q and self.gap is None and k>=2:
            a=k-2;m=k-1;e=m if self.variant=='altB' else k
            if self.starts[a]>=self.q['at'] and self.ends[a]==self.starts[m] and self.ends[m]==self.starts[k]:
                valid=self.ph[a]<self.pl[e] if self.bias==1 else self.pl[a]>self.ph[e]
                if valid:self.gap=dict(lo=float(self.ph[a] if self.bias==1 else self.ph[e]),
                    hi=float(self.pl[e] if self.bias==1 else self.pl[a]),sl=float(self.pl[a] if self.bias==1 else self.ph[a]),at=b.end)
        if self.gap and (b.low<=self.gap['sl'] if self.bias==1 else b.high>=self.gap['sl']):
            self.clear_q();return None,'等待回调时已触及固定SL'
        if self.gap and b.end>self.gap['at']:
            g=self.gap
            if b.low<=g['hi'] and b.high>=g['lo'] and (b.close>g['hi'] if self.bias==1 else b.close<g['lo']):
                return dict(d=self.bias,sl=g['sl'],rr=3 if self.variant=='altD' else 2,
                    expiry=min(self.end_at,self.q['end']),point=self.q['point']),'首FVG形成后重叠且严格收回'
        return None,'日方向/已确认点/SFP/首FVG/后续回调至少一项不满足'
