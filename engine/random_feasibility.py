"""Diagnose unavailable exact-duration controls by enumerating observable endpoints."""
import json
import numpy as np
import pandas as pd
from .batch import RESULTS,factory,collect_summary
from .expansion import prepare_minutes
from .bars import utc_index,session_mask,MINUTE

def diagnose_random():
    summary=collect_summary();records=[]
    for _,r in summary.loc[summary.random_percentile.isna()].iterrows():
        f=prepare_minutes(r);s=factory(r);t=utc_index(f.timestamp).asi8
        mask=f.signal_day.to_numpy(dtype=bool).copy()
        if s.entry_session is not None:mask &= session_mask(f.timestamp,**s.entry_session)
        possible=np.flatnonzero(mask)
        trades=pd.read_csv(RESULTS/r['代号']/'trades_base.csv')
        from .control_boundaries import labels
        segments=labels(f,r['品种'])
        from .expansion import STOCKS
        from .close_control import close_exit_profile
        flags,last=close_exit_profile(f,trades) if r['品种'] in STOCKS and len(trades) else (np.zeros(len(trades),bool),None)
        rows=[]
        for (duration,at_close),g in trades.assign(close_endpoint=flags).groupby(['hold_minutes','close_endpoint'],sort=False):
            endpoints=t[last]+MINUTE if at_close else t
            due=t[possible]+int(round(duration*MINUTE));ix=np.searchsorted(endpoints,due)
            safe=np.minimum(ix,len(endpoints)-1);valid=(ix<len(endpoints))&(endpoints[safe]==due)
            endpoint_ix=last[safe] if at_close else safe
            valid &= segments[possible]==segments[endpoint_ix]
            rows.append(dict(hold_minutes=float(duration),last_close=bool(at_close),matching_entry_count=int(valid.sum()),trade_indices=g.index.tolist()))
        unavailable=[x for x in rows if x['matching_entry_count']==0]
        reason='E3/E6同口径端点及行政边界约束下没有精确时长配对；保留NA，不挪时长或造价' if unavailable else '无交易或抽样未完成；保留NA，不改种子或持仓时长'
        payload=dict(test=r['代号'],reason=reason,unavailable_durations=unavailable,all_duration_counts=rows,
            benchmark_definition='E3 actual last-minute C endpoint where applicable; E6 no crossing administrative boundaries')
        (RESULTS/r['代号']/'random_feasibility.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
        records.append(dict(test=r['代号'],reason=reason,zero_candidate_duration_count=len(unavailable),
            requested_repetitions=1000,completed_finite_repetitions=0))
    pd.DataFrame(records).to_csv(RESULTS/'supplementary/random_unavailable.csv',index=False)
    print('RANDOM_UNAVAILABLE_DIAGNOSED',len(records),flush=True)
