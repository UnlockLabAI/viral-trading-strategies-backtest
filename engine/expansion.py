"""V2 data processing. Source allow-list lives in safety.py; no directory discovery."""
import json
import time
import numpy as np
import pandas as pd
from .data import load, read_source, file_sha, OHLC, CACHE, validate
from .safety import ROOT, SOURCES
from .bars import NY, session_mask, utc_index, MINUTE

STOCKS = ('TSLA','NVDA','QQQ','AAPL','MSFT','AMZN','SPY')
BAD_DAYS = {'TSLA':['2020-12-18'],'NVDA':['2022-03-04'],
    'AMZN':['2020-10-16','2023-12-20'],'SPY':['2025-04-09']}
KNOWN_SPLITS = {'TSLA':{'2020-08-31':5,'2022-08-25':3},
    'NVDA':{'2021-07-20':4,'2024-06-10':10},'AAPL':{'2020-08-31':4},'AMZN':{'2022-06-06':20}}
CROSSES = {'EURGBP':('EURUSD','GBPUSD','divide'), 'GBPJPY':('GBPUSD','USDJPY','multiply'),
    'AUDJPY':('AUDUSD','USDJPY','multiply')}

def dates(frame):
    return utc_index(frame.timestamp).tz_convert(NY).strftime('%Y-%m-%d')

def exclude_dates(frame, symbol):
    ds=dates(frame)
    keep=~np.isin(ds,BAD_DAYS.get(symbol,[]))
    if symbol in ('TSLA','NVDA'):
        keep &= ds <= '2026-06-02'
    return frame.loc[keep].reset_index(drop=True)

def adjust_splits(frame, symbol):
    """C2/E5: fixed D81 event dates only; two eligible RTH days (>=371)."""
    frame=frame.copy()
    ds=dates(frame)
    daily=frame.assign(day=ds).groupby('day',sort=True).agg(
        open=('open','first'),close=('close','last'),n=('close','size'))
    rows=[]
    frame['segment']=0
    for i in range(1,len(daily)):
        d=daily.index[i]; prev=daily.iloc[i-1]; cur=daily.iloc[i]
        if d not in KNOWN_SPLITS.get(symbol,{}):continue
        prior=daily.iloc[:i].loc[daily.iloc[:i].n>=371]
        previous_date=prior.index[-1] if len(prior) else daily.index[i-1]
        if len(prior):prev=prior.iloc[-1]
        r=float(prev.close/cur.open)
        full=prev.n>=371 and cur.n>=371
        factor=float(cur.open/prev.close) if full else None
        before=ds<d
        if full:
            frame.loc[before,OHLC] *= factor
        else:
            frame.loc[~before,'segment'] += 1
        if 'price_factor' not in frame:
            frame['price_factor']=1.
        if full:
            frame.loc[before,'price_factor'] *= factor
        rows.append(dict(symbol=symbol,date=d,integer_ratio=KNOWN_SPLITS[symbol][d],observed_ratio=r,
            factor=factor,previous_date=previous_date,known_date_match=d in KNOWN_SPLITS.get(symbol,{}),
            adjustment='continuous' if full else 'administrative_exit_and_indicator_reset',
            previous_minutes=int(prev.n),split_day_minutes=int(cur.n)))
    expected={d for d in KNOWN_SPLITS.get(symbol,{}) if daily.index[0]<=d<=daily.index[-1]}
    found={r['date'] for r in rows}
    if not expected.issubset(found):
        # An absent event day still separates the next visible segment.
        for d in sorted(expected-found):
            frame.loc[ds>=d,'segment']+=1
            rows.append(dict(symbol=symbol,date=d,factor=None,known_date_match=True,
                adjustment='administrative_exit_and_indicator_reset',previous_minutes=0,split_day_minutes=0))
    if 'price_factor' not in frame:
        frame['price_factor']=1.
    return frame,rows

def stock_quality(frame):
    """E5: daily sample gate; bucket coverage remains strict in core/bars."""
    ds=dates(frame);counts=pd.Series(ds).value_counts()
    return frame.loc[pd.Index(ds).isin(counts[counts>=371].index)].reset_index(drop=True)

def synthesize(left,right,operation):
    a=left[['timestamp','close']].merge(right[['timestamp','close']],on='timestamp',how='inner',
        suffixes=('_a','_b'),validate='one_to_one')
    p=a.close_a/a.close_b if operation=='divide' else a.close_a*a.close_b
    good=np.isfinite(p)&(p>0)
    out=pd.DataFrame({'timestamp':a.loc[good,'timestamp'],**{c:p[good] for c in OHLC}})
    return out.reset_index(drop=True)

