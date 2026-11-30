"""Fixed-notional and fixed-1%-initial-risk accounting, minute-close mark to market."""
import numpy as np
import pandas as pd
from .bars import utc_index


def equity_curves(minutes, trades, risk_fraction=0.01):
    n = len(minutes)
    close = minutes.close.to_numpy(dtype=float)
    realized = np.zeros(n)
    floating = np.zeros(n)
    realized_r = np.zeros(n)
    floating_r = np.zeros(n)
    risk_count = 0
    for t in trades.itertuples(index=False):
        a,b = int(t.entry_index),int(t.exit_index)
        realized[b] += t.net_return
        floating[a:b] += t.direction*(close[a:b]/t.entry_price-1)
        if pd.notna(t.stop_distance) and t.stop_distance > 0:
            risk_count += 1
            realized_r[b] += t.net_r*risk_fraction
            floating_r[a:b] += t.direction*(close[a:b]-t.entry_price)/t.stop_distance*risk_fraction
    nominal = 1+np.cumsum(realized)+floating
    risk = 1+np.cumsum(realized_r)+floating_r if risk_count else np.full(n,np.nan)
    return nominal,risk


def drawdown(curve):
    a = np.r_[1.,np.asarray(curve,dtype=float)]
    peak = np.maximum.accumulate(a)
    return float(np.max(peak-a)),float(np.max((peak-a)/peak))


def trade_stats(trades, start, end, curve=None, risk_curve=None, quote_count=None,
                exposure_minutes=None,exposure_quotes=None):
    n = len(trades)
    returns = trades.net_return.to_numpy(dtype=float)
    positive = returns[returns>0].sum()
    negative = -returns[returns<0].sum()
    streak = longest = 0
    for r in returns:
        streak = streak+1 if r < 0 else 0
        longest = max(longest,streak)
    period_minutes = (end-start).total_seconds()/60
    dd,dd_relative = drawdown(curve) if curve is not None and len(curve) else (float('nan'),)*2
    risk_valid = risk_curve is not None and len(risk_curve) and np.isfinite(risk_curve).any()
    rdd,rdd_relative = drawdown(risk_curve) if risk_valid else (float('nan'),)*2
    risk_trades = trades.net_r.dropna()
    return {'trades':n,'win_rate':float(np.mean(returns>0)) if n else float('nan'),
        'mean_net_bps':float(returns.mean()*10000) if n else float('nan'),
        'profit_factor':float(positive/negative) if negative else (float('inf') if positive else float('nan')),
        'total_return':float(returns.sum()),'max_drawdown':dd_relative,
        'max_drawdown_initial_capital':dd,'max_drawdown_peak_relative':dd_relative,
        'longest_losing_streak':longest,'avg_hold_minutes':float(trades.hold_minutes.mean()) if n else float('nan'),
        'exposure_calendar':float((trades.hold_minutes.sum() if exposure_minutes is None else exposure_minutes)/period_minutes) if period_minutes else 0.,
        'exposure_observed':float(((trades.exit_index-trades.entry_index).sum() if exposure_quotes is None else exposure_quotes)/quote_count) if quote_count else float('nan'),
        'risk_trades':len(risk_trades),'total_net_r':float(risk_trades.sum()) if len(risk_trades) else float('nan'),
        'risk_1pct_total_return':float(risk_trades.sum()*0.01) if len(risk_trades) else float('nan'),
        'risk_1pct_max_drawdown':rdd_relative,'risk_1pct_max_drawdown_initial_capital':rdd}


def score_tables(minutes, trades, symbol):
    times = utc_index(minutes.timestamp)
    start,end = times[0],times[-1]+pd.Timedelta(minutes=1)
    midpoint = start+(end-start)/2
    periods = [('all',start,end),('first_half',start,midpoint),('second_half',midpoint,end)]
    if symbol == 'XAU':
        for name,a,b in [('gold_2011_2015','2011-01-01','2016-01-01'),
            ('gold_2016_2019','2016-01-01','2020-01-01'),('gold_2020_2026','2020-01-01','2027-01-01')]:
            periods.append((name,max(start,pd.Timestamp(a,tz='UTC')),min(end,pd.Timestamp(b,tz='UTC'))))
    rows,yearly,curves = [],[],{}
    for side,direction in [('all',None),('long',1),('short',-1)]:
        side_trades = trades if direction is None else trades.loc[trades.direction == direction]
        nominal,risk = equity_curves(minutes,side_trades)
        curves[side] = (nominal,risk)
        for label,a,b in periods:
            chosen = side_trades.loc[(side_trades.exit_time >= a) & (side_trades.exit_time < b)]
            # Include an exit stamped at the final minute-close in the full/last segment.
            if b == end:
                chosen = side_trades.loc[(side_trades.exit_time >= a)&(side_trades.exit_time <= b)]
            l,r = times.searchsorted(a),times.searchsorted(b)
            base = nominal[l-1] if l else 1.
            part = np.r_[1.,nominal[l:r]-base+1.]
            rbase = risk[l-1] if l else 1.
            rpart = np.r_[1.,risk[l:r]-rbase+1.] if np.isfinite(risk).any() else None
            exposure_minutes=0.
            exposure_quotes=0
            for t in side_trades.itertuples(index=False):
                exposure_minutes+=max(0.,(min(t.exit_time,b)-max(t.entry_time,a)).total_seconds()/60)
                exposure_quotes+=max(0,min(int(t.exit_index),r)-max(int(t.entry_index),l))
            row = trade_stats(chosen,a,b,part,rpart,int(r-l),exposure_minutes,exposure_quotes)
            row.update(side=side,period=label,start=a,end=b,
                mtm_period_return=float(nominal[r-1]-base) if r>l else 0.)
            rows.append(row)
        # Counts/realized P&L by exit year; MTM annual changes also recorded separately.
        for year in range(start.year,end.year+1):
            a,b = max(start,pd.Timestamp(f'{year}-01-01',tz='UTC')),min(end,pd.Timestamp(f'{year+1}-01-01',tz='UTC'))
            if b<=a:
                continue
            chosen = side_trades.loc[side_trades.exit_time.dt.year == year] if len(side_trades) else side_trades
            l,r = times.searchsorted(a),times.searchsorted(b)
            base = nominal[l-1] if l else 1.
            yearly.append({'side':side,'year':year,'trades':len(chosen),
                'net_return':float(chosen.net_return.sum()),
                'mtm_return':float(nominal[r-1]-base) if r>l else 0.,
                'mean_net_bps':float(chosen.net_return.mean()*10000) if len(chosen) else float('nan')})
    return pd.DataFrame(rows),pd.DataFrame(yearly),curves


def buy_hold(minutes,cost_bps,exposure=1.):
    first = float(minutes.open.iloc[0])
    curve = minutes.close.to_numpy(dtype=float)/first
    curve[-1] -= cost_bps/10000
    gross = float(minutes.close.iloc[-1]/first-1)
    dd,relative = drawdown(curve)
    scaled_dd,scaled_relative=drawdown(1+exposure*(curve-1))
    return {'gross_return':gross,'net_return':gross-cost_bps/10000,
        'max_drawdown':relative,'max_drawdown_initial_capital':dd,
        'max_drawdown_peak_relative':relative,'strategy_exposure':exposure,
        'exposure_scaled_net_return':(gross-cost_bps/10000)*exposure,
        'exposure_scaled_max_drawdown':scaled_relative,
        'exposure_scaled_drawdown_initial_capital':scaled_dd}
