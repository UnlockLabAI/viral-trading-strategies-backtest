"""Exact matched direction/duration random-entry null, fixed seed, no lookahead trading."""
import numpy as np
import pandas as pd
from .bars import utc_index, session_mask, MINUTE

SEED = 20261124


def matched_distribution(minutes,trades,repetitions=1000,seed=SEED,cost_bps=0.,entry_session=None,eligible_mask=None,symbol=None,entry_mask=None):
    if minutes.attrs.get('batch_c_close_enabled',False):
        from .close_endpoint_c import distribution_c
        return distribution_c(minutes,trades,repetitions,seed,cost_bps,entry_session,eligible_mask,symbol,minutes.attrs.get('batch_c_close_day_end',0),entry_mask=entry_mask)[0]
    if entry_mask is not None or 'batch_c_entry_mask' in trades.attrs:
        from .masked_control_c import masked_distribution
        return masked_distribution(False,minutes,trades,repetitions,seed,cost_bps,entry_session,eligible_mask,symbol,entry_mask if entry_mask is not None else trades.attrs['batch_c_entry_mask'])
    if len(trades) == 0:
        return np.full(repetitions,np.nan)
    t = utc_index(minutes.timestamp).asi8
    from .control_boundaries import labels,same_segment
    segments=labels(minutes,symbol)
    prices = minutes.open.to_numpy(dtype=float)
    eligible = np.ones(len(t),dtype=bool) if entry_session is None else session_mask(minutes.timestamp,**entry_session)
    if eligible_mask is not None:
        eligible &= eligible_mask
    candidates = np.flatnonzero(eligible)
    durations = np.rint(trades.hold_minutes.to_numpy(dtype=float)*MINUTE).astype(np.int64)
    if (durations < 0).any():
        raise ValueError('negative holding duration')
    directions = trades.direction.to_numpy(dtype=float)
    counts = np.searchsorted(t[candidates],t[-1]-durations,side='right')
    if (counts==0).any():
        raise ValueError('no matched entry candidate')
    rng = np.random.default_rng(seed)
    result = np.empty(repetitions)
    for start in range(0,repetitions,64):
        count = min(64,repetitions-start)
        shape = (count,len(trades))
        picks = (rng.random(shape)*counts).astype(np.int64)
        entry = candidates[picks]
        due = t[entry]+durations
        exit_ = np.searchsorted(t,due)
        valid = (exit_ < len(t))
        valid &= t[np.minimum(exit_,len(t)-1)] == due
        valid=same_segment(minutes,segments,entry,exit_,valid)
        attempts = 0
        while not valid.all():
            rows,cols = np.where(~valid)
            entry[rows,cols] = candidates[(rng.random(len(rows))*counts[cols]).astype(np.int64)]
            due[rows,cols] = t[entry[rows,cols]]+durations[cols]
            exit_[rows,cols] = np.searchsorted(t,due[rows,cols])
            safe = np.minimum(exit_[rows,cols],len(t)-1)
            valid[rows,cols] = same_segment(minutes,segments,entry[rows,cols],exit_[rows,cols],
                (exit_[rows,cols]<len(t)) & (t[safe]==due[rows,cols]))
            attempts += 1
            if attempts > 500:
                raise RuntimeError('cannot sample exact matched durations; do not alter durations silently')
        net = directions*(prices[exit_]/prices[entry]-1)-cost_bps/10000
        result[start:start+count] = net.mean(axis=1)
    return result


def percentile(actual,distribution):
    d = np.asarray(distribution,dtype=float)
    if not np.isfinite(actual) or not np.isfinite(d).all():
        return float('nan')
    return float(100*(np.sum(d<actual)+0.5*np.sum(d==actual))/len(d))


def matched_distribution_exact(minutes,trades,repetitions=1000,seed=SEED,cost_bps=0.,entry_session=None,eligible_mask=None,symbol=None,entry_mask=None):
    """Same conditional-uniform null, direct valid-pool sampling when rejection is slow.

    Fixed row order, seed, directions and wall-clock durations. A genuinely empty
    endpoint pool raises rather than moving the deadline or fabricating a price.
    Original default sampler and its eight acceptance groups are unchanged.
    """
    if minutes.attrs.get('batch_c_close_enabled',False):
        from .close_endpoint_c import distribution_c
        return distribution_c(minutes,trades,repetitions,seed,cost_bps,entry_session,eligible_mask,symbol,minutes.attrs.get('batch_c_close_day_end',0),entry_mask=entry_mask)[0]
    if entry_mask is not None or 'batch_c_entry_mask' in trades.attrs:
        from .masked_control_c import masked_distribution
        return masked_distribution(True,minutes,trades,repetitions,seed,cost_bps,entry_session,eligible_mask,symbol,entry_mask if entry_mask is not None else trades.attrs['batch_c_entry_mask'])
    if len(trades)==0:return np.full(repetitions,np.nan)
    t=utc_index(minutes.timestamp).asi8;prices=minutes.open.to_numpy(dtype=float)
    from .control_boundaries import labels,same_segment
    segments=labels(minutes,symbol)
    mask=np.ones(len(t),dtype=bool) if entry_session is None else session_mask(minutes.timestamp,**entry_session)
    if eligible_mask is not None:mask &= eligible_mask
    candidates=np.flatnonzero(mask);pools={};rng=np.random.default_rng(seed);total=np.zeros(repetitions)
    for trade in trades.itertuples(index=False):
        duration=int(round(trade.hold_minutes*MINUTE))
        if duration not in pools:
            due=t[candidates]+duration;exit_=np.searchsorted(t,due)
            safe=np.minimum(exit_,len(t)-1);valid=(exit_<len(t))&(t[safe]==due)
            valid=same_segment(minutes,segments,candidates,exit_,valid)
            pool=candidates[valid]
            if len(pool)==0:raise ValueError(f'exact-duration pool empty (E6 administrative boundaries): {duration/MINUTE} minutes')
            pools[duration]=pool.astype(np.int32)
        pool=pools[duration];entry=pool[(rng.random(repetitions)*len(pool)).astype(np.int64)]
        exit_=np.searchsorted(t,t[entry]+duration)
        total += trade.direction*(prices[exit_]/prices[entry]-1)-cost_bps/10000
    return total/len(trades)
