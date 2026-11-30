"""Independent minute ledger. No strategy imports, core.run, resample or actual trades.

Shared inputs: prepared OHLC, quality flags and gap calendar helper from the prior
independent audit. Decisions and fills are rebuilt from zero from raw minutes.
"""
import numpy as np
import pandas as pd
from .self_audit import oracle_gap_after

def enumerate_opening(f,sid,symbol,variant='main',family='A'):
    if sid=='S16':
        from .oracle_ib import enumerate_ib
        return enumerate_ib(f,symbol,variant,family)
    if sid=='S15':return enumerate_retest(f,symbol,variant)
    ts=pd.DatetimeIndex(f.timestamp);ny=ts.tz_convert('America/New_York')
    days=np.array(ny.date);clock=np.array(ny.hour)*60+np.array(ny.minute)
    weekday=np.array(ny.dayofweek)<5
    x=f[['open','high','low','close']].to_numpy(float)
    eligible=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(len(f),bool)
    gaps=oracle_gap_after(f,symbol)
    cut=660 if sid=='S15' or variant=='altA' else 960
    position=None;last_exit=None;last_close=None;day=None;opening=[];U=B=None
    setting=None;touch=None;direct_exists=False;count=0;trades=[];decisions=[];recent=[]
    def close(i,price,reason,at_open):
        nonlocal position,last_exit
        if position is None:return
        last_exit=ts[i] if at_open else ts[i]+pd.Timedelta(minutes=1)
        trades.append(dict(**position,exit_time=last_exit,exit_index=i,exit_price=price,exit_reason=reason,exit_at_open=at_open))
        position=None
    for i in range(len(f)):
        q=None
        # Expose previous real M1 at its own close, before this quote's protection.
        j=i-1
        if j>=0 and weekday[j] and 570<=clock[j]<cut:
            now=ts[j]+pd.Timedelta(minutes=1);o,h,l,c=x[j]
            if days[j]!=day:
                day=days[j];opening=[];U=B=None;setting=None;touch=None;direct_exists=False;count=0
            broken=last_close is not None and ts[j]>last_close
            if broken:setting=None;touch=None;direct_exists=False
            last_close=now
            recent.append(j);recent=recent[-3:]
            if 570<=clock[j]<575:
                opening.append(j)
                if clock[j]==574 and len(opening)==5 and all(ts[b]-ts[a]==pd.Timedelta(minutes=1) for a,b in zip(opening,opening[1:])):
                    U=max(x[k,1] for k in opening);B=min(x[k,2] for k in opening)
            d=0;stop=None;reason='no_complete_range'
            if position is not None:
                setting=None;touch=None;direct_exists=False;reason='holding'
            elif clock[j]>=575 and now.tz_convert('America/New_York').hour*60+now.tz_convert('America/New_York').minute<cut and U is not None:
                reason='no_pattern'
                if setting is not None and ((setting[0]==1 and c<=B) or (setting[0]==-1 and c>=U)):
                    setting=None;touch=None;direct_exists=False
                if setting is None:
                    side=1 if c>U else -1 if c<B else 0
                    if side:setting=(side,j);touch=None;direct_exists=False
                else:
                    side,b0=setting
                    if sid=='S14':
                        if len(recent)==3:
                            a,m,z=recent
                            connected=ts[m]-ts[a]==pd.Timedelta(minutes=1) and ts[z]-ts[m]==pd.Timedelta(minutes=1)
                            fvg=(x[a,1]<l and c>U and l>U) if side==1 else (x[a,2]>h and c<B and h<B)
                            if m==b0:direct_exists=bool(connected and fvg)
                            if connected and fvg and (m==b0 or (not direct_exists and touch is not None and j>touch)):
                                d=side;stop=x[b0,2 if d==1 else 1]
                        level=U if side==1 else B
                        if touch is None and l<=level<=h:touch=j
                    else:
                        raise NotImplementedError(sid)
                if count and variant!='altB':d=0;reason='daily_limit'
                if broken or not eligible[j]:d=0;reason='quality_or_first_after_gap'
                if d:reason='complete_pattern'
            elif U is not None:reason='before_range_or_cutoff'
            if d and last_exit==now:d=0;reason='same_time_exit'
            if d:q=(d,float(stop),now)
            decisions.append(dict(time=now,direction=d,reason=reason,upper=U,lower=B))
        o,h,l,c=x[i]
        if q is not None and q[2]==ts[i] and eligible[i] and weekday[i] and 570<=clock[i]<cut:
            d,stop,_=q;risk=d*(o-stop)
            if risk>0 and position is None and (last_exit is None or last_exit<ts[i]):
                position=dict(entry_index=i,entry_time=ts[i],direction=d,entry_price=o,initial_stop=stop,take_profit=o+d*2*risk)
                count+=1;setting=None;touch=None
        if position is not None:
            d=position['direction'];sl=position['initial_stop'];tp=position['take_profit']
            if (l<=sl if d==1 else h>=sl):
                adverse=d*(o-sl)<=0;close(i,o if adverse else sl,'stop_gap' if adverse else 'stop',adverse)
            elif (h>=tp if d==1 else l<=tp):close(i,tp,'take_profit',False)
        if i in gaps:close(i,c,'gap_administrative',False)
    close(len(f)-1,x[-1,3],'end_data',False)
    cols=['entry_index','entry_time','direction','entry_price','initial_stop','take_profit','exit_time','exit_index','exit_price','exit_reason','exit_at_open']
    return pd.DataFrame(trades,columns=cols),pd.DataFrame(decisions)

