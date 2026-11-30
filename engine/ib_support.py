"""S16 timestamp-only quality and administrative boundaries; quotes are retained."""
import numpy as np
import pandas as pd

IB_ENTRY_SESSION=dict(start='10:30',end='15:00',zone='America/New_York',weekdays=True)

def prepare_ib_minutes(minutes,close_clock=900):
    if close_clock not in (900,960):raise ValueError('S16 only specifies15:00 or16:00 close')
    f=minutes.copy().reset_index(drop=True);t=pd.DatetimeIndex(f.timestamp).as_unit('ns')
    ny=t.tz_convert('America/New_York');days=np.asarray(ny.strftime('%Y-%m-%d'))
    clock=np.asarray(ny.hour)*60+np.asarray(ny.minute);week=np.asarray(ny.dayofweek)<5
    endpoints=set(days[week&(clock==close_clock-1)])
    present=np.isin(days,list(endpoints))
    if 'signal_day' not in f:f['signal_day']=True
    f['signal_day']=f.signal_day.to_numpy(bool)&present
    restored=np.zeros(len(f),bool)
    if len(f)>1:
        restored[1:]=(np.diff(t.asi8)>60_000_000_000)&(days[1:]==days[:-1])&week[1:]&(clock[:-1]>=570)&(clock[1:]<close_clock)
    f['ib_gap_restore']=restored;f['ib_segment']=np.cumsum(restored,dtype=np.int32)
    f['ib_decision_window']=week&(clock>=570)&(clock<900)
    observed=set(days[week&(clock>=570)&(clock<close_clock)])
    f.attrs['IB_quality']=dict(close_clock=close_clock,observed_weekday_sessions=len(observed),
        missing_required_endpoint_days=len(observed-endpoints),required_endpoint_minute=close_clock-1,
        intraday_restore_boundaries=int(restored.sum()),offline_endpoint_filter=True)
    return f
