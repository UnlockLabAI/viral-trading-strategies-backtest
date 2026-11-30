"""Independent session strategies from raw minutes. No strategy or engine execution calls."""
import numpy as np
import pandas as pd
from .oracle_c import aggregate
from .bars import MINUTE

ZONE='America/New_York'

def enumerate_sessions(f,row):
    sid=row['策略'];variant=row['规则套'].split('-')[-1]
    p=aggregate(f,5);p=p.loc[p['count']==5].reset_index(drop=True)
    ts=pd.DatetimeIndex(f.timestamp).as_unit('ns');ns=ts.asi8;n=len(f)
    op,hi,lo,cl=(f[c].to_numpy(float) for c in ['open','high','low','close'])
    quality=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(n,bool)
    gaps=set(np.flatnonzero(np.diff(ns)>72*60*MINUTE));cuts=np.array([ns[i+1] for i in sorted(gaps)],dtype=np.int64)
    if sid=='S11':decision=PlainFirstFour(f,row,p)
    else:decision=PlainDailySweep(f,row,p)
    position=None;last_exit=-1;last_close=None;group=-1;k=0;records=[];moments=[]
    bars=list(p.itertuples(index=False))
    def finish(i,price,why,opening):
        nonlocal position,last_exit
        if position is None:return
        last_exit=int(ns[i] if opening else ns[i]+MINUTE)
        r=dict(entry_index=position['i'],entry_time=ts[position['i']],entry_price=position['e'],direction=position['d'],
            initial_stop=position['sl'],exit_index=i,exit_time=pd.Timestamp(last_exit,tz='UTC'),
            exit_price=float(price),exit_reason=why,exit_at_open=bool(opening))
        records.append(r);decision.exited(r);position=None
    for i in range(n):
        orders=[]
        while k<len(bars) and bars[k].end<=ns[i]:
            b=bars[k];broken=last_close is not None and b.start>last_close
            current_group=int(np.searchsorted(cuts,b.start,side='right'))
            reset=current_group!=group and group!=-1
            if reset:decision.reset_epoch(b.start)
            group=current_group
            allow=quality[max(0,int(np.searchsorted(ns,b.end)-1))] and not broken
            order,detail=decision.closed(b,k,position,broken)
            permission=allow and b.end!=last_exit
            if order is not None and permission:orders.append((b.end,order))
            moments.append(dict(time=pd.Timestamp(b.end,tz='UTC'),position=0 if position is None else position['d'],
                entry=bool(order is not None and permission and ns[i]==b.end and quality[i]),
                reason=detail if permission else '质量/缺桶或同刻退出禁止新进场',**decision.snapshot()))
            last_close=b.end;k+=1
        if position is not None and position['deadline'] is not None and ns[i]>=position['deadline']:
            # Rulings2/3: an opening deadline checks only opening protection.
            d=position['d'];sl=position['sl'];tp=position['tp']
            if d*(op[i]-sl)<=0:finish(i,op[i],'stop_gap',True)
            elif d*(op[i]-tp)>=0:finish(i,tp,'take_profit',False)
            else:finish(i,op[i],'time',True)
        for when,q in orders:
            if when!=ns[i] or position is not None or last_exit>=ns[i] or not quality[i] or ns[i]>=q['expiry']:continue
            d=q['d'];sl=q['sl'];risk=d*(op[i]-sl)
            if sl<=0 or risk<=0:continue
            position=dict(i=i,e=op[i],d=d,sl=sl,tp=op[i]+d*risk*q.get('rr',2),deadline=q.get('deadline'))
            decision.entered(ns[i],q)
        if position is not None:
            d=position['d'];sl=position['sl'];tp=position['tp']
            if lo[i]<=sl if d==1 else hi[i]>=sl:
                opening=d*(op[i]-sl)<=0;finish(i,op[i] if opening else sl,'stop_gap' if opening else 'stop',opening)
            elif hi[i]>=tp if d==1 else lo[i]<=tp:finish(i,tp,'take_profit',False)
        if i in gaps:finish(i,cl[i],'gap_administrative',False)
    finish(n-1,cl[-1],'end_data',False)
    return pd.DataFrame(records),pd.DataFrame(moments),p

