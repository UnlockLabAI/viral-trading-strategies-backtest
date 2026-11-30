"""E1: weekday gaps for RTH stocks; original 72h rule everywhere else."""
import numpy as np
from .bars import utc_index,NY,MINUTE

STOCKS=('TSLA','NVDA','QQQ','SPY','AAPL','MSFT','AMZN')

def gap_after(minutes,symbol):
    t=utc_index(minutes.timestamp);ns=t.asi8
    candidates=np.flatnonzero(np.diff(ns)>72*60*MINUTE)
    if symbol in STOCKS and len(candidates):
        local=t.tz_convert(NY)
        a=np.array(local[candidates].strftime('%Y-%m-%d'),dtype='datetime64[D]')
        b=np.array(local[candidates+1].strftime('%Y-%m-%d'),dtype='datetime64[D]')
        candidates=candidates[np.busday_count(a+1,b)>=3]
    result=set(candidates)
    if 'segment' in minutes:result.update(np.flatnonzero(np.diff(minutes.segment.to_numpy())!=0))
    return result
