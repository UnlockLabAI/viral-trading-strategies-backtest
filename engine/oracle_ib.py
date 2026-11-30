"""Independent S16 minute ledger: no strategy functions, core.run or resample."""
import numpy as np
import pandas as pd
from .self_audit import oracle_gap_after

MIN=60_000_000_000

def aggregate_raw(ns,x,width):
    starts=(ns//(width*MIN))*(width*MIN)
    first=np.r_[0,np.flatnonzero(np.diff(starts))+1];last=np.r_[first[1:]-1,len(ns)-1]
    complete=(last-first+1==width)&(ns[first]==starts[first])&(ns[last]+MIN==starts[first]+width*MIN)
    values=np.column_stack([x[first,0],np.maximum.reduceat(x[:,1],first),np.minimum.reduceat(x[:,2],first),x[last,3]])
    return starts[first][complete],(starts[first]+width*MIN)[complete],first[complete],last[complete],values[complete]

def enumerate_ib(f,symbol,variant='main',family='A'):
    t=pd.DatetimeIndex(f.timestamp).as_unit('ns');ns=t.asi8;x=f[['open','high','low','close']].to_numpy(float)
    ny=t.tz_convert('America/New_York');days=np.asarray(ny.strftime('%Y-%m-%d'))
    clock=np.asarray(ny.hour)*60+np.asarray(ny.minute);work=np.asarray(ny.dayofweek)<5
    ok=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(len(f),bool)
    hold_clock=960 if variant=='hold' else 900
    endpoints=set(days[work&(clock==hold_clock-1)])
    restore=np.zeros(len(f),bool)
    restore[1:]=(np.diff(ns)>MIN)&(days[1:]==days[:-1])&work[1:]&(clock[:-1]>=570)&(clock[1:]<hold_clock)
    gaps=oracle_gap_after(f,symbol);resets=sorted(ns[j+1] for j in gaps);reset_cursor=0;horizon=None
    # Sixty-minute raw check is independent of the twelve-M5 implementation.
    opening=np.flatnonzero(work&(clock>=570)&(clock<630));by_day={}
    for j in opening:by_day.setdefault(days[j],[]).append(j)
    balances={}
    for day,ix in by_day.items():
        if len(ix)==60 and np.all(np.diff(ns[ix])==MIN):
            balances[day]=(float(np.max(x[ix,1])),float(np.min(x[ix,2])),float(x[ix[0],0]),float(x[ix[-1],3]))
    bo,bc,bfirst,blast,bx=aggregate_raw(ns,x,5)
    local=pd.to_datetime(bo,utc=True).tz_convert('America/New_York')
    bdays=np.asarray(local.strftime('%Y-%m-%d'));bclock=np.asarray(local.hour)*60+np.asarray(local.minute)
    bw=np.asarray(local.dayofweek)<5
    if variant!='dir':
        use=bw&(bclock>=570)&(bclock<900)
        bo,bc,bfirst,blast,bx,bdays,bclock,bw=[a[use] for a in (bo,bc,bfirst,blast,bx,bdays,bclock,bw)]
    ho=hc=hx=None
    if variant=='dir':ho,hc,_,_,hx=aggregate_raw(ns,x,60)
    day=None;U=B=M=IO=IC=None;fills=0;exc=None;armed=False;dirty=False;trend=0
    position=None;last_exit=None;previous_close=None;p=0;ledger=[];moments=[]
    def finish(i,price,reason,is_open):
        nonlocal position,last_exit
        if position is None:return
        last_exit=ns[i] if is_open else ns[i]+MIN
        r=dict(position);r.pop('deadline')
        ledger.append(dict(**r,exit_index=i,exit_time=pd.Timestamp(last_exit,tz='UTC'),exit_price=float(price),exit_reason=reason,exit_at_open=is_open))
        position=None
    for i in range(len(f)):
        orders=[]
        while p<len(bo) and bc[p]<=ns[i]:
            o,h,l,c=bx[p];now=bc[p];start=bo[p]
            if reset_cursor<len(resets) and start>=resets[reset_cursor]:
                while reset_cursor<len(resets) and start>=resets[reset_cursor]:reset_cursor+=1
                horizon=start;day=None;exc=None;armed=False;dirty=False;trend=0
            if bdays[p]!=day:
                day=bdays[p];U=B=M=IO=IC=None;fills=0;exc=None;armed=False;dirty=False;trend=0
            broken=previous_close is not None and start>previous_close
            previous_close=bc[p]
            if broken:exc=None;armed=False;dirty=False;trend=0
            if not bw[p] or bclock[p]<570 or bclock[p]>=900:
                exc=None;armed=False;dirty=False;trend=0;p+=1;continue
            if U is None and bclock[p]==625 and day in balances:
                U,B,IO,IC=balances[day];M=(U+B)/2
            direction=0;stop=None;target=None;reason='no_complete_range';held=0 if position is None else position['direction']
            if U is not None and U>B and bclock[p]>=630 and bclock[p]+5<900:
                reason='no_pattern'
                if position is not None or fills:
                    exc=None;armed=False;dirty=False;trend=0;reason='holding' if position is not None else 'daily_limit'
                elif family=='A':
                    outside=1 if c<B else -1 if c>U else 0
                    if variant=='wick' and l<B and h>U:exc=None
                    elif exc is not None:
                        side,first,low,high=exc;low=min(low,l);high=max(high,h)
                        if outside and outside!=side:exc=(outside,start,l,h)
                        elif B<c<U:
                            exc=None
                            if side*(M-c)>0:
                                direction=side
                                low=l if variant=='stop' else low;high=h if variant=='stop' else high
                                stop=low-c*.000001 if side==1 else high+c*.000001
                        else:exc=(side,first,low,high)
                    elif outside:exc=(outside,start,l,h)
                    elif variant=='wick' and B<c<U and (l<B or h>U):
                        side=1 if l<B else -1
                        if side*(M-c)>0:direction=side;stop=l-c*.000001 if side==1 else h+c*.000001
                    target=M
                else:
                    if variant=='dir':
                        right=int(np.searchsorted(hc,start,side='right'));left=0 if horizon is None else int(np.searchsorted(ho,horizon))
                        if right-left<20:d=0
                        else:
                            closes=hx[right-20:right,3];mean=float(sum(closes)/20);latest=float(closes[-1])
                            d=1 if latest>mean else -1 if latest<mean else 0
                    else:d=1 if IC>IO else -1 if IC<IO else 0
                    if d!=trend:armed=False;dirty=False;trend=d
                    if d:
                        touch=l<=M if d==1 else h>=M;same=d*(c-M)>0;clean=l>M if d==1 else h<M
                        connected=p>0 and bc[p-1]==start
                        if armed and touch:
                            armed=False;dirty=True
                            if same and connected and d*(bx[p-1,3]-M)>0:
                                direction=d;low=l if variant=='stop' else min(l,bx[p-1,2]);high=h if variant=='stop' else max(h,bx[p-1,1])
                                stop=low-c*.000001 if d==1 else high+c*.000001
                        elif armed and not same:armed=False;dirty=True
                        elif not armed and same and (clean or not dirty):armed=True;dirty=False
                        elif not armed and not same:dirty=True
                    target=U if direction==1 else B
                if not ok[blast[p]] or broken:direction=0;reason='quality_or_first_after_gap'
                elif direction:reason='complete_pattern'
            elif U is not None:reason='before_range_or_cutoff'
            if last_exit==now:direction=0;reason='same_time_exit'
            if direction:orders.append((direction,float(stop),float(target),now,day))
            moments.append(dict(time=pd.Timestamp(now,tz='UTC'),direction=direction,reason=reason,position=held,
                upper=U,lower=B,mid=M,entries=fills,armed=armed,need_clean=dirty,excursion=0 if exc is None else exc[0]))
            p+=1
        o,h,l,c=x[i]
        # Reuse the existing opening-exit priority, including its registered issue13.
        if position is not None and restore[i]:
            d=position['direction'];sl=position['initial_stop'];tp=position['take_profit']
            stop_hit=l<=sl if d==1 else h>=sl
            if d*(o-sl)<=0:finish(i,o,'stop_gap',True)
            elif d*(o-tp)>=0:finish(i,tp,'take_profit',False)
            else:finish(i,o,'data_gap_administrative',True)
        for d,stop,tp,when,dstring in orders:
            if when!=ns[i] or position is not None or not ok[i] or not work[i] or not 630<=clock[i]<900 or dstring not in endpoints:continue
            if last_exit is not None and last_exit>=ns[i]:continue
            if d*(o-stop)<=0 or d*(tp-o)<=0:continue
            deadline=pd.Timestamp(dstring+f' {hold_clock//60:02d}:{hold_clock%60:02d}',tz='America/New_York').tz_convert('UTC').value
            position=dict(entry_index=i,entry_time=t[i],direction=d,entry_price=float(o),initial_stop=stop,take_profit=tp,deadline=deadline)
            fills+=1;exc=None;armed=False;dirty=False;trend=0
        if position is not None:
            d=position['direction'];sl=position['initial_stop'];tp=position['take_profit']
            if (l<=sl if d==1 else h>=sl):
                adverse=d*(o-sl)<=0;finish(i,o if adverse else sl,'stop_gap' if adverse else 'stop',adverse)
            elif (h>=tp if d==1 else l<=tp):finish(i,tp,'take_profit',False)
        if position is not None and ns[i]+MIN==position['deadline']:finish(i,c,'session_close',False)
        if i in gaps:finish(i,c,'gap_administrative',False)
    finish(len(f)-1,x[-1,3],'end_data',False)
    cols=['entry_index','entry_time','direction','entry_price','initial_stop','take_profit','exit_time','exit_index','exit_price','exit_reason','exit_at_open']
    return pd.DataFrame(ledger,columns=cols),pd.DataFrame(moments)
