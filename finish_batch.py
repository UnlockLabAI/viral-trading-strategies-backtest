"""Read saved per-row evidence; supplementary tables, immutable-source verification.

No choice of parameters or rows is made from results. Read docs/TESTING.md for supported commands.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from engine.safety import ROOT,install,save_access
from engine.data import file_sha
from engine.random_control import percentile

RESULTS=ROOT/'results'

def write_json(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str),encoding='utf-8')

def total_label(main,general):
    labels=list(main);generic=list(general)
    if sum(v=='死' for v in labels)>len(labels)/2:return '死'
    if labels and sum(v=='活' for v in labels)>len(labels)/2 and '死' not in labels and sum(v=='活' for v in generic)>len(generic)/2:return '活'
    return '半死不活'

def supplementary(df):
    out=RESULTS/'supplementary';out.mkdir(exist_ok=True)
    details=[];poolrows=[];ranges=[];risk200=[]
    for _,r in df.iterrows():
        dest=RESULTS/r['代号']
        if r['策略']=='S16':
            model=pd.read_csv(dest/'trades_base.csv')
            model.insert(0,'test',r['代号']);model.insert(1,'symbol',r['品种'])
            model['author_risk_dollars']=200.;model['price_unit_Q']=200/model.stop_distance
            model['gross_model_dollars']=200*model.gross_r;model['base_net_model_dollars']=200*model.net_r
            model['scope']='price-unit risk example; not futures multiplier/contracts/margin or actual dollar reproduction'
            risk200.append(model)
        for tier,cost in [('zero',0),('base',1),('double',2)]:
            t=pd.read_csv(dest/f'trades_{tier}.csv');net=t.net_return;gross=t.gross_return
            W=int((net>0).sum());L=int((net<0).sum());Z=int((net==0).sum());N=len(t)
            payoff=net[net>0].mean()/abs(net[net<0].mean()) if W and L else np.nan
            pf=net[net>0].sum()/abs(net[net<0].sum()) if L else np.inf if W else np.nan
            b=pd.read_csv(dest/'benchmarks.csv');b=b.loc[b.cost_tier==tier].iloc[0]
            details.append(dict(test=r['代号'],strategy=r['策略'],rule_set=r['规则套'],symbol=r['品种'],timeframe=r['周期'],category=r['类型'],cost_tier=tier,
                N=N,W=W,L=L,Z=Z,net_win_rate=W/N if N else np.nan,net_win_excluding_flat=W/(W+L) if W+L else np.nan,
                gross_win_rate=float((gross>0).mean()) if N else np.nan,mean_net_bps=float(net.mean()*10000),total_net=float(net.sum()),
                mean_net_r=float(t.net_r.mean()),mean_gross_r=float(t.gross_r.mean()),realized_payoff=payoff,profit_factor=pf,
                planned_target_r=2 if r['策略'] in ('S14','S15') and not (r['策略']=='S15' and r['规则套']=='S15-altB') else 'variable_fixed_price_target',
                random_percentile=b.strategy_percentile,cost_bps=b.cost_bps,
                actual_start=r.actual_start,actual_end=r.actual_end,proxy_or_direct=r.get('方式',r.get('是否合成或代理',''))))
        if r['类型']=='备选':ranges.append(dict(strategy=r['策略'],symbol=r['品种'],timeframe=r['周期'],rule_set=r['规则套'],N=r.trades,mean_net_bps=r.mean_net_bps,random_percentile=r.random_percentile))
    pd.DataFrame(details).to_csv(out/'costs_author_metrics.csv',index=False)
    pd.DataFrame(ranges).to_csv(out/'all_alternatives.csv',index=False)
    mains=df.loc[(df['类型']=='主测') & df['规则套'].str.endswith('-main')]
    for (sid,rules),g in mains.groupby(['策略','规则套'],sort=False):
        trades=[];weighted=np.zeros(1000);totalN=int(g.trades.sum());valid=True
        for _,r in g.iterrows():
            d=RESULTS/r['代号'];t=pd.read_csv(d/'trades_base.csv');t.insert(0,'test',r['代号']);t.insert(1,'symbol',r['品种']);t.insert(2,'timeframe',r['周期']);trades.append(t)
            dist=pd.read_csv(d/'random_1000.csv')
            assert list(dist.trial)==list(range(1,1001))
            v=dist.zero_mean_return.to_numpy()-float(pd.read_csv(d/'benchmarks.csv').query("cost_tier=='base'").cost_bps.iloc[0])/10000
            if not np.isfinite(v).all():valid=False
            weighted+=len(t)*v
            poolrows.append(dict(strategy=sid,rule_set=rules,test=r['代号'],start=r.actual_start,end=r.actual_end,N=len(t),weight=len(t)/totalN if totalN else np.nan,seed=20261124,paired_trial_indices='1..1000 in original order; same seed cross-market dependence'))
        merged=pd.concat(trades,ignore_index=True);merged.to_csv(out/(rules+'_merged_trades.csv'),index=False)
        distribution=weighted/totalN if totalN and valid else np.full(1000,np.nan)
        pd.DataFrame(dict(trial=np.arange(1,1001),paired_trial=np.arange(1,1001),seed=20261124,base_mean_return=distribution)).to_csv(out/(rules+'_merged_random_1000.csv'),index=False)
        write_json(out/(rules+'_merged.json'),dict(N=totalN,mean_net_bps=merged.net_return.mean()*10000,random_percentile=percentile(merged.net_return.mean(),distribution),
            sample_is_portfolio=False,seed_independence=False,reason='' if valid else '至少一必要市场的乱买分布不可生成；保留NA，不删除市场'))
    pd.DataFrame(poolrows).to_csv(out/'merged_market_weights.csv',index=False)
    author=[
        dict(strategy='S14',source='字幕10:45–10:50',claim='$5,600 / one NASDAQ contract / last few weeks',sample_dates='未给完整区间',comparability='CFD代理、名义收益与期货美元仓位不同；不能复现美元PnL'),
        dict(strategy='S14',source='画面0:00/0:27',claim='1M Change +$123,832.89; May01 $41,899.5; Jun05 $7,146.5; May19 $11,216.5; May21 $5,886.5',sample_dates='2025若干账户截图',comparability='账户截图不等于规则回测'),
        dict(strategy='S15',source='字幕17:11–17:18',claim='4 wins /1 loss, one week',sample_dates='未给日期',comparability='期间不同'),
        dict(strategy='S15',source='字幕17:20–18:06 /画面18:20',claim='字幕1,38；画面1,308；773胜533负（和1306，余2性质未知）；59.15%；PF4.15；$688,992.24；-$11,554 Biggest Loser；-$23,674 Biggest Winner（画面原负号，字幕正值）',sample_dates='无日期',comparability='分母未说明；实测同时报W/N与W/(W+L)，不能替作者修平数字；非期权复现'),
        dict(strategy='S16',source='字幕0:00–0:10 /0:30–0:33 /16:16–16:18',claim='August $62,000、September $42,000 prop payouts；best setup约70%；单例3.5R',sample_dates='未给两套独立完整样本',comparability='出金不是规则回测；70%未指明A/B，单例不是固定R')]
    pd.DataFrame(author).to_csv(out/'author_claims.csv',index=False)
    if risk200:pd.concat(risk200,ignore_index=True).to_csv(out/'S16_author_risk200_examples.csv',index=False)
    text=['# 补充统计','仅参考，不参与标签。逐行yearly.csv按出场UTC年保留零笔年；2026为部分年份，黄金三段在scorecard.csv。',
        'costs_author_metrics.csv：三档N/W/L/Z、毛/净胜率、W/(W+L)、计划目标R与实测R、盈亏比及PF；author_claims.csv保存作者原样数字和不可比原因。',
        '各main规则套独立合并主测市场：*_merged_trades.csv、*_merged_random_1000.csv、*_merged.json；merged_market_weights.csv保存市场占比、实际起止及配对索引。',
        '合并乱买第k次按交易数加权同市场第k次，不平均百分位。沿用同一种子，跨市场可能相关，不是独立样本或组合回报。',
        '备选逐套见all_alternatives.csv；每市场按平均每笔净收益的最差/最好与main分别列，不用结果换主测。']
    alt=pd.DataFrame(ranges)
    if len(alt):
        for (sid,sym,tf),g in alt.groupby(['strategy','symbol','timeframe']):
            good=g.loc[g.mean_net_bps.notna()]
            if len(good):
                lo=good.mean_net_bps.min();hi=good.mean_net_bps.max()
                text.append(f"- {sid} {sym} {tf}：备选{lo:.6f}至{hi:.6f}bp；最差{','.join(good.loc[good.mean_net_bps==lo,'rule_set'])}，最好{','.join(good.loc[good.mean_net_bps==hi,'rule_set'])}；逐套N在CSV。")
    (ROOT/'supplementary_statistics.md').write_text('\n'.join(text)+'\n',encoding='utf-8')

def verify_sources():
    from core_extensions import verify
    verify()
    initial=json.loads((ROOT/'initial_freeze_hashes.json').read_text(encoding='utf-8-sig'))
    checked=[]
    for x in initial:
        p=ROOT/x['path'];h=file_sha(p);assert h==x['sha256'];checked.append(dict(path=x['path'],start=x['sha256'],end=h,passed=True))
    assert file_sha(ROOT/'docs/verdict_mapping.md')==initial[1]['sha256']
    unchanged=[]
    for n in ['s01_bollinger_rsi.py','s02_ma_cross.py','s12_macd_zero.py','s13_opening_breakout.py','common.py']:
        assert (ROOT/'strategies'/n).read_bytes()==(ROOT/'archive/baseline'/'strategies'/n).read_bytes()
        unchanged.append(dict(file=n,sha256=file_sha(ROOT/'strategies'/n),same=True))
    # List code differences without reading price/output directories.
    changes=[]
    for p in (ROOT/'archive/baseline'/'engine').glob('*.py'):
        q=ROOT/'engine'/p.name
        if p.read_bytes()!=q.read_bytes():changes.append(p.name)
    total=sum(p.stat().st_size for p in (ROOT/'cache').glob('*') if p.is_file());assert total<=2_000_000_000
    write_json(ROOT/'delivery_verification.json',dict(frozen=checked,old_strategies=unchanged,engine_changed=changes,cache_bytes=total,writes_confined_to=str(ROOT)))
    return checked,unchanged,changes

def write_ib_audit_document(df):
    mains=df.loc[(df['策略']=='S16')&(df['类型']=='主测')]
    if not len(mains):return
    lines=['# S16 策略自查','每个主测行先完成五项自查，之后才计算该行成绩；固定种子20261124。',
        '独立枚举从准备好的原始M1重建60分钟区间、完整M5/H1、设置、拒单、成交和逐分钟退出；不调用策略、core.run或resample，不借实际成交倒推状态。',
        '仍共享清洗OHLC、全日质量/复权输入及独立日历断档函数。未来扰动不改变时间戳和缺数布局，不能证明盘中预知截止分钟完整性。']
    for _,r in mains.iterrows():
        folder=RESULTS/r['代号'];e=json.loads((folder/'self_audit.json').read_text(encoding='utf-8'));b=e['boundary']
        lines+=['',r['代号'],f"五项{e['checks_passed']}/5；10笔/10个空仓未进场时刻；全量多{e['enumeration']['extra']}少{e['enumeration']['missing']}。",
            f"行政退出{b['administrative_exits']}笔/{b['administrative_share']:.2%}；原因{b['exit_reasons']}。"+(' 🔴超过10%，规定会话清仓与缺数/末尾已逐项拆分。' if b['administrative_share']>.1 else ''),
            '|未来截断UTC|通过|','|---|---|']
        lines += [f"|{x['cutoff']}|{x['passed']}|" for x in e['future']]
        sample=pd.read_csv(folder/'audit_trade_samples.csv')
        lines+=['','|独立入场UTC|方向|E|SL|TP|出场原因|','|---|---:|---:|---:|---:|---|']
        for _,s in sample.iterrows():lines.append(f"|{s.entry_time}|{s.direction}|{s.entry_price}|{s.initial_stop}|{s.take_profit}|{s.exit_reason}|")
        lines+=['','|未进场UTC|不满足项|','|---|---|']
        for _,n in pd.read_csv(folder/'audit_no_entries.csv').iterrows():lines.append(f'|{n.time}|{n.reason}|')
        lines+=['','|入场年|笔数|平均持仓分钟|多|空|','|---|---:|---:|---:|---:|']
        for _,z in pd.read_csv(folder/'audit_frequency.csv').iterrows():lines.append(f'|{int(z.year)}|{int(z.trades)}|{z.mean_hold_minutes:.2f}|{int(z.long)}|{int(z.short)}|')
    lines+=['','作者未提供A/B分别可比的年频率；每天最多一笔按纽约交易日实际成交逐日核对。2026为部分年份。',
        '60个开盘分钟逐个删除、冬夏令时、边界等号、H1只用M5开始前已收桶、缺截止分钟、拒单不计次数、形态消费、缺数首恢复O退出和截止C保护优先，都有假行情。',
        '原始分钟样本窗、独立全量账本、年度频率及边界统计在各主测audit_*、quality_and_warmup.csv；原机器第13条组合保留未决并计数。']
    (ROOT/'strategy_audits'/'16.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def report():
    from engine.batch import collect_summary
    df=collect_summary();df=df.loc[df['策略'].isin(['S14','S15','S16'])].copy()
    supplementary(df);verify_sources();write_ib_audit_document(df)
    lines=[];labels={};countmain={'活':0,'死':0,'说不清':0};audit_counts={}
    for sid in ('S14','S15','S16'):
        g=df.loc[df['策略']==sid];main=g.loc[(g['类型']=='主测')&g['规则套'].str.endswith('-main')]
        general=g.loc[(g['类型']=='通用')&g['规则套'].str.endswith('-main')]
        if sid=='S16':general=pd.concat([general,main],ignore_index=True)
        label=total_label(main.label,general.label) if len(main) else '未完成，不判决'
        labels[sid]=label;lines.append(f'{sid}：{label}。')
        for lab,n in main.label.value_counts().items():countmain[lab]+=int(n)
    lines+=['','均笔单位bp；名义金额1、不复利。乱买1000次；主测代理/直接身份按原计划。',
        '|策略/套|主测市场周期|笔数|净胜率|均笔净bp|乱买百分位|标签|作者宣称|','|---|---|---:|---:|---:|---:|---|---|']
    mains=df.loc[(df['类型']=='主测')&df['规则套'].str.endswith('-main')]
    claims={'S14':'近几周一张NASDAQ $5,600，无总体胜率','S15':'画面59.15%、PF4.15、1308笔（胜负合1306）','S16':'best setup约70%，未指A/B；出金非回测'}
    for _,r in mains.iterrows():
        lines.append(f"|{r['策略']}/{r['规则套']}|{r['品种']} {r['周期']}|{int(r.trades)}|{r.win_rate:.2%}|{r.mean_net_bps:.4f}|{r.random_percentile:.2f}|{r.label}|{claims[r['策略']]}|")
    lines+=['','S16总标签把类型=主测且规则套以-main结尾的A/B四行合在一起数；A/B补充列不参与总标签。']
    split=[]
    g=df.loc[df['策略']=='S16']
    for family in ('A','B'):
        one=g.loc[g['规则套']=='S16'+family+'-main'];a=one.loc[one['类型']=='主测'];gen=one.loc[one['类型'].isin(['主测','通用'])]
        split.append(dict(family=family,main_rows=len(a),alive=int((a.label=='活').sum()),dead=int((a.label=='死').sum()),unclear=int((a.label=='说不清').sum()),supplemental_label=total_label(a.label,gen.label) if len(a) else '未完成',participates_in_total=False))
    pd.DataFrame(split).to_csv(RESULTS/'S16_AB_supplement.csv',index=False)
    for s in split:lines.append(f"- S16{s['family']}补充：{s['supplemental_label']}，主测{s['main_rows']}行，活{s['alive']}/死{s['dead']}/说不清{s['unclear']}。")
    for sid in ('S14','S15','S16'):
        g=df.loc[df['策略']==sid];general=g.loc[g['类型']=='通用'];alt=g.loc[g['类型']=='备选']
        lines.append(f"- {sid}通用新增{len(general)}行："+'、'.join(f"{r['品种']} {r['label']}({r['mean_net_bps']:.3f}bp)" for r in general.to_dict('records'))+'。')
        if len(alt):lines.append(f"- {sid}备选均笔净收益范围{alt.mean_net_bps.min():.4f}至{alt.mean_net_bps.max():.4f}bp；逐市场最好/最差在supplementary_statistics.md。")
        changed=g.loc[(g.zero_label!=g.label)|(g.double_label!=g.label)]
        lines.append(f"- {sid}三档成本导致逐行标签变化{len(changed)}行；成本影响逐行见results/summary.csv。")
        totals=[]
        for title,col in [('零','zero_label'),('基础','label'),('翻倍','double_label')]:
            a=g.loc[(g['类型']=='主测')&g['规则套'].str.endswith('-main')]
            b=g.loc[(g['类型']=='通用')&g['规则套'].str.endswith('-main')]
            if sid=='S16':b=pd.concat([b,a],ignore_index=True)
            totals.append(title+':'+(total_label(a[col],b[col]) if len(a) else '未完成'))
        lines.append(f"- {sid}三档总标签："+'；'.join(totals)+'。')
        audits=[]
        for _,r in g.loc[g['类型']=='主测'].iterrows():
            p=RESULTS/r['代号']/'self_audit.json'
            if p.exists():audits.append(json.loads(p.read_text(encoding='utf-8')))
        audit_counts[sid]=min([e['checks_passed'] for e in audits],default=0)
        for e in audits:
            b=e['boundary'];policy=b.get('scheduled_session_closes',0);data=b.get('data_administrative_exits',b['administrative_exits'])
            lines.append(f"- {e['test']}五项自查{e['checks_passed']}/5；全量多{e['enumeration']['extra']}少{e['enumeration']['missing']}；行政{b['administrative_exits']}笔/{b['administrative_share']:.2%}（规定到点{policy}，缺数/断档/末尾{data}）。"+(' 🔴超过10%；原因已按规定到点与数据行政退出拆开，不是未解释的退出。' if b['administrative_share']>.1 else ''))
    old=[]
    for name in ('evidence.json','expansion_evidence.json','errata_evidence.json','round3_evidence.json','round4_evidence.json','opening_a_evidence.json','opening_extra_evidence.json','supplement_evidence.json','opening15_evidence.json','opening15_extra_evidence.json','ib_evidence.json','ib_oracle_evidence.json'):
        p=ROOT/'tests'/name
        if p.exists():old+=json.loads(p.read_text(encoding='utf-8'))
    passed=sum(bool(v['passed']) for v in old)
    lines+=['',f'验机{passed}/{len(old)}项；保护优先级表另149行（124适用）。四个原策略及common.py逐字未变；旧核心路径保留，机器新增见engine_changes.md。',
        '五项为：未来价格截断、10笔与10个未入场时刻、独立全量枚举、年度频率、边界及行政退出；详细证据在策略自查及各行audit_*文件。',
        '与勘误冲突：S14/S15-D11股票390改≥371、加密1440改≥1368、股票长假改E1；S16仍严格IB60分钟，行政边界与对照依勘误；具体冲突与疑问见规则疑问.md。',
        '局限：整日质量筛选盘中无法提前知道；固定成本假设、分钟内无tick顺序、无融资/借券/资金费；黄金缺2020Q1；代理不复现期货/期权美元盈亏。']
    import re
    questions=(ROOT/'docs/rule_questions.md').read_text(encoding='utf-8')
    question_count=len(re.findall(r'^\d+\. ',questions,re.M))
    lines.append(f'规则疑问{question_count}条；要紧的三项：S14回踩/FVG时序、S16影线备选的跨桶范围、S16缺数退出叠开盘TP的旧未决优先级。继承旧机器13条另行保留。')
    combo={'IB_gap_openTP_only':0,'IB_gap_openTP_dual':0}
    for _,r in df.loc[df['策略']=='S16'].iterrows():
        c=json.loads((RESULTS/r['代号']/'correction_counts.json').read_text(encoding='utf-8'))['triggers']
        for key in combo:combo[key]+=int(c.get(key,0))
    lines.append(f"S16缺数O退出叠开盘越TP的旧第13条组合：仅TP {combo['IB_gap_openTP_only']}次、兼碰SL {combo['IB_gap_openTP_dual']}次；保留原行为，假行情标未决。")
    # Rows required are frozen; count against both exact plans without invented rows.
    p=pd.read_csv(ROOT/'docs/plans/v2/test_plan.csv');q=pd.read_csv(ROOT/'docs/plans/v2b/test_plan.csv')
    required=list(p.loc[p['策略'].isin(['S14','S15']),'代号'])+list(q.loc[q['策略']=='S16','代号'])
    missing=[n for n in required if n not in set(df['代号'])]
    lines.append('未完成：'+('、'.join(missing) if missing else '无，40行完整。'))
    suspicious=df.loc[(df.trades==0)|(df.win_rate>=.95)]
    lines.append('零笔或净胜率≥95%的异常警戒行：'+('、'.join(suspicious['代号']) if len(suspicious) else '无。'))
    assert len(lines)<=130
    (ROOT/'batch_results.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    seconds=float(df.pipeline_seconds.sum())
    last=[f"{sid}：{labels[sid]}" for sid in ('S14','S15','S16')]+[
        f"主测{len(mains)}行：活{countmain['活']}、死{countmain['死']}、说不清{countmain['说不清']}",
        f"验机{passed}/{len(old)}；自查S14 {audit_counts['S14']}/5、S15 {audit_counts['S15']}/5、S16 {audit_counts['S16']}/5",
        f'规则疑问{question_count}条；六个冻结哈希交货一致，四原策略逐字不变。',
        f"跑完{len(df)}行，未完{len(missing)}行；平均{seconds/len(df):.2f}秒/行（各行流程计时，非总墙钟）",
        '主测不随结果调整。']
    report.last_lines=last
    return labels

if __name__=='__main__':
    install();last_lines=None
    try:
        print(report(),flush=True);last_lines=report.last_lines
    finally:save_access('access_finish.json')
    if last_lines is not None:(ROOT/'LAST.txt').write_text('\n'.join(last_lines)+'\n',encoding='utf-8')
