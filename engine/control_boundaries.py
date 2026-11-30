"""E6: random pairs inherit the real strategy's administrative boundaries."""
import numpy as np
from .gaps import gap_after

def labels(minutes,symbol=None):
    cuts=gap_after(minutes,symbol)
    # BEGIN STRATEGY S16_CONTROL_BOUNDARIES
    if 'ib_segment' in minutes:
        cuts = cuts | set(np.flatnonzero(np.diff(minutes.ib_segment.to_numpy()) != 0))
    # END STRATEGY S16_CONTROL_BOUNDARIES
    out=np.zeros(len(minutes),dtype=np.int32)
    if cuts:
        out[np.array(sorted(cuts),dtype=int)+1]=1
        out=np.cumsum(out)
    return out

def same_segment(minutes,segments,entry,exit_,endpoint_valid):
    safe=np.minimum(exit_,len(segments)-1)
    blocked=endpoint_valid & (segments[entry]!=segments[safe])
    # Count actual candidate examinations rejected, including retries. This is
    # a control sampling counter, never a count of real trades altered.
    minutes.attrs['E6_rejected_proposals']=minutes.attrs.get('E6_rejected_proposals',0)+int(blocked.sum())
    return endpoint_valid & ~blocked
