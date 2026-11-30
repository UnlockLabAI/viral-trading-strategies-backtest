"""Additive E3 null for new strategies: last-session C endpoints plus ordinary O.
Only C-endpoint trades get a direct valid pool. Normal trades use the original
conditional-uniform rejection algorithm, avoiding huge per-duration caches.
One fixed RNG20261124, directions/durations unchanged; E6 applies to both types.
"""
import numpy as np
import pandas as pd
from engine.bars import utc_index,session_mask,NY,MINUTE
from engine.control_boundaries import labels,same_segment

def profile_c(minutes,trades,day_end_hour=0):
    t=utc_index(minutes.timestamp);wall=t.tz_convert(NY).tz_localize(None)
    day=(wall-pd.Timedelta(hours=day_end_hour)).normalize().asi8
    last=np.r_[np.flatnonzero(np.diff(day)!=0),len(t)-1]
    endpoint=set(last.tolist());cp=minutes.close.to_numpy(float)
    flags=np.zeros(len(trades),dtype=bool)
    for j,r in enumerate(trades.itertuples(index=False)):
        i=int(r.exit_index)
        flags[j]=not r.exit_at_open and i in endpoint and r.exit_price==cp[i] and pd.Timestamp(r.exit_time)==t[i]+pd.Timedelta(minutes=1)
    return flags,last

def distribution_c(minutes,trades,repetitions=1000,seed=20261124,cost_bps=0.,entry_session=None,
                   eligible_mask=None,symbol=None,day_end_hour=0,entry_mask=None):
    flags,last=profile_c(minutes,trades,day_end_hour)
    if not flags.any():
        from engine.random_control import matched_distribution
        local=minutes.copy(deep=False);local.attrs.pop('batch_c_close_enabled',None)
        try:return matched_distribution(local,trades,repetitions,seed,cost_bps,entry_session,eligible_mask,symbol,entry_mask=entry_mask),flags
        finally:minutes.attrs['E6_rejected_proposals']=local.attrs.get('E6_rejected_proposals',0)
    ts=utc_index(minutes.timestamp).asi8;op=minutes.open.to_numpy(float);cp=minutes.close.to_numpy(float)
    allowed=np.ones(len(ts),bool) if entry_session is None else session_mask(minutes.timestamp,**entry_session)
    if eligible_mask is not None:allowed &= eligible_mask
    window=entry_mask if entry_mask is not None else trades.attrs.get('batch_c_entry_mask')
    if window is not None:allowed &= window
    candidates=np.flatnonzero(allowed)
    if not len(candidates):raise ValueError('E3: no eligible entry quote')
    segments=labels(minutes,symbol);rng=np.random.default_rng(seed);total=np.zeros(repetitions)
    normal=trades.loc[~flags];duration=np.rint(normal.hold_minutes.to_numpy(float)*MINUTE).astype(np.int64)
    direction=normal.direction.to_numpy(float)
    if (duration<0).any():raise ValueError('negative duration')
    if len(normal):
        counts=np.searchsorted(ts[candidates],ts[-1]-duration,side='right')
        if (counts==0).any():raise ValueError('E3: ordinary O duration has no entry candidate')
        for begin in range(0,repetitions,64):
            count=min(64,repetitions-begin);shape=(count,len(normal))
            entry=candidates[(rng.random(shape)*counts).astype(np.int64)]
            due=ts[entry]+duration;ex=np.searchsorted(ts,due);safe=np.minimum(ex,len(ts)-1)
            valid=same_segment(minutes,segments,entry,ex,(ex<len(ts))&(ts[safe]==due))
            attempts=0
            while not valid.all():
                a,b=np.where(~valid)
                entry[a,b]=candidates[(rng.random(len(a))*counts[b]).astype(np.int64)]
                due=ts[entry[a,b]]+duration[b];ex[a,b]=np.searchsorted(ts,due);safe=np.minimum(ex[a,b],len(ts)-1)
                valid[a,b]=same_segment(minutes,segments,entry[a,b],ex[a,b],(ex[a,b]<len(ts))&(ts[safe]==due))
                attempts+=1
                if attempts>500:
                    for col in np.unique(np.where(~valid)[1]):
                        targets=ts[candidates]+duration[col];ix=np.searchsorted(ts,targets);safe=np.minimum(ix,len(ts)-1)
                        good=same_segment(minutes,segments,candidates,ix,(ix<len(ts))&(ts[safe]==targets))
                        pool=candidates[good]
                        if not len(pool):raise ValueError('E3/E6: empty ordinary O duration pool '+str(duration[col]/MINUTE))
                        rows=np.flatnonzero(~valid[:,col]);entry[rows,col]=pool[(rng.random(len(rows))*len(pool)).astype(int)]
                        ex[rows,col]=np.searchsorted(ts,ts[entry[rows,col]]+duration[col]);valid[rows,col]=True
            total[begin:begin+count]=(direction*(op[ex]/op[entry]-1)).sum(axis=1)
    ends=ts[last]+MINUTE;pools={}
    for r in trades.loc[flags].itertuples(index=False):
        duration=int(round(r.hold_minutes*MINUTE))
        if duration<0:raise ValueError('negative duration')
        if duration not in pools:
            targets=ts[candidates]+duration;ix=np.searchsorted(ends,targets);safe=np.minimum(ix,len(ends)-1)
            good=same_segment(minutes,segments,candidates,last[safe],(ix<len(ends))&(ends[safe]==targets))
            pool=candidates[good]
            if not len(pool):raise ValueError('E3/E6: empty last-session-C exact duration pool '+str(duration/MINUTE))
            pools[duration]=pool
        pool=pools[duration];entry=pool[(rng.random(repetitions)*len(pool)).astype(int)]
        ex=np.searchsorted(ends,ts[entry]+duration)
        total+=r.direction*(cp[last[ex]]/op[entry]-1)
    minutes.attrs['E3_C_pool_sizes']={str(k/MINUTE):len(v) for k,v in pools.items()}
    return total/len(trades)-cost_bps/10000,flags
