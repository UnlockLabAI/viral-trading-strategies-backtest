"""S16 null: actual session-C endpoints, exact duration, same daily/gap boundaries.

Ordinary exits retain the frozen open-price null convention. An O endpoint may
end exactly at a restored quote, as the real data-gap administrative exit does;
it may never continue beyond that first administrative boundary. C endpoints
are after that quote and do not get the boundary-opening exception.
"""
from collections import OrderedDict
import numpy as np
import pandas as pd
from .ib_support import IB_ENTRY_SESSION,prepare_ib_minutes
from .bars import utc_index,session_mask,MINUTE
from .control_boundaries import labels
from .random_control import SEED

def matched_ib_distribution(minutes,trades,repetitions=1000,seed=SEED,close_clock=900):
    if not len(trades):return np.full(repetitions,np.nan)
    f=minutes if 'ib_gap_restore' in minutes else prepare_ib_minutes(minutes,close_clock)
    t=utc_index(f.timestamp);ns=t.asi8;ny=t.tz_convert('America/New_York')
    clock=np.asarray(ny.hour)*60+np.asarray(ny.minute)
    eligible=session_mask(t,**IB_ENTRY_SESSION)&f.signal_day.to_numpy(bool)
    candidates=np.flatnonzero(eligible);segments=labels(f,trades.attrs.get('symbol'))
    restored=f.ib_gap_restore.to_numpy(bool)
    day=ny.tz_localize(None).normalize();unique,codes=np.unique(day.to_numpy(),return_inverse=True)
    deadlines=(pd.DatetimeIndex(unique)+pd.Timedelta(minutes=close_clock)).tz_localize('America/New_York').tz_convert('UTC').as_unit('ns').asi8[codes]
    last=np.flatnonzero((clock==close_clock-1)&(np.asarray(ny.dayofweek)<5))
    ends=ns[last]+MINUTE;op=f.open.to_numpy(float);cl=f.close.to_numpy(float)
    rng=np.random.default_rng(seed);total=np.zeros(repetitions);cache=OrderedDict();cache_bytes=0
    for r in trades.itertuples(index=False):
        duration=int(round(r.hold_minutes*MINUTE));is_close=r.exit_reason=='session_close';key=(duration,is_close)
        if key in cache:
            pool=cache.pop(key);cache[key]=pool
        else:
            due=ns[candidates]+duration;times=ends if is_close else ns
            ix=np.searchsorted(times,due);safe=np.minimum(ix,len(times)-1)
            exists=(ix<len(times))&(times[safe]==due)
            end_index=last[safe] if is_close else safe
            exit_segment=segments[end_index].copy()
            if not is_close:exit_segment-=restored[end_index].astype(int)
            same=segments[candidates]==exit_segment;within=due<=deadlines[candidates]
            f.attrs['E6_rejected_proposals']=f.attrs.get('E6_rejected_proposals',0)+int((exists&(~same|~within)).sum())
            pool=candidates[exists&same&within].astype(np.int32)
            if not len(pool):raise ValueError(f'S16 exact pool empty: duration={duration/MINUTE}, close_endpoint={is_close}')
            while cache and cache_bytes+pool.nbytes>64_000_000:
                _,old=cache.popitem(last=False);cache_bytes-=old.nbytes
            cache[key]=pool;cache_bytes+=pool.nbytes
        entry=pool[(rng.random(repetitions)*len(pool)).astype(np.int64)]
        due=ns[entry]+duration
        if is_close:exit_price=cl[last[np.searchsorted(ends,due)]]
        else:exit_price=op[np.searchsorted(ns,due)]
        total+=r.direction*(exit_price/op[entry]-1)
    return total/len(trades)
