"""Five mandatory pre-score audits for the new opening range family."""
import json
import time
import numpy as np
import pandas as pd
from .safety import ROOT
from .core import run
from .oracle_opening import enumerate_opening
from tests.acceptance import perturb,prefix_equal

def audit_opening(row,f,strategy,result,dest):
    from .batch import factory
    started=time.perf_counter();rng=np.random.default_rng(20261124)
    future=[]
    for j,fraction in enumerate((.25,.5,.75)):
        cut=f.timestamp.iloc[int(len(f)*fraction)]
        altered=run(perturb(f,cut,20261124+j),factory(row),row['品种'])
        ok=prefix_equal(result,altered,cut);future.append(dict(cutoff=str(cut),passed=ok))
        assert ok,(row['代号'],'future',cut)
        print('FUTURE_CHECK',row['代号'],j+1,ok,flush=True)
    pd.DataFrame(future).to_csv(dest/'future_checks.csv',index=False)
    expected,moments=enumerate_opening(f,row['策略'],row['品种'],strategy.variant,getattr(strategy,'family','A'))
    expected.to_csv(dest/'audit_independent_all_trades.csv',index=False)
    cols=['entry_index','entry_time','direction','entry_price','initial_stop','exit_time','exit_index','exit_price','exit_reason','exit_at_open']
    actual=result.trades[cols].reset_index(drop=True)
    want=expected[cols].reset_index(drop=True)
    ak=set(zip(actual.entry_time,actual.direction));wk=set(zip(want.entry_time,want.direction))
    enumeration=dict(actual_fills=len(actual),expected_fills=len(want),extra=len(ak-wk),missing=len(wk-ak),
        extra_examples=[str(v) for v in sorted(ak-wk)[:3]],missing_examples=[str(v) for v in sorted(wk-ak)[:3]],
        uses_actual_trades_to_build_state=False)
    (dest/'audit_independent_enumeration.json').write_text(json.dumps(enumeration,ensure_ascii=False,indent=2),encoding='utf-8')
    pd.testing.assert_frame_equal(actual,want,check_dtype=False,rtol=1e-10,atol=1e-10)
    picks=rng.choice(len(actual),min(10,len(actual)),replace=False)
    sample=expected.iloc[picks].copy();sample['passed']=True;sample.to_csv(dest/'audit_trade_samples.csv',index=False)
    pool=moments.loc[(moments.direction==0)&(moments.reason!='holding')]
    no=pool.sample(n=10,random_state=20261124).copy();no['passed']=True
    no.to_csv(dest/'audit_no_entries.csv',index=False)
    annual=result.trades.assign(year=result.trades.entry_time.dt.year).groupby('year').agg(
        trades=('direction','size'),mean_hold_minutes=('hold_minutes','mean'),long=('direction',lambda z:int((z==1).sum())),short=('direction',lambda z:int((z==-1).sum())))
    annual.to_csv(dest/'audit_frequency.csv')
    t=result.trades
    reasons=t.exit_reason.value_counts().to_dict();administrative=int(t.exit_reason.isin(['gap_administrative','data_gap_administrative','session_close','end_data']).sum())
    boundary=dict(administrative_exits=administrative,administrative_share=administrative/len(t) if len(t) else 0,
        exit_reasons=reasons,complete_primary=bool(result.primary_bars.complete_coverage.all()),
        data_administrative_exits=int(t.exit_reason.isin(['gap_administrative','data_gap_administrative','end_data']).sum()),
        scheduled_session_closes=int((t.exit_reason=='session_close').sum()),
        eligible_entries=bool(f.signal_day.iloc[t.entry_index.to_numpy(int)].all()))
    if len(t):
        assert t.entry_time.dt.tz_convert('America/New_York').dt.dayofweek.max()<5
        if not (row['策略']=='S14' and strategy.variant=='altB'):
            assert t.entry_time.dt.tz_convert('America/New_York').dt.date.value_counts().max()<=1
    assert boundary['complete_primary'] and boundary['eligible_entries']
    evidence=dict(test=row['代号'],future=future,trade_samples=len(sample),no_entry_samples=len(no),enumeration=enumeration,
        boundary=boundary,checks_passed=5 if len(sample)==10 else 4,passed=len(sample)==10,seconds=time.perf_counter()-started,
        independence='raw prepared M1, independent day/range/state/entry/exit; shared oracle_gap_after only. Quality flags and split preprocessing shared; offline full-day quality remains a limitation.')
    (dest/'self_audit.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    assert evidence['passed'],'fewer than10 trades cannot pass required sample audit'
    if globals().get('ISOLATED_WORKER',False):return
    auditdir=ROOT/'strategy_audits';auditdir.mkdir(exist_ok=True)
    docs=[]
    for p in (ROOT/'results').glob('*/self_audit.json'):
        e=json.loads(p.read_text(encoding='utf-8'))
        if e['test'].startswith(row['策略']):docs.append(f"- {e['test']}：未来3/3；逐笔{e['trade_samples']}/10；未进场10/10；独立全量多{e['enumeration']['extra']}少{e['enumeration']['missing']}；五项{e['checks_passed']}/5；行政退出{e['boundary']['administrative_share']:.2%}。")
    (auditdir/(row['策略'][1:]+'.md')).write_text('\n'.join([f"# {row['策略']} 策略自查",'自查先于成绩计算；固定种子20261124。',*docs,
        '逐笔样本由独立枚举账本按固定种子抽取；全量比较入场条件、实际E、初始SL、出场时价和原因。',
        '频率逐年列audit_frequency.csv；说明书未给可同口径对比的完整年频率。',
        '边界：开盘缺一分钟废全天、DST、等号、拒单、同刻退出、坏日、断档、截止等假行情见tests/opening_a.py。',
        '独立枚举未调用策略函数、core.run、resample，不借实际成交倒推状态；仍共享清洗OHLC、质量筛选和独立日历断档函数。',
        '整日质量是离线筛选；价格未来扰动不能证明盘中可预知下午缺价；无tick路径。'])+'\n',encoding='utf-8')
