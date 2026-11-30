"""Independent S13 enumeration: no strategy class, engine.run or actual trades.

Raw OHLC and prepared quality/segments are still shared inputs. Aggregations
below are simple exact-count loops, not engine.bars.resample.
"""
import numpy as np
import pandas as pd
from .bars import NY,MINUTE,utc_index

def enumerate_s13(f,symbol,variant='main'):
    t=utc_index(f.timestamp);ns=t.asi8;local=t.tz_convert(NY)
    day=np.asarray(local.strftime('%Y-%m-%d'));clock=np.asarray(local.hour)*60+np.asarray(local.minute)
    op,hi,lo,cl=(f[c].to_numpy(float) for c in ('open','high','low','close'))
    eligible=np.asarray((clock>=570)&(clock<690)&(local.weekday<5))
    signal_day=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(len(f),bool)
    primary=np.flatnonzero(eligible);close_ns=ns[primary]+MINUTE
    # A completed M5/M15 requires every minute; each day is kept separate.
    multi={}
    for width in (5,15):
        groups={}
        for j in primary:
            key=(day[j],int(clock[j]//width));groups.setdefault(key,[]).append(j)
        completed={}
        for (d,b),ix in groups.items():
            if len(ix)==width and np.all(np.diff(ns[ix])==MINUTE):
                completed[ns[ix[-1]]+MINUTE]=(d,b*width,hi[ix].max(),lo[ix].min(),cl[ix[-1]])
        multi[width]=completed
    from .self_audit import oracle_gap_after
    gaps=oracle_gap_after(f,symbol)
    p=0;current_day=None;U=B=None;q=0;qt=None;last5=None;used=None;entries=0
    position=None;last_exit=None;last_close=None;recent=[];answers=[];fills=[]
    for i in range(len(f)):
        signals=[]
        while p<len(primary) and close_ns[p]<=ns[i]:
            j=primary[p];now=close_ns[p]
            if day[j]!=current_day:
                current_day=day[j];U=B=None;q=0;qt=None;last5=None;used=None;entries=0;recent=[]
            broken=last_close is not None and ns[j]>last_close
            if broken:q=0;qt=None
            last_close=now
            if now in multi[15]:
                d,start,h,l,c=multi[15][now]
                if start==570:U=h;B=l
            if now in multi[5]:
                d,start,h,l,c=multi[5][now];last5=now
                if U is not None and start>=585 and (used is None or now>used):
                    candidate=1 if c>U else -1 if c<B else 0
                    if candidate and candidate!=q:q=candidate;qt=now
            if U is not None and ((q==1 and cl[j]<=U) or (q==-1 and cl[j]>=B)):q=0;qt=None
            if position is not None:q=0;qt=None;used=now
            recent.append(j);recent=recent[-3:];d=0;stop=None
            if len(recent)==3 and qt is not None and now>qt:
                a,m,c=recent
                if ns[m]-ns[a]==MINUTE and ns[c]-ns[m]==MINUTE:
                    if q==1 and hi[a]<lo[c] and cl[m]>op[m] and (cl[m]>U or variant=='altA') and cl[c]>U:d=1;stop=lo[m]
                    if q==-1 and lo[a]>hi[c] and cl[m]<op[m] and (cl[m]<B or variant=='altA') and cl[c]<B:d=-1;stop=hi[m]
            answer=dict(direction=d,upper=U,lower=B,qualification=q,
                qualification_time=None if qt is None else pd.Timestamp(qt,tz='UTC'),stop=stop)
            window=clock[j]>=585 and clock[j]+1<690
            if entries and variant!='altB' or not window:answer['direction']=0
            answers.append(answer)
            if position is None and not broken and signal_day[j] and window and (entries==0 or variant=='altB') and d:
                signals.append((d,stop,now,p))
            p+=1
        # Existing protection before new orders, with same-minute SL priority.
        if position is not None:
            d,e,stop,tp=position
            if lo[i]<=stop if d==1 else hi[i]>=stop:
                last_exit=ns[i] if d*(op[i]-stop)<=0 else ns[i]+MINUTE;position=None
            elif hi[i]>=tp if d==1 else lo[i]<=tp:
                last_exit=ns[i]+MINUTE;position=None
        for d,stop,signal,k in signals:
            if signal!=ns[i] or position is not None or last_exit is not None and last_exit>=ns[i] or not eligible[i]:continue
            if d*(op[i]-stop)<=0:continue
            position=(d,op[i],stop,op[i]+d*2*d*(op[i]-stop));entries+=1;q=0;qt=None;used=ns[i]
            fills.append(dict(entry_index=i,entry_time=t[i],direction=d,initial_stop=stop,decision_bar=k))
            tp=position[3]
            if (lo[i]<=stop if d==1 else hi[i]>=stop) or (hi[i]>=tp if d==1 else lo[i]<=tp):
                last_exit=ns[i]+MINUTE;position=None
        if i in gaps and position is not None:position=None;last_exit=ns[i]+MINUTE
    # Final M1 has no executable following quote. Entry checks never request it.
    while len(answers)<len(primary):answers.append(dict(direction=0,reason='no_following_quote'))
    return answers,pd.DataFrame(fills)