class PlainFirstFour:
    def __init__(self,f,row,p):
        self.variant=row['规则套'].split('-')[-1];symbol=row['品种'];hour=0 if symbol=='BTC' else 1
        if self.variant=='altC' and symbol in ['EURUSD','XAU']:hour=0
        if self.variant=='altD' and symbol in ['EURUSD','XAU']:hour=17
        if self.variant=='altE' and symbol=='BTC':hour=1
        self.hour=hour;self.session=None;self.move=0;self.price=None;self.fixed=None;self.last_exit=-1
        # Independent calendar calculation and minute selection, no anchored_c.
        t=pd.DatetimeIndex(f.timestamp).tz_convert(ZONE);wall=t.tz_localize(None)
        ds=(wall-pd.Timedelta(hours=17)).normalize() if hour==17 else wall.normalize()
        dates=np.unique(ds.to_numpy());self.bounds={};self.ranges={}
        ns=pd.DatetimeIndex(f.timestamp).as_unit('ns').asi8
        h=f.high.to_numpy();l=f.low.to_numpy()
        for day in dates:
            a=(pd.Timestamp(day)+pd.Timedelta(hours=hour)).tz_localize(ZONE,ambiguous=True).tz_convert('UTC').value
            b=a+240*MINUTE
            c=(pd.Timestamp(day)+pd.Timedelta(days=1,hours=17 if hour==17 else 0)).tz_localize(ZONE).tz_convert('UTC').value
            key=pd.Timestamp(day).date();self.bounds[key]=(a,b,c)
            left,right=np.searchsorted(ns,[a,b])
            if right-left==240 and (right==len(ns) or ns[right-1]+MINUTE==b) and ns[left]==a:
                self.ranges[key]=(float(h[left:right].max()),float(l[left:right].min()))
        local=pd.to_datetime(p.start,utc=True).dt.tz_convert(ZONE).dt.tz_localize(None)
        self.keys=((local-pd.Timedelta(hours=17)) if hour==17 else local).dt.date.to_numpy()
    def reset_epoch(self,start):self.move=0;self.price=None;self.fixed=None;self.session=None
    def entered(self,when,q):self.move=0;self.price=None;self.fixed=None
    def exited(self,t):self.move=0;self.price=None;self.fixed=None;self.last_exit=t['exit_time'].value
    def snapshot(self):return dict(stage=self.move,extreme=self.price)
    def closed(self,b,k,pos,broken):
        key=self.keys[k]
        if key!=self.session:self.session=key;self.move=0;self.price=None;self.fixed=None
        if broken:self.move=0;self.price=None;self.fixed=None
        if pos is not None:
            self.move=0;self.price=None;self.fixed=None;return None,'持仓中不缓存新设置'
        if key not in self.ranges:
            self.move=0;self.price=None;self.fixed=None;return None,'首四小时所需240分钟不齐'
        a,ready,end=self.bounds[key]
        if b.start<ready or b.end>=end:
            self.move=0;self.price=None;self.fixed=None;return None,'首四小时未收完或已到新仓截止'
        u,l=self.ranges[key]
        if b.close>u:
            self.price=max(self.price,b.high) if self.move==1 and self.fixed is None else b.high;self.move=1;self.fixed=None
        elif b.close<l:
            self.price=min(self.price,b.low) if self.move==-1 and self.fixed is None else b.low;self.move=-1;self.fixed=None
        elif self.move:
            if self.fixed is None:self.price=max(self.price,b.high) if self.move==1 else min(self.price,b.low)
            if l<b.close<u:
                direction=-self.move
                if self.fixed is None:self.fixed=self.price if self.variant!='altA' else u if direction==-1 else l
                sl=self.fixed
                return dict(d=direction,sl=sl,expiry=end,deadline=end if self.variant=='altB' else None),'收外后严格收内'
        return None,'未完成收外→严格收内形态'

from .oracle_s10_c import PlainDailySweep
