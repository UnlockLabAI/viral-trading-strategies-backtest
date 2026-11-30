"""S04 full enumeration, real minute input, no strategy or execution imports."""
import numpy as np
import pandas as pd
from .bars import utc_index,MINUTE,NY
from .self_audit import oracle_gap_after
from .oracle_b import aggregate

def enumerate_s04(row,f):
    width={'M1':1,'M5':5,'M15':15}[row['周期']];variant=row['规则套'].split('-')[-1]
    ns=utc_index(f.timestamp).asi8;local=utc_index(f.timestamp).tz_convert(NY)
    clocks=np.asarray(local.hour)*60+np.asarray(local.minute)
    use=(clocks>=570)&(clocks<960)&(np.asarray(local.weekday)<5)
    p=aggregate(f.loc[use],width);bo=utc_index(p.open_time).asi8;bc=utc_index(p.close_time).asi8
    o,h,l,c=(f[x].to_numpy(float) for x in ('open','high','low','close'))
    po,ph,pl,pc=(p[x].to_numpy(float) for x in ('open','high','low','close'))
    gaps=oracle_gap_after(f,row['品种']);resets=sorted(ns[j+1] for j in gaps)
    cuts=sorted(set([0,len(p)]+[int(np.searchsorted(bo,x)) for x in resets]))
    ho=np.zeros(len(p));hc=(po+ph+pl+pc)/4;hh=ho.copy();hl=ho.copy();kk=np.full(len(p),np.nan);dd=kk.copy()
    for a,b in zip(cuts[:-1],cuts[1:]):
        for j in range(a,b):
            ho[j]=(po[j]+pc[j])/2 if j==a else (ho[j-1]+hc[j-1])/2
            hh[j]=max(ph[j],ho[j],hc[j]);hl[j]=min(pl[j],ho[j],hc[j])
            if j-a>=13:
                hi=max(ph[j-13:j+1]);lo=min(pl[j-13:j+1])
                kk[j]=50. if hi==lo else 100*(pc[j]-lo)/(hi-lo)
            if j-a>=15:dd[j]=(kk[j]+kk[j-1]+kk[j-2])/3
    ind=pd.DataFrame(dict(ha_open=ho,ha_high=hh,ha_low=hl,ha_close=hc,k=kk,d=dd))
    color=np.sign(hc-ho).astype(int);span=hh-hl;body=abs(hc-ho)
    top=hh-np.maximum(ho,hc);bottom=np.minimum(ho,hc)-hl
    flat_top=abs(hh-np.maximum(ho,hc))<=1e-10*np.maximum(abs(hh),abs(np.maximum(ho,hc)))
    flat_bottom=abs(hl-np.minimum(ho,hc))<=1e-10*np.maximum(abs(hl),abs(np.minimum(ho,hc)))
    strong=np.where((span>0)&(body>=span/2)&(((color==1)&flat_bottom)|((color==-1)&flat_top)),color,0)
    confirm=np.where(((strong==1)&(top>0))|((strong==-1)&(bottom>0)),strong,0)
    doji=(span>0)&(body<=(.2 if variant=='altC' else .1)*span)&(top>0)&(bottom>0)
    endlocal=utc_index(p.close_time).tz_convert(NY);clock=np.asarray(endlocal.hour)*60+np.asarray(endlocal.minute)
    inside=(clock>=570)&(clock<960)&(np.asarray(endlocal.weekday)<5)
    day=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(len(f),bool)
    k=0;rc=0;pos=None;last_exit=None;last_close=None;run_color=0;run_count=0
    wanted=0;count=0;anchor=None;actions={};trades=[];decisions=[]
    def finish(i,price,why,opening):
        nonlocal pos,last_exit
        last_exit=ns[i] if opening else ns[i]+MINUTE
        trades.append(dict(entry_index=pos['i'],entry_time=pd.Timestamp(pos['time'],tz='UTC'),direction=pos['d'],
            initial_stop=pos['initial_stop'],entry_price=pos['e'],exit_index=i,exit_time=pd.Timestamp(last_exit,tz='UTC'),
            exit_price=price,exit_reason=why,exit_at_open=opening))
        pos=None
    for i in range(len(f)):
        while k<len(p) and bc[k]<=ns[i]:
            if rc<len(resets) and bo[k]>=resets[rc]:
                wanted=0;count=0;anchor=None;run_color=0;run_count=0
                while rc<len(resets) and bo[k]>=resets[rc]:rc+=1
            broken=last_close is not None and bo[k]>last_close;last_close=bc[k]
            if broken:wanted=0;count=0;anchor=None;run_color=0;run_count=0
            allow=bool(day[max(0,np.searchsorted(ns,bc[k])-1)] and not broken)
            d=0;stop=None;holding=0 if pos is None else pos['d']
            if doji[k]:
                wanted=0;count=0;anchor=None
                desired=-run_color
                filter_ok=desired==1 and kk[k]<20 and dd[k]<20 or desired==-1 and kk[k]>80 and dd[k]>80
                if run_count>=2 and color[k]==desired and filter_ok and holding!=desired:
                    wanted=desired;anchor=pl[k] if desired>0 else ph[k]
            elif wanted:
                if color[k]!=wanted:wanted=0;count=0;anchor=None
                elif confirm[k]==wanted:
                    count+=1
                    if count>=2:d=wanted;stop=anchor
            if strong[k]:run_count=run_count+1 if run_color==strong[k] else 1;run_color=strong[k]
            else:run_color=0;run_count=0
            ready=np.isfinite(kk[k]) and np.isfinite(dd[k]);q=None
            if not inside[k]:wanted=0;count=0;anchor=None;run_color=0;run_count=0
            if holding:
                if d==-holding:q=(0,None);wanted=0;count=0;anchor=None
                elif wanted==holding:wanted=0;count=0;anchor=None
            elif d and allow and inside[k]:q=(d,stop if variant=='altD' else None)
            decisions.append(dict(time=pd.Timestamp(bc[k],tz='UTC'),position=holding,allow_entry=allow,trigger=d,
                direction=0 if q is None else q[0],stop=stop,ready=ready,qualification=wanted,confirmations=count))
            if q is not None:
                ix=int(np.searchsorted(ns,bc[k]))
                if q[0] in (-1,1) and (ix==len(f) or ns[ix]!=bc[k] or last_exit==bc[k]):ix=len(f)
                if ix<len(f):actions.setdefault(ix,[]).append(q)
            k+=1
        todo=actions.pop(i,[])
        if pos is not None and pos['stop'] is not None and pos['d']*(o[i]-pos['stop'])<=0:finish(i,o[i],'stop_gap',True)
        for target,stop in todo:
            if target==0:
                if pos is not None:finish(i,o[i],'ha_reverse',True)
            elif target in (-1,1):
                if pos is not None or last_exit is not None and last_exit>=ns[i] or not day[i] or not use[i]:continue
                if stop is not None and (stop<=0 or target*(o[i]-stop)<=0):continue
                pos=dict(i=i,time=ns[i],d=target,e=o[i],stop=stop,initial_stop=stop)
                wanted=0;count=0;anchor=None
        if pos is not None and pos['stop'] is not None and (l[i]<=pos['stop'] if pos['d']>0 else h[i]>=pos['stop']):
            opening=pos['d']*(o[i]-pos['stop'])<=0
            finish(i,o[i] if opening else pos['stop'],'stop_gap' if opening else 'stop',opening)
        if i in gaps and pos is not None:finish(i,c[i],'gap_administrative',False)
    if pos is not None:finish(len(f)-1,c[-1],'end_data',False)
    cols=['entry_index','entry_time','direction','initial_stop','entry_price','exit_index','exit_time','exit_price','exit_reason','exit_at_open']
    return p,ind,pd.DataFrame(decisions),pd.DataFrame(trades,columns=cols)
