"""Pre-score full enumeration for S01/S02/S12; never reads actual trades.

Independent bar grouping and state/fill loop; shares prepared minute inputs,
the prior audit's slow indicator arithmetic and calendar-gap oracle only.
"""
import numpy as np
import pandas as pd
from .bars import MINUTE,NY,utc_index
from .self_audit import independent_indicators,oracle_gap_after

COLS=['entry_index','entry_time','direction','entry_price','initial_stop','exit_index','exit_time','exit_price','exit_reason','exit_at_open']
def aggregate_legacy(f,row):
    t=utc_index(f.timestamp);ns=t.asi8;sid=row['策略']
    if sid=='S01':
        if row['品种'] in ('TSLA','NVDA','QQQ','AAPL','MSFT','AMZN','SPY'):
            dates=t.tz_convert(NY).tz_localize(None).normalize()
            a=(dates+pd.Timedelta(hours=9,minutes=30)).tz_localize(NY).tz_convert('UTC').asi8
            z=(dates+pd.Timedelta(hours=16)).tz_localize(NY).tz_convert('UTC').asi8
        else:a=t.floor('D').asi8;z=a+1440*MINUTE
    else:
        width={'M15':15,'H1':60,'H3':180}[row['周期']];a=(ns//(width*MINUTE))*(width*MINUTE);z=a+width*MINUTE
    first=np.r_[0,np.flatnonzero(np.diff(a))+1];last=np.r_[first[1:]-1,len(f)-1]
    x=f[['open','high','low','close']].to_numpy(float)
    ok=z[first]<=ns[-1]+MINUTE
    if sid!='S01':ok &= last-first+1==(z[first]-a[first])//MINUTE
    return pd.DataFrame(dict(open_time=pd.to_datetime(a[first][ok],utc=True),close_time=pd.to_datetime(z[first][ok],utc=True),
        open=x[first,0][ok],high=np.maximum.reduceat(x[:,1],first)[ok],low=np.minimum.reduceat(x[:,2],first)[ok],close=x[last,3][ok]))

def enumerate_legacy(row,f):
    sid=row['策略'];assert sid in ('S01','S02','S12') and row['规则套'].endswith('-main')
    p=aggregate_legacy(f,row);ind=independent_indicators(f,p,row['品种'])
    ns=utc_index(f.timestamp).asi8;n=len(f);bo=utc_index(p.open_time).asi8;bc=utc_index(p.close_time).asi8
    x=f[['open','high','low','close']].to_numpy(float);bx=p[['open','high','low','close']].to_numpy(float)
    vals={c:ind[c].to_numpy(float) for c in ind}
    day=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(n,bool)
    gaps=oracle_gap_after(f,row['品种']);resets=sorted(ns[j+1] for j in gaps);rc=0;last_close=None
    sampled=row['品种'] in ('EURGBP','GBPJPY','AUDJPY');pos=None;last_exit=None;k=0;orders={};trades=[];moments=[]
    support=resistance=al=ash=None;used=set();recent=[];previous=None
    def finish(i,price,reason,opening):
        nonlocal pos,last_exit
        if pos is None:return
        last_exit=int(ns[i]+MINUTE if sampled or not opening else ns[i])
        trades.append(dict(entry_index=pos['i'],entry_time=pd.Timestamp(pos['time'],tz='UTC'),direction=pos['d'],
            entry_price=pos['e'],initial_stop=pos['initial_stop'],exit_index=i,exit_time=pd.Timestamp(last_exit,tz='UTC'),
            exit_price=float(price),exit_reason=reason,exit_at_open=opening))
        pos=None
    for i in range(n):
        while k<len(p) and bc[k]<=ns[i]:
            reset=False
            while rc<len(resets) and bo[k]>=resets[rc]:rc+=1;reset=True
            if reset:support=resistance=al=ash=None;used=set();recent=[];previous=None
            broken=last_close is not None and bo[k]>last_close;last_close=bc[k]
            allow=bool(day[max(0,np.searchsorted(ns,bc[k])-1)] and (sid=='S01' or not broken))
            o,h,l,c=bx[k];holding=pos is not None;d=0;sl=tp=distance=rr=None;level=None;manage=False
            if sid=='S01':
                mid=vals['mid'][k];sd=vals['std'][k];rsi=vals['rsi'][k]
                ready=np.isfinite(mid) and np.isfinite(rsi)
                combo=(bool(ready and c<mid-2*sd and rsi<25),bool(ready and c>mid+2*sd and rsi>75))
                old=(False,False) if previous is None else previous
                d=1 if combo[0] and not old[0] else -1 if combo[1] and not old[1] else 0;previous=combo
                if ready:
                    if holding:manage=True;tp=mid;d=0
                    elif d:tp=mid
                else:d=0
            elif sid=='S02':
                a=vals['sma20'][k];b=vals['sma50'][k];atr=vals['atr'][k];ready=np.isfinite(atr)
                if previous is not None and np.isfinite(a) and np.isfinite(b) and all(np.isfinite(v) for v in previous):
                    d=1 if previous[0]<=previous[1] and a>b else -1 if previous[0]>=previous[1] and a<b else 0
                previous=(a,b)
                if holding and ready:manage=True;sl=c-pos['d']*3*atr;d=0
                elif d and ready:distance=3*atr
                else:d=0
            else:
                ema=vals['ema200'][k];m=vals['macd'][k];s=vals['signal'][k]
                cross=0
                if previous is not None and all(np.isfinite(v) for v in (*previous,m,s)):
                    cross=1 if previous[0]<=previous[1] and m>s else -1 if previous[0]>=previous[1] and m<s else 0
                previous=(m,s);recent.append(k);recent=recent[-5:]
                if len(recent)==5:
                    j=recent[2];others=recent[:2]+recent[3:]
                    if bx[j,2]<min(bx[z,2] for z in others):support=(bc[j],bx[j,2])
                    if bx[j,1]>max(bx[z,1] for z in others):resistance=(bc[j],bx[j,1])
                if broken:al=ash=None
                if np.isfinite(ema):
                    if al is not None and (c<al[1] or c<=ema):al=None
                    if ash is not None and (c>ash[1] or c>=ema):ash=None
                    if support is not None and support[0] not in used and l<=support[1]<=c and c>ema:al=support
                    if resistance is not None and resistance[0] not in used and h>=resistance[1]>=c and c<ema:ash=resistance
                if holding:al=ash=None
                ready=np.isfinite(ema) and np.isfinite(s)
                if ready and not holding:
                    d=1 if cross==1 and m<0 and s<0 and c>ema and al is not None else -1 if cross==-1 and m>0 and s>0 and c<ema and ash is not None else 0
                if d:
                    q=.00001 if row['品种'] in ('EURUSD','EURGBP') else .001 if 'JPY' in row['品种'] else .01
                    sl=ema-d*q;rr=1.5;level=al if d==1 else ash
            moments.append(dict(time=pd.Timestamp(bc[k],tz='UTC'),direction=d if allow and not holding else 0,
                position=0 if pos is None else pos['d'],ready=bool(ready),allow_entry=allow))
            if manage or d and allow and last_exit!=bc[k]:
                dest=int(np.searchsorted(ns,bc[k]))
                if d:
                    if sid!='S01' and (dest==n or ns[dest]!=bc[k]):dest=n
                    if dest<n and np.searchsorted(resets,ns[dest],side='right')>np.searchsorted(resets,bo[k],side='right'):dest=n
                if dest<n:orders.setdefault(dest,[]).append((d,sl,tp,distance,rr,level))
            k+=1
        todo=orders.pop(i,[]);o,h,l,c=x[i]
        if pos is not None:
            for d,sl,tp,dist,rr,level in todo:
                if d==0:
                    if tp is not None:pos['tp']=tp
                    if sl is not None and (pos['sl'] is None or pos['d']*(sl-pos['sl'])>=0):pos['sl']=sl
            d=pos['d'];sl=pos['sl'];tp=pos['tp']
            dual=sl is not None and tp is not None and d*(o-tp)>=0 and (l<=sl if d==1 else h>=sl)
            if sl is not None and d*(o-sl)<=0:finish(i,o,'stop_gap',True)
            elif tp is not None and d*(o-tp)>=0 and not dual:finish(i,o if sampled else tp,'take_profit',False)
        for d,sl,tp,distance,rr,level in todo:
            if not d or pos is not None or not day[i] or last_exit is not None and last_exit>=ns[i]:continue
            if distance is not None:sl=o-d*distance
            if sl is not None and (sl<=0 or d*(o-sl)<=0):continue
            if rr is not None:tp=o+d*(d*(o-sl))*rr
            if tp is not None and (tp<=0 or d*(tp-o)<=0):continue
            pos=dict(i=i,time=ns[i]+MINUTE if sampled else ns[i],d=d,e=o,sl=sl,initial_stop=sl,tp=tp)
            if sid=='S12':
                if level is not None:used.add(level[0])
                al=ash=None
        if pos is not None:
            d=pos['d'];sl=pos['sl'];tp=pos['tp']
            if sl is not None and (l<=sl if d==1 else h>=sl):
                gap=d*(o-sl)<=0;finish(i,o if sampled or gap else sl,'stop_gap' if gap else 'stop',gap)
            elif tp is not None and (h>=tp if d==1 else l<=tp):finish(i,c if sampled else tp,'take_profit',False)
        if i in gaps:finish(i,c,'gap_administrative',False)
    finish(n-1,x[-1,3],'end_data',False)
    return pd.DataFrame(trades,columns=COLS),pd.DataFrame(moments),ind
