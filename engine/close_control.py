"""E3 extension for actual RTH last-minute-close exits only."""
import numpy as np
from .bars import utc_index,NY,session_mask,MINUTE
from .random_control import SEED

def close_exit_profile(minutes,trades):
    t=utc_index(minutes.timestamp)
    days=t.tz_convert(NY).strftime('%Y-%m-%d')
    last=np.r_[np.flatnonzero(days[:-1]!=days[1:]),len(t)-1]
    flags=np.zeros(len(trades),dtype=bool)
    for k,r in enumerate(trades.itertuples(index=False)):
        i=int(r.exit_index)
        flags[k]=(not r.exit_at_open and i in last and
                  r.exit_price==minutes.close.iloc[i] and
                  r.exit_time==t[i]+__import__('pandas').Timedelta(minutes=1))
    return flags,last

def matched_close_distribution(minutes,trades,repetitions=1000,seed=SEED,cost_bps=0.,entry_session=None,eligible_mask=None,symbol=None):
    t=utc_index(minutes.timestamp).asi8;op=minutes.open.to_numpy(float)
    from .control_boundaries import labels,same_segment
    segments=labels(minutes,symbol)
    flags,last=close_exit_profile(minutes,trades)
    ends=t[last]+MINUTE;cp=minutes.close.to_numpy(float)[last]
    mask=np.ones(len(t),bool) if entry_session is None else session_mask(minutes.timestamp,**entry_session)
    if eligible_mask is not None:mask &= eligible_mask
    candidates=np.flatnonzero(mask);rng=np.random.default_rng(seed);total=np.zeros(repetitions);pools={}
    for k,r in enumerate(trades.itertuples(index=False)):
        duration=int(round(r.hold_minutes*MINUTE));key=(duration,bool(flags[k]))
        times,prices=(ends,cp) if flags[k] else (t,op)
        if key not in pools:
            due=t[candidates]+duration;ix=np.searchsorted(times,due);safe=np.minimum(ix,len(times)-1)
            valid=(ix<len(times))&(times[safe]==due)
            endpoint_indices=last[safe] if flags[k] else safe
            valid=same_segment(minutes,segments,candidates,endpoint_indices,valid)
            pool=candidates[valid]
            if not len(pool):raise ValueError(f'exact-duration pool empty: {duration/MINUTE} minutes; last_close={flags[k]}')
            pools[key]=pool
        pool=pools[key];entry=pool[(rng.random(repetitions)*len(pool)).astype(np.int64)]
        ix=np.searchsorted(times,t[entry]+duration)
        total+=r.direction*(prices[ix]/op[entry]-1)-cost_bps/10000
    return total/len(trades)
