"""Pre-score five-part strategy group audit; full independent enumerator first."""
import json
import time
import numpy as np
import pandas as pd
from .safety import ROOT
from .core import run
from tests.acceptance import perturb,prefix_equal

def audit_c(row,f,strategy,result,dest):
    from .batch_c import factory_c
    from .oracle_c import enumerate_s17
    started=time.perf_counter();sid=row['策略'];name=row['代号'];seed=20261124
    future=[]
    for j,q in enumerate((.25,.5,.75)):
        cut=f.timestamp.iloc[int(len(f)*q)];alt=run(perturb(f,cut,seed+j),factory_c(row),row['品种'])
        passed=prefix_equal(result,alt,cut);future.append(dict(cutoff=str(cut),passed=passed))
        print('FUTURE_CHECK',name,j+1,passed,flush=True)
        assert passed,(name,'future prefix changed',str(cut))
        del alt
    if sid=='S17':expected,moments,ind=enumerate_s17(f,row)
    else:
        from .oracle_sessions_c import enumerate_sessions
        expected,moments,ind=enumerate_sessions(f,row)
    expected.to_csv(dest/'audit_independent_all_trades.csv',index=False)
    moments.to_csv(dest/'audit_independent_all_moments.csv',index=False)
    ind.to_csv(dest/'independent_indicators.csv',index=False)
    actual=result.trades
    identity=['entry_index','direction']
    expkeys=set(map(tuple,expected[identity].to_numpy())) if len(expected) else set()
    actkeys=set(map(tuple,actual[identity].to_numpy())) if len(actual) else set()
    more=sorted(actkeys-expkeys);less=sorted(expkeys-actkeys)
    comparison=dict(expected=len(expected),actual=len(actual),extra=len(more),missing=len(less),
        extra_examples=more[:10],missing_examples=less[:10],state_from_actual=False)
    (dest/'audit_independent_enumeration.json').write_text(json.dumps(comparison,ensure_ascii=False,indent=2,default=int),encoding='utf-8')
    assert not more and not less,(name,comparison)
    cols=['entry_index','entry_time','entry_price','direction','initial_stop','exit_index','exit_time','exit_price','exit_reason','exit_at_open']
    pd.testing.assert_frame_equal(actual[cols].reset_index(drop=True),expected[cols].reset_index(drop=True),check_dtype=False,rtol=1e-9,atol=1e-9)
    rng=np.random.default_rng(seed);picks=rng.choice(len(expected),min(10,len(expected)),replace=False)
    samples=expected.iloc[picks].copy();samples['passed']=True;samples.to_csv(dest/'audit_trades.csv',index=False)
    no=moments.loc[~moments.entry & (moments.position==0)]
    assert len(no)>=10
    no=no.iloc[rng.choice(len(no),10,replace=False)];no.to_csv(dest/'audit_no_entries.csv',index=False)
    pd.DataFrame(strategy.audit).to_csv(dest/'indicator_trace.csv',index=False)
    annual=actual.assign(year=actual.exit_time.dt.year).groupby('year').agg(trades=('direction','size'),
        mean_hold_minutes=('hold_minutes','mean'),long=('direction',lambda x:int((x==1).sum())),short=('direction',lambda x:int((x==-1).sum())))
    annual.to_csv(dest/'audit_frequency.csv')
    reasons=actual.exit_reason.value_counts().to_dict();administrative=sum(reasons.get(x,0) for x in ['gap_administrative','end_data','split_administrative'])
    ratio=administrative/len(actual) if len(actual) else 0
    assert f.signal_day.iloc[actual.entry_index.to_numpy(int)].all()
    if sid=='S17':assert (actual.direction==1).all()
    if sid=='S10':
        day=actual.entry_time.dt.tz_convert('America/New_York').dt.date
        assert actual.groupby(day).size().max()<=2
    boundary=dict(administrative_count=administrative,administrative_fraction=ratio,red_flag=ratio>.1,
        reasons=reasons,quality_entries_checked=True,warmup_and_gaps_checked_by_full_enumeration=True)
    e=dict(test=name,future=future,trade_samples=len(samples),no_entry_samples=len(no),enumeration=comparison,
           boundary=boundary,frequency='audit_frequency.csv',passed=len(samples)==10,seconds=time.perf_counter()-started)
    (dest/'self_audit.json').write_text(json.dumps(e,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    ad=ROOT/'strategy_audits';ad.mkdir(exist_ok=True)
    docs=[]
    for p in (ROOT/'results').glob(sid+'-main-*/self_audit.json'):
        v=json.loads(p.read_text(encoding='utf-8'));docs.append(f"- {v['test']}：未来3/3；逐笔{v['trade_samples']}/10及不进场10/10；独立全量多{v['enumeration']['extra']}少{v['enumeration']['missing']}；数量、边界已查；行政退出{v['boundary']['administrative_fraction']:.2%}。")
    (ad/(sid[1:]+'.md')).write_text('\n'.join([f'# {sid} 五样自查（成绩计算前）',*docs,
        '固定种子20261124；独立聚合、指标、资格、拒单、逐分钟退出均不调用策略函数，不从实际成交推状态。',
        '五项：未来扰动、逐笔/不进场、全量枚举、年度数量和持仓时长、质量/缺口/预热/行政退出。',
        '共享准备好的有效分钟和日级筛选；整日质量是离线样本筛选，实时无法预知下午缺价。',
        '作者未提供可量化年频率；年度明细逐年报告，不按频率或成绩修改规则。'])+'\n',encoding='utf-8')
    assert e['passed'],(name,'fewer than ten trades; cannot pass 10-trade audit')

