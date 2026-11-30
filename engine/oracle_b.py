"""Independent strategy group enumeration. No strategy imports, run(), or actual ledger.

Shared inputs: prepared OHLC/quality/segment, time constants, slow arithmetic and
calendar gap oracle. Aggregation, indicators, decisions and fills are recomputed.
"""
import numpy as np
import pandas as pd
from .self_audit import slow_average,oracle_gap_after
from .bars import utc_index,MINUTE,NY

def aggregate(f,width,offset=0):
    ns=utc_index(f.timestamp).asi8;duration=width*MINUTE
    starts=((ns-offset*MINUTE)//duration)*duration+offset*MINUTE
    first=np.r_[0,np.flatnonzero(np.diff(starts))+1];last=np.r_[first[1:]-1,len(f)-1]
    o,h,l,c=(f[x].to_numpy(float) for x in ('open','high','low','close'))
    valid=(last-first+1==width)&(starts[first]+duration<=ns[-1]+MINUTE)
    return pd.DataFrame(dict(open_time=pd.to_datetime(starts[first][valid],utc=True),
        close_time=pd.to_datetime((starts[first]+duration)[valid],utc=True),
        open=o[first][valid],high=np.maximum.reduceat(h,first)[valid],
        low=np.minimum.reduceat(l,first)[valid],close=c[last][valid]))

def indicators(row,f,bars):
    n=len(bars);answer=pd.DataFrame(index=range(n));symbol=row['品种']
    ns=utc_index(f.timestamp).asi8;bo=utc_index(bars.open_time).asi8
    cuts=sorted(set([0,n]+[int(np.searchsorted(bo,ns[j+1])) for j in oracle_gap_after(f,symbol)]))
    for a,b in zip(cuts[:-1],cuts[1:]):
        p=bars.iloc[a:b];c=p.close.to_numpy();h=p.high.to_numpy();l=p.low.to_numpy()
        tr=np.maximum(h-l,np.maximum(abs(h-np.r_[c[0],c[:-1]]),abs(l-np.r_[c[0],c[:-1]])));tr[0]=h[0]-l[0]
        e=slow_average(c,200,2/201);dema=2*e-slow_average(e,200,2/201)
        atr=slow_average(tr,12,None if row['规则套'].endswith('altC') else 1/12)
        trend=np.full(len(p),np.nan);line=trend.copy();lower=trend.copy();upper=trend.copy()
        prior=None
        for j in range(len(p)):
            if not np.isfinite(atr[j]):continue
            ll=(h[j]+l[j])/2-3*atr[j];uu=(h[j]+l[j])/2+3*atr[j]
            if prior is None:dd=1
            else:
                dd,pl,pu=prior
                if c[j-1]>pl:ll=max(ll,pl)
                if c[j-1]<pu:uu=min(uu,pu)
                if dd<0 and c[j]>pu:dd=1
                elif dd>0 and c[j]<pl:dd=-1
            prior=(dd,ll,uu);trend[j]=dd;lower[j]=ll;upper[j]=uu;line[j]=ll if dd>0 else uu
        vals=dict(dema=dema,atr=atr,trend=trend,st=line,lower=lower,upper=upper)
        for col,x in vals.items():answer.loc[a:b-1,col]=x
    return answer

def enumerate_b(row,f):
    sid=row['策略'];variant=row['规则套'].split('-')[-1]
    if sid=='S04':
        from .oracle_s04 import enumerate_s04
        return enumerate_s04(row,f)
    if sid=='S08':
        from .oracle_s08 import enumerate_s08
        return enumerate_s08(row,f)
    if sid=='S05':
        from .oracle_s05 import enumerate_s05
        return enumerate_s05(row,f)
    width={'M1':1,'M5':5,'M15':15,'H1':60,'H4':240}[row['周期']]
    bars=aggregate(f,width,60 if sid=='S05' and width==240 else 0)
    ind=indicators(row,f,bars)
    ns=utc_index(f.timestamp).asi8;bo=utc_index(bars.open_time).asi8;bc=utc_index(bars.close_time).asi8
    o,h,l,c=(f[x].to_numpy(float) for x in ('open','high','low','close'))
    day=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(len(f),bool)
    gaps=oracle_gap_after(f,row['品种']);resets=sorted(ns[j+1] for j in gaps);rc=0
    dem=ind.dema.to_numpy();st=ind.st.to_numpy();trend=ind.trend.to_numpy();barc=bars.close.to_numpy()
    k=0;pos=None;last_exit=None;last_close=None;previous=None;pt=None;actions={};trades=[];decisions=[]
    def finish(i,price,why,opening):
        nonlocal pos,last_exit
        when=ns[i] if opening else ns[i]+MINUTE
        last_exit=when
        trades.append(dict(entry_index=pos['i'],entry_time=pd.Timestamp(pos['time'],tz='UTC'),
            direction=pos['d'],initial_stop=pos['initial_stop'],entry_price=pos['e'],
            exit_index=i,exit_time=pd.Timestamp(when,tz='UTC'),exit_price=price,exit_reason=why,exit_at_open=opening))
        pos=None
    for i in range(len(f)):
        while k<len(bars) and bc[k]<=ns[i]:
            if rc<len(resets) and bo[k]>=resets[rc]:
                previous=None;pt=None
                while rc<len(resets) and bo[k]>=resets[rc]:rc+=1
            broken=last_close is not None and bo[k]>last_close;last_close=bc[k]
            allow=bool(day[max(0,np.searchsorted(ns,bc[k])-1)] and not broken)
            ready=np.isfinite(dem[k]) and np.isfinite(trend[k])
            combo=(bool(ready and barc[k]>dem[k] and trend[k]>0),bool(ready and barc[k]<dem[k] and trend[k]<0))
            d=0
            if ready and previous is not None:
                if variant=='altB':d=1 if combo[0] and pt<0 else -1 if combo[1] and pt>0 else 0
                else:d=1 if combo[0] and not previous[0] else -1 if combo[1] and not previous[1] else 0
            previous=combo if ready else None;pt=trend[k]
            q=None
            holding=pos is not None
            if np.isfinite(trend[k]):
                if holding:
                    if trend[k]!=pos['d']:q=(0,None,None)
                    elif variant=='altA' and pos['d']*(st[k]-pos['stop'])>0:q=(None,st[k],None)
                elif d and allow and st[k]>0:q=(d,st[k],None)
            decisions.append(dict(time=pd.Timestamp(bc[k],tz='UTC'),position=0 if not holding else pos['d'],
                allow_entry=allow,trigger=d,direction=0 if q is None or q[0] is None else q[0],stop=st[k],ready=ready))
            if q is not None:
                ix=int(np.searchsorted(ns,bc[k]))
                if q[0] in (-1,1) and (ix==len(f) or ns[ix]!=bc[k] or last_exit==bc[k]):ix=len(f)
                if ix<len(f):actions.setdefault(ix,[]).append(q)
            k+=1
        todo=actions.pop(i,[])
        if pos is not None:
            for target,stop,tp in todo:
                if target is None and stop is not None and pos['d']*(stop-pos['stop'])>=0:pos['stop']=stop
            if pos['d']*(o[i]-pos['stop'])<=0:finish(i,o[i],'stop_gap',True)
        for target,stop,tp in todo:
            if target==0:
                if pos is not None:finish(i,o[i],'st_flip',True)
            elif target in (-1,1):
                if pos is not None or last_exit is not None and last_exit>=ns[i] or not day[i]:continue
                if target*(o[i]-stop)<=0:continue
                pos=dict(i=i,time=ns[i],d=target,e=o[i],stop=stop,initial_stop=stop)
        if pos is not None and (l[i]<=pos['stop'] if pos['d']>0 else h[i]>=pos['stop']):
            opening=pos['d']*(o[i]-pos['stop'])<=0
            finish(i,o[i] if opening else pos['stop'],'stop_gap' if opening else 'stop',opening)
        if i in gaps and pos is not None:finish(i,c[i],'gap_administrative',False)
    if pos is not None:finish(len(f)-1,c[-1],'end_data',False)
    cols=['entry_index','entry_time','direction','initial_stop','entry_price','exit_index','exit_time','exit_price','exit_reason','exit_at_open']
    return bars,ind,pd.DataFrame(decisions),pd.DataFrame(trades,columns=cols)
