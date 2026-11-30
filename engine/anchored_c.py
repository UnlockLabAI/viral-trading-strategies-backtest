"""New exact elapsed H4 range anchors; historical resample grids are untouched."""
import numpy as np
import pandas as pd
from .bars import NY,MINUTE,utc_index

def first_four_bounds(day,hour):
    day=pd.Timestamp(day).tz_localize(None).normalize()
    a=(day+pd.Timedelta(hours=hour)).tz_localize(NY,ambiguous=True).tz_convert('UTC')
    b=a+pd.Timedelta(hours=4)
    c=(day+pd.Timedelta(days=1,hours=17 if hour==17 else 0)).tz_localize(NY).tz_convert('UTC')
    return a,b,c

def first_four_ranges(f,hour):
    ts=utc_index(f.timestamp);wall=ts.tz_convert(NY).tz_localize(None)
    ds=(wall-pd.Timedelta(hours=17)).normalize() if hour==17 else wall.normalize()
    unique,codes=np.unique(ds.to_numpy(),return_inverse=True)
    starts=np.array([first_four_bounds(d,hour)[0].value for d in unique],dtype=np.int64)
    a=starts[codes];chosen=(ts.asi8>=a)&(ts.asi8<a+240*MINUTE)
    p=f.loc[chosen].assign(anchor=a[chosen]).groupby('anchor',sort=True).agg(
        open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),
        minute_count=('close','size'),first_minute=('timestamp','first'),last_minute=('timestamp','last'))
    p['open_time']=pd.to_datetime(p.index,utc=True);p['close_time']=p.open_time+pd.Timedelta(hours=4)
    p['expected_minutes']=240;p['complete_coverage']=p.minute_count==240
    p=p.loc[p.close_time<=ts[-1]+pd.Timedelta(minutes=1)]
    return p.reset_index(drop=True)

