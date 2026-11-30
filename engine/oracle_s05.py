"""Independent S05 enumeration, including sampled AUDJPY execution."""
import numpy as np
import pandas as pd
from .bars import utc_index,MINUTE
from .self_audit import slow_average,oracle_gap_after
from .oracle_b import aggregate

def enumerate_s05(row,f):
    variant=row['规则套'].split('-')[-1];width=60 if row['周期']=='H1' else 240
    p=aggregate(f,width,0 if width==60 else 60)
    ns=utc_index(f.timestamp).asi8;bo=utc_index(p.open_time).asi8;bc=utc_index(p.close_time).asi8
    o,h,l,c=(f[x].to_numpy(float) for x in ('open','high','low','close'))
    po,ph,pl,pc=(p[x].to_numpy(float) for x in ('open','high','low','close'))
    gaps=oracle_gap_after(f,row['品种']);resets=sorted(ns[j+1] for j in gaps)
    cuts=sorted(set([0,len(p)]+[int(np.searchsorted(bo,x)) for x in resets]))
    ind=pd.DataFrame(index=range(len(p)))
    for a,b in zip(cuts[:-1],cuts[1:]):
        cc=pc[a:b];hh=ph[a:b];ll=pl[a:b]
        tr=np.maximum(hh-ll,np.maximum(abs(hh-np.r_[cc[0],cc[:-1]]),abs(ll-np.r_[cc[0],cc[:-1]])));tr[0]=hh[0]-ll[0]
        ema=slow_average(cc,50,2/51);atr=slow_average(tr,22,1/22)
        high=np.full(b-a,np.nan);low=high.copy();prior=high.copy();ranges=hh-ll
        for j in range(b-a):
            if j>=21:high[j]=max(hh[j-21:j+1]);low[j]=min(ll[j-21:j+1])
            if j>=20:prior[j]=sum(ranges[j-20:j])/20
        for name,v in dict(ema50=ema,atr22=atr,hh22=high,ll22=low,long_stop=high-3*atr,short_stop=low+3*atr,prior_range20=prior).items():ind.loc[a:b-1,name]=v
    ema=ind.ema50.to_numpy();ls=ind.long_stop.to_numpy();ss=ind.short_stop.to_numpy();average=ind.prior_range20.to_numpy()
    day=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(len(f),bool)
    sampled=row['品种'] in ('AUDJPY','EURGBP','GBPJPY');k=0;rc=0;pos=None;last_exit=None;last_close=None
    direction=0;phase=0;extreme=None;candidate=None;level=None;count=0;previous=None
    actions={};trades=[];decisions=[]
    def finish(i,price,why,opening):
        nonlocal pos,last_exit
        last_exit=ns[i]+MINUTE if sampled or not opening else ns[i]
        trades.append(dict(entry_index=pos['i'],entry_time=pd.Timestamp(pos['time'],tz='UTC'),direction=pos['d'],
            initial_stop=pos['initial_stop'],entry_price=pos['e'],exit_index=i,exit_time=pd.Timestamp(last_exit,tz='UTC'),
            exit_price=price,exit_reason=why,exit_at_open=opening))
        pos=None
    for i in range(len(f)):
        while k<len(p) and bc[k]<=ns[i]:
            if rc<len(resets) and bo[k]>=resets[rc]:
                direction=0;phase=0;count=0;extreme=candidate=level=None;previous=None
                while rc<len(resets) and bo[k]>=resets[rc]:rc+=1
            broken=last_close is not None and bo[k]>last_close;last_close=bc[k]
            if broken:direction=0;phase=0;count=0;extreme=candidate=level=None
            allow=bool(day[max(0,np.searchsorted(ns,bc[k])-1)] and not broken)
            cross=0
            if previous is not None and np.isfinite(ema[k]) and np.isfinite(previous[1]):
                if previous[0]<=previous[1] and pc[k]>ema[k]:cross=1
                elif previous[0]>=previous[1] and pc[k]<ema[k]:cross=-1
            previous=(pc[k],ema[k]);holding=0 if pos is None else pos['d'];q=None;d=0
            ready=np.isfinite(ema[k]) and np.isfinite(ls[k]) and np.isfinite(ss[k]) and np.isfinite(average[k])
            if holding:
                direction=0;phase=0;count=0;extreme=candidate=level=None
                stop=ls[k] if holding>0 else ss[k]
                if variant=='altC' and np.isfinite(stop) and stop>0 and holding*(stop-pos['stop'])>0:q=(None,stop)
            elif ready:
                if cross:
                    direction=cross;phase=0;count=0;level=candidate=None;extreme=ph[k] if direction>0 else pl[k]
                elif direction:
                    invalid=pl[k]<ema[k] if direction>0 else ph[k]>ema[k]
                    if invalid:direction=0;phase=0;count=0;extreme=candidate=level=None
                    else:
                        if phase==2:
                            if direction*(pc[k]-level)>0:
                                if ph[k]-pl[k]>=(4 if variant=='altB' else 3)*average[k]:
                                    direction=0;phase=0;count=0;extreme=candidate=level=None
                                else:
                                    stop=ls[k] if direction>0 else ss[k]
                                    if stop>0:d=direction;q=(d,stop) if allow else None
                        else:
                            opposite=direction*(pc[k]-po[k])<0
                            if opposite:
                                if count==0:candidate=extreme;count=1;phase=1
                                else:
                                    count+=1
                                    if count>=2:level=candidate;phase=2
                            else:count=0;candidate=None;phase=0
                        if direction:extreme=max(extreme,ph[k]) if direction>0 else min(extreme,pl[k])
            decisions.append(dict(time=pd.Timestamp(bc[k],tz='UTC'),position=holding,allow_entry=allow,trigger=d,
                direction=0 if q is None or q[0] is None else q[0],ready=ready,qualification=direction,
                phase=phase,confirmations=count,break_level=level,long_stop=ls[k],short_stop=ss[k]))
            if q is not None:
                ix=int(np.searchsorted(ns,bc[k]))
                if q[0] in (-1,1):
                    if ix==len(f) or ns[ix]!=bc[k] or last_exit==bc[k]:ix=len(f)
                    if ix<len(f) and np.searchsorted(resets,ns[ix],side='right')>np.searchsorted(resets,bo[k],side='right'):ix=len(f)
                if ix<len(f):actions.setdefault(ix,[]).append(q)
            k+=1
        todo=actions.pop(i,[])
        if pos is not None:
            for d,sl in todo:
                if d is None and pos['d']*(sl-pos['stop'])>=0:pos['stop']=sl
            d=pos['d'];sl=pos['stop'];tp=pos['tp'];stop_hit=l[i]<=sl if d>0 else h[i]>=sl
            if d*(o[i]-sl)<=0:finish(i,o[i],'stop_gap',True)
            elif d*(o[i]-tp)>=0 and not stop_hit:finish(i,o[i] if sampled else tp,'take_profit',False)
        for d,sl in todo:
            if d is None:continue
            if pos is not None or last_exit is not None and last_exit>=ns[i] or not day[i]:continue
            if sl<=0 or d*(o[i]-sl)<=0:continue
            tp=o[i]+d*2*d*(o[i]-sl)
            pos=dict(i=i,time=ns[i]+MINUTE if sampled else ns[i],d=d,e=o[i],stop=sl,initial_stop=sl,tp=tp)
            direction=0;phase=0;count=0;extreme=candidate=level=None
        if pos is not None:
            d=pos['d'];sl=pos['stop'];tp=pos['tp']
            if l[i]<=sl if d>0 else h[i]>=sl:
                opening=d*(o[i]-sl)<=0;finish(i,o[i] if opening or sampled else sl,'stop_gap' if opening else 'stop',opening)
            elif h[i]>=tp if d>0 else l[i]<=tp:finish(i,c[i] if sampled else tp,'take_profit',False)
        if i in gaps and pos is not None:finish(i,c[i],'gap_administrative',False)
    if pos is not None:finish(len(f)-1,c[-1],'end_data',False)
    cols=['entry_index','entry_time','direction','initial_stop','entry_price','exit_index','exit_time','exit_price','exit_reason','exit_at_open']
    return p,ind,pd.DataFrame(decisions),pd.DataFrame(trades,columns=cols)
