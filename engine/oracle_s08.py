"""Independent S08 full enumeration; authored without strategy calls or ledger."""
import numpy as np
import pandas as pd
from .bars import utc_index,MINUTE,NY
from .self_audit import slow_average,oracle_gap_after
from .oracle_b import aggregate

def enumerate_s08(row,f):
    variant=row['规则套'].split('-')[-1];p=aggregate(f,1)
    ns=utc_index(f.timestamp).asi8;bo=utc_index(p.open_time).asi8;bc=utc_index(p.close_time).asi8
    o,h,l,c=(f[x].to_numpy(float) for x in ('open','high','low','close'))
    po,ph,pl,pc=(p[x].to_numpy(float) for x in ('open','high','low','close'))
    gaps=oracle_gap_after(f,row['品种']);resets=sorted(ns[j+1] for j in gaps)
    cuts=sorted(set([0,len(p)]+[int(np.searchsorted(bo,x)) for x in resets]))
    ho=np.zeros(len(p));hc=(po+ph+pl+pc)/4;ema=np.full(len(p),np.nan)
    for a,b in zip(cuts[:-1],cuts[1:]):
        for j in range(a,b):ho[j]=(po[j]+pc[j])/2 if j==a else (ho[j-1]+hc[j-1])/2
        ema[a:b]=slow_average(pc[a:b] if variant=='altA' else hc[a:b],100,2/101)
    hh=np.maximum(ph,np.maximum(ho,hc));hl=np.minimum(pl,np.minimum(ho,hc))
    span=hh-hl;body=abs(hc-ho);top=hh-np.maximum(ho,hc);bottom=np.minimum(ho,hc)-hl
    doji=(span>0)&(body<=(.2 if variant=='altB' else .1)*span)&(top>=body)&(bottom>=body)&(top>0)&(bottom>0)
    flat_top=abs(hh-np.maximum(ho,hc))<=1e-10*np.maximum(abs(hh),abs(np.maximum(ho,hc)))
    flat_bottom=abs(hl-np.minimum(ho,hc))<=1e-10*np.maximum(abs(hl),abs(np.minimum(ho,hc)))
    color=np.sign(hc-ho).astype(int)
    prev1=np.r_[np.nan,span[:-1]];prev2=np.r_[np.nan,np.nan,span[:-2]]
    for a,b in zip(cuts[:-1],cuts[1:]):prev1[a]=np.nan;prev2[a:min(a+2,b)]=np.nan
    larger=(span>prev1)|(span>prev2)
    local=utc_index(p.close_time).tz_convert(NY);clock=np.asarray(local.hour)*60+np.asarray(local.minute)
    entrylocal=utc_index(f.timestamp).tz_convert(NY);entryclock=np.asarray(entrylocal.hour)*60+np.asarray(entrylocal.minute)
    inside=np.ones(len(p),bool) if variant=='altC' else (clock>=600)&(clock<720)
    entry_inside=np.ones(len(f),bool) if variant=='altC' else (entryclock>=600)&(entryclock<720)
    after_end=np.zeros(len(p),bool) if variant=='altC' else clock>=720
    day=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(len(f),bool)
    quantum=.00001 if row['品种'] in ('EURUSD','EURGBP') else .001 if 'JPY' in row['品种'] else .01
    if variant=='altD':quantum=0
    ind=pd.DataFrame(dict(ha_open=ho,ha_high=hh,ha_low=hl,ha_close=hc,ema100=ema))
    k=0;rc=0;pos=None;last_exit=None;last_close=None;pull_color=0;clean=0
    actions={};trades=[];decisions=[]
    def finish(i,price,why,opening):
        nonlocal pos,last_exit
        last_exit=ns[i] if opening else ns[i]+MINUTE
        trades.append(dict(entry_index=pos['i'],entry_time=pd.Timestamp(pos['time'],tz='UTC'),direction=pos['d'],
            initial_stop=pos['sl'],entry_price=pos['e'],exit_index=i,exit_time=pd.Timestamp(last_exit,tz='UTC'),
            exit_price=price,exit_reason=why,exit_at_open=opening))
        pos=None
    for i in range(len(f)):
        while k<len(p) and bc[k]<=ns[i]:
            if rc<len(resets) and bo[k]>=resets[rc]:
                pull_color=0;clean=0
                while rc<len(resets) and bo[k]>=resets[rc]:rc+=1
            broken=last_close is not None and bo[k]>last_close;last_close=bc[k]
            if broken:pull_color=0;clean=0
            allow=bool(day[max(0,np.searchsorted(ns,bc[k])-1)] and not broken)
            holding=0 if pos is None else pos['d'];d=0;stop=target=None
            ready=np.isfinite(ema[k])
            if holding or after_end[k]:pull_color=0;clean=0
            else:
                if doji[k]:
                    if clean>=2 and ready and larger[k]:
                        if pull_color==-1 and hc[k]>ema[k]:d=1;stop=hl[k]-quantum;target=2*hh[k]-stop
                        elif pull_color==1 and hc[k]<ema[k]:d=-1;stop=hh[k]+quantum;target=2*hl[k]-stop
                elif color[k]!=0:
                    if color[k]!=pull_color:pull_color=color[k];clean=0
                    if color[k]==-1 and flat_top[k] or color[k]==1 and flat_bottom[k]:clean+=1
            q=(d,stop,target) if d and allow and inside[k] and stop>0 and target>0 else None
            if inside[k] or holding or not ready:
                decisions.append(dict(time=pd.Timestamp(bc[k],tz='UTC'),position=holding,allow_entry=allow and inside[k],
                    trigger=d,direction=0 if q is None else q[0],stop=stop,ready=ready,qualification=pull_color,confirmations=clean,window=bool(inside[k])))
            if q is not None:
                ix=int(np.searchsorted(ns,bc[k]))
                if ix==len(f) or ns[ix]!=bc[k] or last_exit==bc[k]:ix=len(f)
                if ix<len(f):actions.setdefault(ix,[]).append(q)
            k+=1
        # Fixed SL/TP: all minute extrema may be checked together. No active exit.
        if pos is not None:
            d=pos['d'];sl=pos['sl'];tp=pos['tp']
            stop_hit=l[i]<=sl if d>0 else h[i]>=sl
            target_gap=d*(o[i]-tp)>=0
            if d*(o[i]-sl)<=0:finish(i,o[i],'stop_gap',True)
            elif target_gap and not stop_hit:finish(i,tp,'take_profit',False)
        for d,sl,tp in actions.pop(i,[]):
            if pos is not None or last_exit is not None and last_exit>=ns[i] or not entry_inside[i] or not day[i]:continue
            if d*(o[i]-sl)<=0 or d*(tp-o[i])<=0:continue
            pos=dict(i=i,time=ns[i],d=d,e=o[i],sl=sl,tp=tp);pull_color=0;clean=0
        if pos is not None:
            d=pos['d'];sl=pos['sl'];tp=pos['tp']
            if l[i]<=sl if d>0 else h[i]>=sl:
                opening=d*(o[i]-sl)<=0
                finish(i,o[i] if opening else sl,'stop_gap' if opening else 'stop',opening)
            elif h[i]>=tp if d>0 else l[i]<=tp:finish(i,tp,'take_profit',False)
        if i in gaps and pos is not None:finish(i,c[i],'gap_administrative',False)
    if pos is not None:finish(len(f)-1,c[-1],'end_data',False)
    cols=['entry_index','entry_time','direction','initial_stop','entry_price','exit_index','exit_time','exit_price','exit_reason','exit_at_open']
    return p,ind,pd.DataFrame(decisions),pd.DataFrame(trades,columns=cols)
