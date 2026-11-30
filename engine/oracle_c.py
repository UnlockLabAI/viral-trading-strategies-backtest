"""Independent complete state/execution enumeration. Never imports strategy functions.
Own aggregation, rolling formulas and execution loop; prepared source/quality mask
and calendar constants are shared. Actual ledger is only read by the comparator.
"""
import numpy as np
import pandas as pd
from .bars import MINUTE

def aggregate(f,minutes):
    ns=pd.DatetimeIndex(f.timestamp).as_unit('ns').asi8
    keys=(ns//(minutes*MINUTE))*(minutes*MINUTE)
    p=f.assign(bucket=keys).groupby('bucket',sort=True).agg(
        open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),count=('close','size'))
    p['start']=p.index.to_numpy(dtype='int64');p['end']=p.start+minutes*MINUTE
    return p.reset_index(drop=True)

def enumerate_s17(f,row):
    variant=row['规则套'].split('-')[-1];tf={'H1':60,'M1':1,'D1':1440}[row['周期']]
    p=aggregate(f,tf);p=p.loc[p['count']>=(1368 if tf==1440 else tf)].reset_index(drop=True)
    ts=pd.DatetimeIndex(f.timestamp).as_unit('ns');ns=ts.asi8;n=len(ns)
    op,hi,lo,cl=(f[c].to_numpy(float) for c in ['open','high','low','close'])
    ok=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(n,bool)
    gaps=set(np.flatnonzero(np.diff(ns)>72*60*MINUTE));resets=np.array([ns[i+1] for i in sorted(gaps)],dtype=np.int64)
    observed_start=ns[np.searchsorted(ns,p.start.to_numpy())] if tf==1440 else p.start.to_numpy()
    groups=np.searchsorted(resets,observed_start,side='right')
    ulen=55 if variant=='d55' else 20
    for col in ['ma','atr','am','u','d','next_d','next_u']:p[col]=np.nan
    for g in np.unique(groups):
        ix=np.flatnonzero(groups==g);v=p.iloc[ix];c=v.close;h=v.high;l=v.low
        tr=pd.concat([h-l,(h-c.shift(1)).abs(),(l-c.shift(1)).abs()],axis=1).max(axis=1)
        atr=tr.rolling(20).mean()
        for col,z in [('ma',c.rolling(200).mean()),('atr',atr),('am',atr.rolling(20).mean()),
                      ('u',h.shift(1).rolling(ulen).max()),('d',l.shift(1).rolling(20).min()),
                      ('next_d',l.rolling(20).min()),('next_u',h.rolling(ulen).max())]:p.loc[ix,col]=z.to_numpy()
    valid=p.ma.notna()&p.u.notna()&p.d.notna()&p.atr.notna()
    bull=(p.close>p.u)&(p.close>p.ma);bear=(p.close<p.d)&(p.close<p.ma)
    p['trigger']=0
    for j in range(1,len(p)):
        if valid.iloc[j] and valid.iloc[j-1] and groups[j]==groups[j-1]:
            if bull.iloc[j] and not bull.iloc[j-1]:p.loc[j,'trigger']=1
            elif variant=='short' and bear.iloc[j] and not bear.iloc[j-1]:p.loc[j,'trigger']=-1
    records=[];moments=[];pos=None;last_exit=-1;k=0;prior_end=None
    rows=list(p.itertuples(index=False));minute=MINUTE
    def finish(i,price,reason,opening):
        nonlocal pos,last_exit
        if pos is None:return
        last_exit=int(ns[i] if opening else ns[i]+minute)
        records.append(dict(entry_index=pos['i'],entry_time=ts[pos['i']],direction=pos['d'],
            initial_stop=pos['sl'],exit_index=i,exit_time=pd.Timestamp(last_exit,tz='UTC'),
            exit_price=float(price),entry_price=pos['e'],exit_reason=reason,exit_at_open=opening))
        pos=None
    for i in range(n):
        new=None;active_exit=False
        while k<len(rows) and rows[k].end<=ns[i]:
            b=rows[k];broken=prior_end is not None and b.start>prior_end
            quality=ok[max(0,int(np.searchsorted(ns,b.end)-1))]
            permission=quality and not broken
            reason='完整条件未由假变真'
            if pos is not None:
                reason='已有持仓，不缓存信号'
                if variant=='exitclose':active_exit=(pos['d']==1 and b.close<b.d) or (pos['d']==-1 and b.close>b.u)
                else:pos['channel']=b.next_d if pos['d']==1 else b.next_u
            elif b.trigger and permission and last_exit!=b.end:
                if ns[i]==b.end and ok[i]:
                    a=b.am if variant=='atrma' else b.atr;d=int(b.trigger)
                    sl=b.close-d*2*a if variant=='closeanchor' else op[i]-d*2*a
                    if np.isfinite(a) and a>0 and sl>0 and d*(op[i]-sl)>0:
                        new=dict(i=i,e=op[i],d=d,sl=sl,channel=b.next_d if d==1 else b.next_u)
                        if variant=='exitclose':new['channel']=None
                        reason='独立规则满足，下一桶首O成交'
                    else:reason='首O越初始SL，拒绝'
                else:reason='下一桶缺首分钟或质量禁入'
            elif not permission:reason='缺桶或质量禁止新信号'
            elif last_exit==b.end:reason='同刻刚退出，禁止反手'
            moments.append(dict(time=pd.Timestamp(b.end,tz='UTC'),direction=int(b.trigger),entry=new is not None,
                reason=reason,position=0 if pos is None else pos['d'],sma200=b.ma,upper=b.u,lower=b.d,atr=b.atr))
            prior_end=b.end;k+=1
        if pos is not None and pos['d']*(op[i]-pos['sl'])<=0:finish(i,op[i],'stop_gap',True)
        if pos is not None and active_exit:finish(i,op[i],'channel_close',True)
        if new is not None and pos is None and last_exit<ns[i]:pos=new
        if pos is not None:
            d=pos['d'];sl=pos['sl'];channel=pos['channel']
            if lo[i]<=sl if d==1 else hi[i]>=sl:
                opening=d*(op[i]-sl)<=0;finish(i,op[i] if opening else sl,'stop_gap' if opening else 'stop',opening)
            elif channel is not None and (lo[i]<channel if d==1 else hi[i]>channel):
                opening=d*(op[i]-channel)<0;finish(i,op[i] if opening else channel,'channel_gap' if opening else 'channel',opening)
        if i in gaps:finish(i,cl[i],'gap_administrative',False)
    finish(n-1,cl[-1],'end_data',False)
    return pd.DataFrame(records),pd.DataFrame(moments),p

