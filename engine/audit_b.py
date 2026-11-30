"""Pre-score audit for strategy group strategies; all-trades oracle owns its state."""
import json,time
import numpy as np
import pandas as pd
from .safety import ROOT
from .core import run
from .bars import utc_index,session_mask
from .oracle_b import enumerate_b
from tests.acceptance import perturb,prefix_equal

def self_audit_b(row,f,s,result,dest):
    from .batch import factory
    started=time.perf_counter();rng=np.random.default_rng(20261124)
    checks=[]
    for j,fraction in enumerate((.25,.5,.75)):
        cut=f.timestamp.iloc[int(len(f)*fraction)]
        alt=run(perturb(f,cut,20261124+j),factory(row),row['品种'])
        ok=prefix_equal(result,alt,cut);checks.append(dict(cutoff=str(cut),passed=ok))
        print('FUTURE_CHECK',row['代号'],j+1,ok,flush=True)
        assert ok,(row['代号'],cut)
        del alt
    pd.DataFrame(checks).to_csv(dest/'future_checks.csv',index=False)
    p,ind,decisions,expected=enumerate_b(row,f)
    expected.to_csv(dest/'audit_independent_all_trades.csv',index=False)
    ind.to_csv(dest/'independent_indicators.csv',index=False)
    decisions.to_csv(dest/'audit_independent_decisions.csv',index=False)
    actual=result.trades[expected.columns].reset_index(drop=True)
    # Save discrepancies before asserting, so a failed audit is inspectable.
    keys=['entry_index','direction'];aa=set(map(tuple,actual[keys].to_numpy()));ee=set(map(tuple,expected[keys].to_numpy()))
    enum=dict(actual_fills=len(actual),expected_fills=len(expected),extra=len(aa-ee),missing=len(ee-aa),
        extra_examples=list(aa-ee)[:3],missing_examples=list(ee-aa)[:3],state_from_actual_trades=False,
        shared='prepared OHLC/quality/segment, timezone constants, independent slow_average and calendar gap oracle')
    (dest/'audit_independent_enumeration.json').write_text(json.dumps(enum,default=str,indent=2),encoding='utf-8')
    pd.testing.assert_frame_equal(actual,expected,check_dtype=False,rtol=1e-9,atol=1e-9)
    samples=rng.choice(len(expected),min(10,len(expected)),replace=False)
    expected.iloc[samples].to_csv(dest/'audit_trade_samples.csv',index=False)
    negatives=decisions.loc[(decisions.position==0)&(decisions.direction==0)]
    negative=negatives.iloc[rng.choice(len(negatives),min(10,len(negatives)),replace=False)].copy()
    negative['reason']=np.where(~negative.allow_entry,'质量或空桶边界不准新仓',np.where(~negative.ready,'预热不足','完整触发条件不成立'))
    if 'window' in negative:negative.loc[~negative.window,'reason']='新仓窗口左含右不含，窗口外不入场'
    negative.to_csv(dest/'audit_no_entries.csv',index=False)
    t=result.trades
    annual=t.assign(year=pd.to_datetime(t.entry_time,utc=True).dt.year).groupby('year').agg(trades=('direction','size'),
        mean_hold_minutes=('hold_minutes','mean'),long=('direction',lambda z:int((z==1).sum())),short=('direction',lambda z:int((z==-1).sum())))
    annual.to_csv(dest/'audit_frequency.csv')
    assert f.signal_day.iloc[t.entry_index.to_numpy(int)].all()
    assert result.primary_bars.complete_coverage.all()
    entry_decisions=decisions.loc[decisions.direction.isin([-1,1])]
    assert entry_decisions.ready.all()
    from .expansion import STOCKS,BAD_DAYS,dates
    if row['品种'] in STOCKS:
        assert session_mask(f.timestamp).all()
        assert not np.isin(dates(f),BAD_DAYS.get(row['品种'],[])).any()
    reasons=t.exit_reason.value_counts().to_dict();administrative=int(t.exit_reason.isin(['end_data','gap_administrative']).sum())
    ev=dict(test=row['代号'],future=checks,trade_samples=len(samples),no_entry_samples=len(negative),
        enumeration=enum,frequency_checked=True,boundary_checked=True,exit_reasons=reasons,
        administrative_trades=administrative,administrative_fraction=administrative/len(t) if len(t) else None,
        passed=len(samples)==10 and len(negative)==10,seconds=time.perf_counter()-started)
    statuses=dict(future=True,rule_sample=len(samples)==10 and len(negative)==10,enumeration=True,frequency=True,boundary=True)
    frequency_note=frequency_note_text='年度数量、多空和平均持仓已核对。'
    if row['策略']=='S05' and len(t)<10:
        statuses['rule_sample']=None
        statuses['frequency']=None
        frequency_note=f'全期仅{len(t)}笔，明显少于作者2020–2024的32笔；严格桶级筛选和等待取消等限制已核查，差异未唯一归因。'
    ev['checks']=statuses;ev['passed_count']=sum(v is True for v in statuses.values())
    ev['frequency_note']=frequency_note;ev['passed']=all(v is True for v in statuses.values())
    if not ev['passed']:
        (dest/'AUDIT_LIMITATION.txt').write_text(f"只有{len(samples)}笔可抽查，全部独立重算一致，但不满足10笔要求；不宣称抽样项通过。\n{frequency_note}\n成绩保留数据结果，须连同自查未全过说明阅读。\n",encoding='utf-8')
    (dest/'self_audit.json').write_text(json.dumps(ev,ensure_ascii=False,default=str,indent=2),encoding='utf-8')
    pd.DataFrame(s.audit).to_csv(dest/'indicator_trace.csv',index=False)
    out=ROOT/'strategy_audits';out.mkdir(exist_ok=True)
    docs=[]
    for path in (ROOT/'results').glob(row['策略']+'-main-*/self_audit.json'):
        e=json.loads(path.read_text(encoding='utf-8'))
        docs.append(f"- {e['test']}：未来扰动3/3，逐笔{e['trade_samples']}/10、不进场{e['no_entry_samples']}/10；全量多{e['enumeration']['extra']}、少{e['enumeration']['missing']}；自查{e.get('passed_count',5 if e['passed'] else 0)}/5；行政退出{e['administrative_fraction']:.2%}。{e.get('frequency_note','')}")
    frequency_note={'S06':'作者为两原币100笔/约2.5月；代理资产及多年样本不可严格比较。',
        'S04':'作者只称profitable，没有笔数或频率可比；不擅加每日交易次数上限。',
        'S08':'作者回放8笔/约2周，非多年全量；另称3年中65%至high 70%，没有给全量频率。',
        'S05':'作者2020–2024共32笔；合成价、锚点和吊灯参数是研究约定，完整数量差异如实报告。'}[row['策略']]
    (out/(row['策略'][1:]+'.md')).write_text('\n'.join([f"# {row['策略']} 五样自查",'自查在任何成绩统计前完成；独立枚举不调用策略、不调用run、不借实际成交推状态。',*docs,
        '全部进场及退出逐字段比较；固定种子20261124最多抽10笔与10个不进场时刻；不足10笔时核查全部可用交易，抽样项标为不足10笔，不计通过也不计失败。',
        '数量逐年见audit_frequency.csv；'+frequency_note,
        '行政退出超过10%须警示；质量整日筛选仍是离线研究局限。'])+'\n',encoding='utf-8')
    # A sample shortage is reported as NOT passed; it cannot manufacture trades.
    # Price/state/future/boundary mismatches above remain hard failures.
