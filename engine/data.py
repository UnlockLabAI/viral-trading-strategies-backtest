"""Read only the authorized price files. Missing minutes are never fabricated."""
import hashlib
import json
import time
from pathlib import Path
import numpy as np
import pandas as pd
from .safety import ROOT, SOURCES, DATA_DIR

OHLC = ['open', 'high', 'low', 'close']
CACHE = ROOT / 'cache'


def validate(df):
    if str(df.timestamp.dt.tz) != 'UTC':
        raise ValueError('timestamps must be UTC')
    if not df.timestamp.is_monotonic_increasing or df.timestamp.duplicated().any():
        raise ValueError('duplicate or reversed timestamps')
    a = df[OHLC].to_numpy()
    if not np.isfinite(a).all() or (a <= 0).any():
        raise ValueError('nonfinite/nonpositive OHLC')
    if ((a[:, 1] < a[:, [0, 2, 3]].max(axis=1)) |
            (a[:, 2] > a[:, [0, 1, 3]].min(axis=1))).any():
        raise ValueError('inconsistent OHLC')
    if (pd.DatetimeIndex(df.timestamp).as_unit('ns').asi8 % (60 * 10**9)).any():
        raise ValueError('not minute-open labels')


def read_source(path):
    if path not in [p for ps in SOURCES.values() for p in ps]:
        raise PermissionError(path)
    if path.suffix == '.feather':
        df = pd.read_feather(path, columns=['timestamp'] + OHLC)
    else:
        df = pd.read_csv(path, usecols=['timestamp'] + OHLC)
    df['timestamp'] = pd.to_datetime(df.timestamp, utc=True, format='ISO8601').astype('datetime64[ns, UTC]')
    all_empty = df[OHLC].isna().all(axis=1)
    partial = df[OHLC].isna().any(axis=1) & ~all_empty
    if partial.any():
        raise ValueError(f'{path}: partial OHLC missing')
    dropped = int(all_empty.sum())
    df = df.loc[~all_empty].reset_index(drop=True)
    validate(df)
    return df, dropped


def load(symbol):
    path = CACHE / f'{symbol}_M1.parquet'
    stock=symbol in ('TSLA','NVDA','QQQ','SPY','AAPL','MSFT','AMZN')
    if stock and CACHE != ROOT/'cache' and not path.exists():
        raise FileNotFoundError(f'{symbol}: E5/C2 require a local rebuilt stock cache; explicit cache override has no fallback')
    if not path.exists():
        candidates=[DATA_DIR/'cache'/f'{symbol}_M1.parquet']

        path=next((p for p in candidates if p.exists()),path)
    if not path.exists():raise FileNotFoundError(f'{symbol}: no authorized compatible cache; run data to rebuild locally')
    return pd.read_parquet(path)


def file_sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def prepare_all():
    CACHE.mkdir(exist_ok=True)
    out = ROOT / 'pilot'
    out.mkdir(exist_ok=True)
    metadata, seams, hashes, cache_records = [], [], [], []
    for symbol, paths in SOURCES.items():
        started = time.perf_counter()
        pieces = []
        for path in paths:
            before = path.stat()
            digest = file_sha(path)
            frame, dropped = read_source(path)
            after = path.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise RuntimeError('source changed during read')
            hashes.append({'path': str(path), 'size': before.st_size,
                'mtime_ns': before.st_mtime_ns, 'sha256': digest})
            metadata.append({'symbol': symbol, 'path': str(path), 'raw_rows': len(frame)+dropped,
                'clean_rows': len(frame), 'dropped_empty': dropped,
                'start': str(frame.timestamp.iloc[0]), 'end': str(frame.timestamp.iloc[-1])})
            pieces.append(frame)
        if len(pieces) == 2:
            left, right = pieces
            if left.timestamp.iloc[-1] >= right.timestamp.iloc[0]:
                raise ValueError('seam overlap/reversal: do not silently drop')
            gap = right.open.iloc[0] - left.close.iloc[-1]
            seam = right.timestamp.iloc[0]
            week = pd.concat([left.loc[left.timestamp >= seam-pd.Timedelta(days=7)],
                right.loc[right.timestamp < seam+pd.Timedelta(days=7)]], ignore_index=True)
            week.to_csv(out / f'{symbol}_seam_minutes.csv', index=False)
            daily = week.set_index('timestamp').resample('1D').agg(
                {'open':'first','high':'max','low':'min','close':'last'}).dropna()
            daily.to_csv(out / f'{symbol}_seam_daily.csv')
            seams.append({'symbol': symbol, 'last_old': str(left.timestamp.iloc[-1]),
                'first_new': str(seam), 'old_close': float(left.close.iloc[-1]),
                'new_open': float(right.open.iloc[0]), 'gap_price': float(gap),
                'gap_bps': float(gap / left.close.iloc[-1] * 10000),
                'elapsed_minutes': (seam-left.timestamp.iloc[-1]).total_seconds()/60,
                'week_before_rows': int((week.timestamp < seam).sum()),
                'week_after_rows': int((week.timestamp >= seam).sum()),
                'week_min': float(week.low.min()), 'week_max': float(week.high.max()),
                'week_max_abs_close_return_bps': float(week.close.pct_change().abs().max()*10000),
                'duplicate_count': int(week.timestamp.duplicated().sum())})
        df = pd.concat(pieces, ignore_index=True) if len(pieces)>1 else pieces[0]
        validate(df)
        dest = CACHE / f'{symbol}_M1.parquet'
        df.to_parquet(dest, compression='zstd', index=False)
        cache_records.append({'symbol':symbol,'filename':dest.name,'rows':len(df),
            'bytes':dest.stat().st_size,'sha256':file_sha(dest)})
        print(f'DATA {symbol} rows={len(df):,} cache={dest.stat().st_size/1e6:.1f} MB seconds={time.perf_counter()-started:.2f}', flush=True)
        if sum(p.stat().st_size for p in CACHE.iterdir() if p.is_file()) > 2_000_000_000:
            raise RuntimeError('cache exceeds 3 GB')
    pd.DataFrame(metadata).to_csv(out/'data_audit.csv', index=False)
    pd.DataFrame(seams).to_csv(out/'seams.csv', index=False)
    (out/'source_hashes.json').write_text(json.dumps(hashes, indent=2), encoding='utf-8')
    pd.DataFrame(cache_records).to_csv(out/'cache_manifest.csv',index=False)
    return metadata, seams


def verify_sources(full_hash=True):
    records = json.loads((ROOT/'pilot/source_hashes.json').read_text(encoding='utf-8'))
    for r in records:
        p = Path(r['path'])
        if p not in [q for ps in SOURCES.values() for q in ps]:
            raise PermissionError(p)
        st = p.stat()
        assert (st.st_size, st.st_mtime_ns) == (r['size'], r['mtime_ns'])
        if full_hash:
            assert file_sha(p) == r['sha256']
    manifest=ROOT/'pilot/cache_manifest.csv'
    if manifest.exists():
        for row in pd.read_csv(manifest).itertuples(index=False):
            p=CACHE/row.filename
            assert p.parent.resolve()==CACHE.resolve()
            assert p.stat().st_size==row.bytes and file_sha(p)==row.sha256
    return len(records)
