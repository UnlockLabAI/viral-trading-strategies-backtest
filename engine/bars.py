"""Half-open bars [open_time, close_time); availability is close_time, never label_time."""
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import numpy as np
import pandas as pd
from .data import OHLC

try:
    NY = ZoneInfo('America/New_York')
    LONDON = ZoneInfo('Europe/London')
    TZ_BACKEND = 'stdlib zoneinfo'
except ZoneInfoNotFoundError:
    NY, LONDON = 'America/New_York', 'Europe/London'
    # pandas may use its installed timezone provider if the stdlib database is absent.
    pd.Timestamp('2025-01-01', tz=NY)
    pd.Timestamp('2025-01-01', tz=LONDON)
    TZ_BACKEND = 'pandas timezone fallback (zoneinfo database unavailable)'

FREQUENCIES = {'1min':1, '5min':5, '15min':15, '30min':30, '1h':60, '3h':180, '4h':240, '1D':1440}
MINUTE = 60 * 10**9


def utc_index(values):
    return pd.DatetimeIndex(values).tz_convert('UTC').as_unit('ns')


def session_mask(values, start='09:30', end='16:00', zone=NY, weekdays=True):
    """Entry filter, start inclusive/end exclusive; supports sessions crossing midnight."""
    local = utc_index(values).tz_convert(zone)
    clock = np.asarray(local.hour)*60 + np.asarray(local.minute)
    def hm(x):
        h, m = map(int, x.split(':'))
        if not 0 <= h <= 24 or not 0 <= m < 60 or (h == 24 and m):
            raise ValueError(x)
        return h*60+m
    a, b = hm(start), hm(end)
    mask = ((clock >= a) & (clock < b)) if a < b else ((clock >= a) | (clock < b))
    if a == b:
        mask = np.ones(len(clock), dtype=bool)
    if weekdays:
        mask &= np.asarray(local.dayofweek) < 5
    return mask


def _daily_anchors(t, mode):
    if mode == 'utc0':
        naive = t.tz_localize(None).normalize()
        a = naive.tz_localize('UTC')
        b = (naive+pd.Timedelta(days=1)).tz_localize('UTC')
    else:
        local = t.tz_convert(NY).tz_localize(None)
        offset = pd.Timedelta(hours=17) if mode == 'ny17' else pd.Timedelta(hours=9, minutes=30)
        dates = (local-offset).normalize() if mode == 'ny17' else local.normalize()
        # Localize the calendar anchor independently on each day: never add 24 UTC hours.
        unique, codes = np.unique(dates.to_numpy(), return_inverse=True)
        days = pd.DatetimeIndex(unique)
        au = (days+offset).tz_localize(NY).tz_convert('UTC').as_unit('ns').asi8
        if mode == 'ny_session':
            bu = (days+pd.Timedelta(hours=16)).tz_localize(NY).tz_convert('UTC').as_unit('ns').asi8
        else:
            bu = (days+pd.Timedelta(days=1)+offset).tz_localize(NY).tz_convert('UTC').as_unit('ns').asi8
        return au[codes], bu[codes]
    return a.as_unit('ns').asi8, b.as_unit('ns').asi8


def resample(minutes, timeframe='1h', day_mode='ny17', completed_only=True):
    if timeframe=='4h_utc01':return resample_utc_anchored(minutes,240,60,completed_only)
    if timeframe not in FREQUENCIES or day_mode not in ('ny17', 'utc0', 'ny_session'):
        raise ValueError((timeframe, day_mode))
    if len(minutes) == 0:
        raise ValueError('empty minutes')
    frame = minutes
    if day_mode == 'ny_session':
        frame = frame.loc[session_mask(frame.timestamp)]
    if frame.empty:
        raise ValueError('no minutes in selected session')
    t = utc_index(frame.timestamp)
    ts = t.asi8
    duration = FREQUENCIES[timeframe]*MINUTE
    if timeframe in ('4h','1D') or day_mode == 'ny_session':
        anchor, boundary = _daily_anchors(t, day_mode)
        starts = anchor if timeframe == '1D' else anchor + ((ts-anchor)//duration)*duration
        ends = boundary if timeframe == '1D' else np.minimum(starts+duration, boundary)
    else:
        starts = (ts//duration)*duration
        ends = starts+duration
    # Consecutive groups are much cheaper than a multi-million-row object groupby.
    first = np.r_[0, np.flatnonzero(np.diff(starts))+1]
    last = np.r_[first[1:]-1, len(ts)-1]
    prices = frame[OHLC].to_numpy(dtype=float)
    result = pd.DataFrame({
        'open_time': pd.to_datetime(starts[first], utc=True),
        'close_time': pd.to_datetime(ends[first], utc=True),
        'first_minute': pd.to_datetime(ts[first], utc=True),
        'last_minute': pd.to_datetime(ts[last], utc=True),
        'open': prices[first,0], 'high':np.maximum.reduceat(prices[:,1],first),
        'low':np.minimum.reduceat(prices[:,2],first), 'close':prices[last,3],
        'minute_count': last-first+1,
        'expected_minutes': (ends[first]-starts[first])//MINUTE,
    })
    result['complete_coverage'] = result.minute_count == result.expected_minutes
    # A closing boundary later than the last observed minute-close has not happened yet.
    if completed_only:
        result = result.loc[result.close_time <= t[-1]+pd.Timedelta(minutes=1)]
    return result.reset_index(drop=True)


# Batch B addition: dedicated UTC01 H4 path, original resample body above intact.
def resample_utc_anchored(minutes,width=240,anchor_minute=60,completed_only=True):
    if len(minutes)==0:raise ValueError('empty minutes')
    t=utc_index(minutes.timestamp);ts=t.asi8;duration=width*MINUTE;offset=anchor_minute*MINUTE
    starts=((ts-offset)//duration)*duration+offset;ends=starts+duration
    first=np.r_[0,np.flatnonzero(np.diff(starts))+1];last=np.r_[first[1:]-1,len(ts)-1]
    prices=minutes[OHLC].to_numpy(dtype=float)
    out=pd.DataFrame(dict(open_time=pd.to_datetime(starts[first],utc=True),close_time=pd.to_datetime(ends[first],utc=True),
        first_minute=pd.to_datetime(ts[first],utc=True),last_minute=pd.to_datetime(ts[last],utc=True),
        open=prices[first,0],high=np.maximum.reduceat(prices[:,1],first),low=np.minimum.reduceat(prices[:,2],first),
        close=prices[last,3],minute_count=last-first+1,expected_minutes=np.full(len(first),width,dtype=int)))
    out['complete_coverage']=out.minute_count==width
    if completed_only:out=out.loc[out.close_time<=t[-1]+pd.Timedelta(minutes=1)]
    return out.reset_index(drop=True)