def enumerate_retest(f,symbol,variant='main'):
    """S15 raw M1 state and execution, deliberately separate from S14/FVG logic."""
    ts=pd.DatetimeIndex(f.timestamp);ns=ts.as_unit('ns').asi8
    ny=ts.tz_convert('America/New_York');days=np.asarray(ny.date)
    clocks=np.asarray(ny.hour)*60+np.asarray(ny.minute);week=np.asarray(ny.dayofweek)<5
    primary=week&(clocks>=570)&(clocks<660)
    prices=f[['open','high','low','close']].to_numpy(float)
    okday=f.signal_day.to_numpy(bool) if 'signal_day' in f else np.ones(len(f),bool)
    gapset=oracle_gap_after(f,symbol);minute=60_000_000_000
    day=None;opening=[];U=B=HOD=LOD=None;qualification=0;break_index=None
    mode=False;streak=0;filled=0;holding=None;last_exit=None;last_bar_close=None
    ledger=[];moments=[]
    def finish(i,price,why,at_open):
        nonlocal holding,last_exit
        if holding is None:return
        last_exit=ns[i] if at_open else ns[i]+minute
        ledger.append(dict(**holding,exit_index=i,exit_time=pd.Timestamp(last_exit,tz='UTC'),exit_price=float(price),exit_reason=why,exit_at_open=at_open))
        holding=None
    for i in range(len(f)):
        order=None;j=i-1
        if j>=0 and primary[j]:
            now=ns[j]+minute;o,h,l,c=prices[j]
            if days[j]!=day:
                day=days[j];opening=[];U=B=HOD=LOD=None;qualification=0;break_index=None;mode=False;streak=0;filled=0
            HOD=h if HOD is None else max(HOD,h);LOD=l if LOD is None else min(LOD,l)
            broken=last_bar_close is not None and ns[j]>last_bar_close
            if broken:qualification=0;break_index=None;mode=False;streak=0
            last_bar_close=now
            if 570<=clocks[j]<575:
                opening.append(j)
                if clocks[j]==574 and len(opening)==5 and all(ns[b]-ns[a]==minute for a,b in zip(opening,opening[1:])):
                    U=max(prices[z,1] for z in opening);B=min(prices[z,2] for z in opening)
            direction=0;stop=None;reason='no_complete_range'
            held=0 if holding is None else holding['direction']
            if holding is not None or filled or clocks[j]<575 or clocks[j]+1>=660:
                qualification=0;break_index=None;mode=False;streak=0
                reason='holding' if holding is not None else 'daily_limit' if filled else 'before_range_or_cutoff'
            elif U is not None:
                reason='no_pattern'
                if (qualification==1 and c<=B) or (qualification==-1 and c>=U):
                    qualification=0;break_index=None;mode=False;streak=0
                if qualification==0:
                    qualification=1 if c>U else -1 if c<B else 0
                    if qualification:break_index=j
                else:
                    level=U if qualification==1 else B
                    outside=qualification*(c-level)>0
                    if not mode and ns[j]==ns[break_index]+minute and not outside:mode=True;streak=0
                    if mode:
                        streak=streak+1 if outside else 0
                        if streak>=2:direction=qualification
                    elif l<=level<=h and outside and qualification*(c-o)>0:direction=qualification
                    if direction:
                        z=break_index if variant=='altA' else j
                        stop=prices[z,2 if direction==1 else 1];reason='complete_pattern'
                if broken or not okday[j]:direction=0;reason='quality_or_first_after_gap'
            if last_exit==now:direction=0;reason='same_time_exit'
            if direction:order=(direction,float(stop),HOD if direction==1 else LOD,now)
            moments.append(dict(time=pd.Timestamp(now,tz='UTC'),direction=direction,reason=reason,position=held,
                upper=U,lower=B,break_index=break_index,reconfirm=mode,consecutive=streak,entries=filled))
        o,h,l,c=prices[i]
        if order is not None:
            d,stop,target,when=order
            if when==ns[i] and primary[i] and okday[i] and holding is None and (last_exit is None or last_exit<ns[i]):
                risk=d*(o-stop);tp=target if variant=='altB' else o+d*2*risk
                enough=variant!='altB' or d*(tp-o)>=2*risk
                if risk>0 and d*(tp-o)>0 and enough:
                    holding=dict(entry_index=i,entry_time=ts[i],direction=d,entry_price=float(o),initial_stop=stop,take_profit=float(tp))
                    filled+=1;qualification=0;break_index=None;mode=False;streak=0
        if holding is not None:
            d=holding['direction'];sl=holding['initial_stop'];tp=holding['take_profit']
            if (l<=sl if d==1 else h>=sl):
                adverse=d*(o-sl)<=0;finish(i,o if adverse else sl,'stop_gap' if adverse else 'stop',adverse)
            elif (h>=tp if d==1 else l<=tp):finish(i,tp,'take_profit',False)
        if i in gapset:finish(i,c,'gap_administrative',False)
    finish(len(f)-1,prices[-1,3],'end_data',False)
    cols=['entry_index','entry_time','direction','entry_price','initial_stop','take_profit','exit_time','exit_index','exit_price','exit_reason','exit_at_open']
    return pd.DataFrame(ledger,columns=cols),pd.DataFrame(moments)