def prepare_new():
    CACHE.mkdir(exist_ok=True)
    quality=ROOT/'data_quality';quality.mkdir(exist_ok=True)
    splits=[]; records=[];jumps=[]
    # E5/C2 invalidate old stock caches. All other price paths stay read-only.
    for symbol in STOCKS:
        started=time.perf_counter()
        dest=CACHE/f'{symbol}_M1.parquet'
        if dest.exists():
            print('CACHE_EXISTS',symbol,flush=True);continue
        source=SOURCES[symbol][0]
        stat=source.stat(); digest=file_sha(source)
        frame,dropped=read_source(source)
        raw=len(frame);session_removed=0
        if symbol in STOCKS:
            mask=session_mask(frame.timestamp)
            session_removed=int((~mask).sum());frame=frame.loc[mask].reset_index(drop=True)
            allcounts=pd.Series(dates(frame)).value_counts()
            frame=exclude_dates(frame,symbol)
            rawdaily=frame.assign(day=dates(frame)).groupby('day',sort=True).agg(open=('open','first'),close=('close','last'))
            for j in range(1,len(rawdaily)):
                day=rawdaily.index[j];ratio=float(rawdaily.open.iloc[j]/rawdaily.close.iloc[j-1])
                if day not in KNOWN_SPLITS.get(symbol,{}) and (ratio>1.8 or ratio<.55):
                    jumps.append(dict(symbol=symbol,date=day,previous_date=rawdaily.index[j-1],overnight_ratio=ratio,action='report_only'))
            frame,events=adjust_splits(frame,symbol);splits.extend(events)
            ds=dates(frame)
            counts=pd.Series(ds).value_counts()
            complete=pd.Index(ds).isin(counts[counts>=371].index)
            daytable=pd.DataFrame({'date':allcounts.index,'valid_minutes':allcounts.values,'required':371})
            daytable['fixed_exclusion']=~daytable.date.isin(counts.index)
            daytable['signal_day']=(daytable.valid_minutes>=371)&~daytable.fixed_exclusion
            daytable.sort_values('date').to_csv(quality/f'{symbol}_days.csv',index=False)
            # Save only excluded mornings for independent coverage enumeration,
            # never feed these minutes into the scored sample.
            rejected=counts[counts<371].index
            morning=frame.loc[pd.Index(dates(frame)).isin(rejected)&session_mask(frame.timestamp,end='11:30')]
            morning.to_parquet(quality/f'{symbol}_excluded_mornings.parquet',index=False,compression='zstd')
            # Entire incomplete stock days are excluded, including protective executions.
            frame=frame.loc[complete].reset_index(drop=True)
        validate(frame)
        frame.to_parquet(dest,index=False,compression='zstd')
        records.append(dict(symbol=symbol,source=str(source),sha256=digest,source_bytes=stat.st_size,
            source_mtime_ns=stat.st_mtime_ns,all_empty=dropped,raw_valid=raw,session_removed=session_removed,
            final_minutes=len(frame),excluded_valid_minutes=raw-len(frame),seconds=time.perf_counter()-started))
        print('PREPARED',symbol,len(frame),round(time.perf_counter()-started,2),flush=True)
    if records:
        pd.DataFrame(records).to_csv(quality/'sources.csv',index=False)
        pd.DataFrame(splits).to_csv(quality/'splits.csv',index=False)
        pd.DataFrame(jumps,columns=['symbol','date','previous_date','overnight_ratio','action']).to_csv(quality/'unlisted_overnight_jumps.csv',index=False)
    total=sum(p.stat().st_size for p in CACHE.glob('*') if p.is_file())
    assert total<=2_000_000_000,total
    (quality/'cache_bytes.json').write_text(json.dumps({'bytes':total}),encoding='utf-8')

def prepare_minutes(row):
    """Quality flags do not remove cryptocurrency quotes needed for existing exits."""
    symbol=row['品种'];f=load(symbol)
    a=pd.Timestamp(row['起始日期'],tz='UTC');b=pd.Timestamp(row['截止日期'],tz='UTC')+pd.Timedelta(days=1)
    f=f.loc[(f.timestamp>=a)&(f.timestamp<b)].reset_index(drop=True).copy()
    if symbol in STOCKS:f=stock_quality(f)
    f['signal_day']=True
    if symbol in ('BTC','ETH'):
        d=utc_index(f.timestamp).floor('D'); counts=pd.Series(d).value_counts()
        f['signal_day']=d.isin(counts[counts>=1368].index)
    # BEGIN STRATEGY S16_DATA_QUALITY
    if row.get('策略') == 'S16':
        from .ib_support import prepare_ib_minutes
        f = prepare_ib_minutes(f, 960 if row['规则套'].endswith('-hold') else 900)
    # END STRATEGY S16_DATA_QUALITY
    return f
