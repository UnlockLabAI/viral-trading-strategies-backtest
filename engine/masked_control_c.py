"""Opt-in dynamic entry calendar shared by execution and matched random controls."""
import numpy as np

def masked_distribution(exact,minutes,trades,repetitions,seed,cost_bps,entry_session,eligible_mask,symbol,entry_mask):
    from .random_control import matched_distribution,matched_distribution_exact
    window=np.asarray(entry_mask,dtype=bool)
    assert len(window)==len(minutes)
    eligible=window if eligible_mask is None else window&eligible_mask
    local=minutes.copy(deep=False)
    local.attrs.pop('batch_c_entry_mask',None)
    local_trades=trades.copy(deep=False);local_trades.attrs.pop('batch_c_entry_mask',None)
    fn=matched_distribution_exact if exact else matched_distribution
    try:return fn(local,local_trades,repetitions,seed,cost_bps,entry_session,eligible,symbol)
    finally:minutes.attrs['E6_rejected_proposals']=local.attrs.get('E6_rejected_proposals',0)

