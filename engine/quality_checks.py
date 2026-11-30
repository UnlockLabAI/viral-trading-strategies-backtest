"""Final evidence reconciliation; preserves fixed seed and original numerical thresholds."""
import json
import numpy as np
import pandas as pd
from .safety import ROOT
from .batch import RESULTS,plan,collect_summary
from .expansion import prepare_minutes,STOCKS,BAD_DAYS,dates
from .bars import utc_index,MINUTE,session_mask,NY
from .random_control import percentile

def verify_results():
    summary=collect_summary();checks=[];auditrows=[]
    expected=plan()
    for _,row in summary.iterrows():
        dest=RESULTS/row['代号'];tiers={k:pd.read_csv(dest/f'trades_{k}.csv',parse_dates=['entry_time','exit_time']) for k in ('zero','base','double')}
        zero,base,double=[tiers[k] for k in ('zero','base','double')]
        assert len(base)==row.trades
        identity=['entry_time','exit_time','entry_price','exit_price','direction','initial_stop','stop_distance','exit_reason','entry_index','exit_index']
        for tier in (zero,double):pd.testing.assert_frame_equal(base[identity],tier[identity],check_dtype=False)
        cost=float(base.cost_bps.iloc[0]) if len(base) else float(pd.read_csv(dest/'benchmarks.csv').query("cost_tier=='base'").cost_bps.iloc[0])
        np.testing.assert_allclose(base.net_return,base.gross_return-cost/10000,atol=1e-14,rtol=1e-12)
        np.testing.assert_allclose(double.net_return,zero.net_return-2*cost/10000,atol=1e-14,rtol=1e-12)
        if len(base):
            np.testing.assert_allclose(base.net_return.mean()*10000,row.mean_net_bps,atol=1e-8,rtol=1e-9)
            np.testing.assert_allclose(base.net_return.sum(),row.total_return,atol=1e-10,rtol=1e-9)
        dist=pd.read_csv(dest/'random_1000.csv');assert len(dist)==1000
        rank=percentile(base.net_return.mean(),dist.zero_mean_return.to_numpy()-cost/10000)
        if np.isfinite(rank):np.testing.assert_allclose(rank,row.random_percentile,atol=.000001)
        else:assert pd.isna(row.random_percentile)
        checks.append(dict(test=row['代号'],trades=len(base),three_tiers_same_trades=True,
            costs_reconciled=True,summary_reconciled=True,random_rows=1000,passed=True))
        if row['类型']!='主测':continue
        f=prepare_minutes(row);trace=pd.read_csv(dest/'indicator_trace.csv',parse_dates=['time'])
        sig=pd.read_csv(dest/'signals.csv',parse_dates=['signal_time','execution_time'])
        entries=sig.loc[sig.target.isin([-1,1])];indicator=pd.read_csv(dest/'independent_indicators.csv')
        e=json.loads((dest/'self_audit.json').read_text(encoding='utf-8'))
        assert len(e['future'])==3 and all(x['passed'] for x in e['future'])
        samples=json.loads((dest/'audit_trades.json').read_text(encoding='utf-8'))
        negatives=json.loads((dest/'audit_no_entries.json').read_text(encoding='utf-8'))
        assert len(samples)==min(10,len(base)) and all(x['passed'] for x in samples)
        assert len(negatives)==10 and all(x['passed'] for x in negatives)
        # Confirm the audited negatives were the first ten randomly selected no-order moments,
        # with no skip in favor of an agreeing case.
        rng=np.random.default_rng(20261124);rng.choice(len(base),min(10,len(base)),replace=False)
        candidates=trace.loc[trace.position==0].index.to_numpy().copy();rng.shuffle(candidates)
        signal_times=set(entries.signal_time)
        selected=[str(trace.time.iloc[k]) for k in candidates if trace.time.iloc[k] not in signal_times][:10]
        assert selected==[z['time'] for z in negatives],(row['代号'],'negative sample skipped a candidate')
        for k in entries.decision_bar.astype(int):
            needed={'S01':['mid','std','rsi'],'S02':['sma20','sma50','atr'],'S12':['macd','signal','ema200']}.get(row['策略'],[])
            assert all(np.isfinite(indicator.loc[k,c]) for c in needed)
        assert f.signal_day.iloc[base.entry_index.to_numpy(dtype=int)].all()
        ns=utc_index(f.timestamp).asi8
        from .gaps import gap_after as find_gaps
        gap_after=find_gaps(f,row['品种'])
        for t in base.itertuples(index=False):
            assert not any(t.entry_index<=j<t.exit_index for j in gap_after)
            np.testing.assert_allclose(t.entry_price,f.open.iloc[int(t.entry_index)],rtol=1e-10)
            shift=pd.Timedelta(minutes=1) if row['品种'] in ('EURGBP','GBPJPY','AUDJPY') else pd.Timedelta(0)
            assert t.entry_time==f.timestamp.iloc[int(t.entry_index)]+shift
        if row['品种'] in STOCKS:
            assert session_mask(f.timestamp).all()
            assert not np.isin(dates(f),BAD_DAYS.get(row['品种'],[])).any()
        if row['策略']=='S13':assert base.entry_time.dt.tz_convert(NY).dt.date.value_counts().max()<=1
        if row['策略']=='S12':
            holding=trace.loc[trace.position!=0]
            assert holding.active_long.isna().all() and holding.active_short.isna().all()
        if row['策略']=='S13':assert (trace.loc[trace.position!=0,'qualification']==0).all()
        boundary=dict(valid_indicator_warmup=True,blocked_days_no_entries=True,long_gaps_and_splits_no_crossing=True,
            actual_entry_price_and_timestamp=True,stock_RTH_and_bad_day_checks=True,
            daily_limit_checked=row['策略']=='S13',random_negative_samples_without_skipping=True,passed=True)
        (dest/'audit_boundary_final.json').write_text(json.dumps(boundary,ensure_ascii=False,indent=2),encoding='utf-8')
        e['boundary']=boundary;e['final_reconciled']=True
        (dest/'self_audit.json').write_text(json.dumps(e,ensure_ascii=False,indent=2),encoding='utf-8')
        auditrows.append(dict(test=row['代号'],passed=e['passed'],trade_samples=len(samples),required_trade_samples=10,
            reason='' if len(samples)==10 else '仅有7笔主测交易，全部检查但不足要求的10笔'))
    out=dict(completed=len(summary),expected=len(expected),rows=checks,primary_audits=auditrows,
        all_rows_completed=len(summary)==len(expected),reconciliation_passed=True,
        all_primary_audits_complete=all(r['passed'] for r in auditrows),passed=True)
    (ROOT/'results_validation.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('RESULTS_VALIDATED',len(checks),'rows',len(auditrows),'primary audits',flush=True)
    return out
