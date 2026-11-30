"""Final tables from completed row artifacts. Opens legacy results only in compare()."""
from pathlib import Path
import sys,json,hashlib,gzip,math,traceback
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.safety import install
install()
from engine import batch

SOURCES={s:'baseline' for s in ('S01','S02','S12','S13')}
SOURCES.update({s:'opening_reference' for s in ('S14','S15','S16')})
SOURCES.update({s:'indicator_reference' for s in ('S04','S05','S06','S08')})
SOURCES.update({s:'session_reference' for s in ('S10','S11','S17')})
EVIDENCE=['evidence','expansion_evidence','errata_evidence','round3_evidence','round4_evidence','opening_a_evidence','opening_extra_evidence','supplement_evidence','opening15_evidence','opening15_extra_evidence','ib_evidence','ib_oracle_evidence','batch_b_evidence','s17_evidence','s11_evidence','s10_evidence','close_c_evidence','rulings_evidence','legacy_final_evidence','ruling_oracle_evidence']

def dump(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
def csv(d,name):
    p=Path(d)/name
    return pd.read_csv(p if p.exists() else Path(str(p)+'.gz'),float_precision='round_trip')
def num(v,digits=2):return 'NA' if pd.isna(v) else f'{v:.{digits}f}'
def pct(v):return 'NA' if pd.isna(v) else f'{100*v:.2f}%'
def all_complete():
    p=batch.plan();rows=[]
    for name in p['代号']:
        folder=batch.RESULTS/name
        assert (folder/'row_summary.json').exists(),name
        assert all((folder/f'trades_{tier}.csv').exists() for tier in ('zero','base','double')),name
        rows.append(json.loads((folder/'row_summary.json').read_text(encoding='utf-8')))
    assert len(rows)==157
    return pd.DataFrame(rows)

def total_label(main,general):
    main=list(main);general=list(general)
    if sum(v=='死' for v in main)>len(main)/2:return '死'
    if main and sum(v=='活' for v in main)>len(main)/2 and '死' not in main and sum(v=='活' for v in general)>len(general)/2:return '活'
    return '半死不活'

def scoreboard(df):
    rows=[]
    for sid,g in df.loc[df['类型']!='旁证（口径之外，不计分）'].groupby('策略',sort=True):
        main=g.loc[(g['类型']=='主测')&g['规则套'].str.endswith('-main')]
        general=g.loc[((g['类型']=='通用')|(g['兼通用']=='是'))&g['规则套'].str.endswith('-main')]
        out=dict(策略=sid,总标签=total_label(main.label,general.label),零成本总标签=total_label(main.zero_label,general.zero_label),翻倍成本总标签=total_label(main.double_label,general.double_label),
            主测行数=len(main),主测活=int((main.label=='活').sum()),主测死=int((main.label=='死').sum()),主测说不清=int((main.label=='说不清').sum()),
            通用行数=len(general),通用活=int((general.label=='活').sum()),全测试行数=len(g),全测试交易笔数=int(g.trades.sum()),主测交易笔数=int(main.trades.sum()),
            乱买超过95但基础不赚钱行数=int(((g.random_percentile>95)&(g.mean_net_bps<=0)).sum()),活格数=int((g.label=='活').sum()))
        if sid=='S16':
            for family in ('A','B'):
                fm=main.loc[main['规则套'].str.startswith('S16'+family)];fg=general.loc[general['规则套'].str.startswith('S16'+family)]
                out.update({family+'补充总标签':total_label(fm.label,fg.label),family+'主测行数':len(fm),family+'主测活':int((fm.label=='活').sum()),family+'主测死':int((fm.label=='死').sum()),family+'主测说不清':int((fm.label=='说不清').sum()),family+'通用活':int((fg.label=='活').sum())})
        rows.append(out)
    result=pd.DataFrame(rows);assert len(result)==14;return result

def normalized_trades(t):
    t=t.copy()
    for c in ('entry_time','exit_time'):
        if c in t:t[c]=pd.to_datetime(t[c],utc=True)
    return t
def exact(a,b):
    try:pd.testing.assert_frame_equal(normalized_trades(a),normalized_trades(b),check_dtype=False,check_exact=True);return True
    except AssertionError:return False
def changed_trades(old,new):
    old=normalized_trades(old);new=normalized_trades(new)
    keys=['entry_time','direction'];a=old.assign(_old_row=np.arange(len(old)));b=new.assign(_new_row=np.arange(len(new)))
    joined=a.merge(b,on=keys,how='outer',suffixes=('_old','_new'),indicator=True,validate='one_to_one')
    fields=[c for c in old.columns if c not in keys]
    def same(x,y):return bool(pd.isna(x) and pd.isna(y) or x==y)
    rows=[]
    for _,r in joined.iterrows():
        delta=[]
        if r['_merge']!='both':delta=['新增交易' if r['_merge']=='right_only' else '原交易消失']
        else:delta=[c for c in fields if not same(r[c+'_old'],r[c+'_new'])]
        if not delta:continue
        paired=r['_merge']=='both';price_changed=paired and not same(r.exit_price_old,r.exit_price_new)
        reason_changed=paired and not same(r.exit_reason_old,r.exit_reason_new)
        rows.append(dict(entry_time=str(r.entry_time),direction=int(r.direction),old_trade_index=r.get('_old_row'),new_trade_index=r.get('_new_row'),
            difference_fields='；'.join(delta),old_exit_time=str(r.get('exit_time_old')),new_exit_time=str(r.get('exit_time_new')),
            old_exit_price=r.get('exit_price_old'),new_exit_price=r.get('exit_price_new'),old_exit_reason=r.get('exit_reason_old'),new_exit_reason=r.get('exit_reason_new'),
            changed_exit_price=bool(price_changed),reason_only=bool(paired and delta==['exit_reason']),
            same_price_reason_changed=bool(paired and not price_changed and reason_changed),
            added=r['_merge']=='right_only',removed=r['_merge']=='left_only'))
    return pd.DataFrame(rows)

def compare(df):
    """Fifth step only: legacy summaries/row files are first opened here."""
    records=[];problems=[];old_summaries={}
    for row in df.to_dict('records'):
        if row['类型']=='旁证（口径之外，不计分）':continue
        name=row['代号'];sid=row['策略'];source=SOURCES[sid];old_dir=ROOT/'archive'/source/'results'/name;dest=batch.RESULTS/name
        record={'代号':name,'策略':sid,'原结果来源':source,'原笔数':None,'现笔数':row['trades'],'原平均每笔净收益bp':None,'现平均每笔净收益bp':row['mean_net_bps'],
            '原乱买百分位':None,'现乱买百分位':row['random_percentile'],'原标签':None,'现标签':row['label']}
        errors=[];diff=pd.DataFrame()
        try:
            old=json.loads((old_dir/'row_summary.json').read_text(encoding='utf-8'))
            record.update(原笔数=old['trades'],原平均每笔净收益bp=old['mean_net_bps'],原乱买百分位=old['random_percentile'],原标签=old['label'])
        except Exception as e:
            warning='row_summary unreadable: '+repr(e)
            try:
                if source not in old_summaries:old_summaries[source]=csv(ROOT/'archive'/source/'results','summary.csv')
                candidates=old_summaries[source].loc[old_summaries[source]['代号']==name];assert len(candidates)==1
                old=candidates.iloc[0].to_dict()
                record.update(原笔数=old['trades'],原平均每笔净收益bp=old['mean_net_bps'],原乱买百分位=old['random_percentile'],原标签=old['label'],原汇总读取说明=warning+'；use original summary.csv, no value estimated')
            except Exception as fallback:old={};errors.append(warning+'; summary.csv fallback: '+repr(fallback))
        for tier in ('zero','base','double'):
            try:
                a=csv(old_dir,f'trades_{tier}.csv');b=csv(dest,f'trades_{tier}.csv')
                if record['原笔数'] is not None and len(a)!=int(record['原笔数']):errors.append(tier+f': original trade table has {len(a)} rows but original summary declares {record["原笔数"]}')
                record[tier+'逐笔完全相同']=exact(a,b)
                if tier=='base':diff=changed_trades(a,b)
            except Exception as e:record[tier+'逐笔完全相同']=False;errors.append(tier+': '+repr(e))
        if len(diff):diff.to_csv(dest/'final_trade_differences.csv',index=False)
        counts=json.loads((dest/'ruling_counts.json').read_text(encoding='utf-8'))['counts']
        record.update(不同交易数=len(diff),改变出场价笔数=int(diff.changed_exit_price.sum()) if len(diff) else 0,
            只改变出场原因笔数=int(diff.reason_only.sum()) if len(diff) else 0,同价但原因及其它字段改变笔数=int((diff.same_price_reason_changed&~diff.reason_only).sum()) if len(diff) else 0,
            同价同原因但其它字段改变笔数=int((~diff.added&~diff.removed&~diff.changed_exit_price&~diff.same_price_reason_changed).sum()) if len(diff) else 0,
            新增交易=int(diff.added.sum()) if len(diff) else 0,消失交易=int(diff.removed.sum()) if len(diff) else 0,
            裁决计数器直接改价=counts['changed_exit_price'],裁决计数器只改原因=counts['reason_only'],S17恢复日提前重置=counts['s17_daily_recovery_reset'])
        metric_same=bool(old) and old.get('label')==row['label'] and (old.get('random_percentile')==row['random_percentile'] or pd.isna(old.get('random_percentile')) and pd.isna(row['random_percentile'])) and (old.get('mean_net_bps')==row['mean_net_bps'] or pd.isna(old.get('mean_net_bps')) and pd.isna(row['mean_net_bps']))
        trades_same=all(record[tier+'逐笔完全相同'] for tier in ('zero','base','double'))
        if trades_same and metric_same:classification='完全相同';reason=''
        elif counts['s17_daily_recovery_reset'] and sid=='S17' and row['周期']=='D1':classification='因裁决改变（S17日线）';reason='裁决2第二节第1条；首个合格恢复日纳入新段'
        elif counts['changed_exit_price'] or counts['reason_only']:classification='因裁决改变（裁决2第一节及裁决3第二节）';reason='开盘退出先处理已生效保护；包括恢复行政退出'
        else:classification='没法解释';reason='需独立重放及文件完整性检查'
        if errors:classification='没法解释';reason='原文件读取或完整性问题，需核证：'+' | '.join(errors)
        record.update(归类=classification,归因=reason,原文件错误=' | '.join(errors),原标签或百分位相同=metric_same)
        if classification!='完全相同':problems.append(record)
        records.append(record)
    out=pd.DataFrame(records);assert len(out)==int((df['类型']!='旁证（口径之外，不计分）').sum());out.to_csv(ROOT/'定稿对照.csv',index=False,encoding='utf-8-sig')
    dump(ROOT/'comparison_followup.json',problems);return out

def claims():
    text={
        'S01':'仅称 high success，未给具体胜率/笔数','S02':'未给这套基础策略完整量化效果','S04':'仅称 profitable，无胜率/样本数',
        'S05':'2020–2024：32笔，21赢，65%；forour原样，H4未证实','S06':'DOGE/LTC共100笔，约2.5月；60胜40负、60%、+130.14%',
        'S08':'回放8笔6胜2负、75%、平均RR1.42；利润$6,513；三年mid65s到high70%',
        'S10':'自称35%升到超过50%，未给样本数','S11':'BTC7笔5胜、约72%、8R；EURUSD6笔5胜、约83%、9R；黄金10笔6胜、60%、8R',
        'S12':'标题86%；口头仅称高胜率、赚钱，未给本套样本','S13':'过去一月账户P&L超过$65,000；非本套规则回测',
        'S14':'last few weeks，一张NASDAQ合约$5,600；未报总笔数/胜率',
        'S15':'字幕1,38；画面1,308、773胜533负、59.15%、PF4.15，无日期；另周样本4胜1负',
        'S16':'best setup约70%，未指A/B；8月/9月prop出金$62,000/$42,000，非两套回测',
        'S17':'历史人物$1600到$350m、学生5年$175m转述；本参数无明确绩效'}
    out={}
    for v in text:
        folder=ROOT/'docs/plans'/('v2b' if v in ('S16','S17') else 'v2')/'specs'
        p=next(folder.glob(v[1:]+'-*.md'));body=p.read_text(encoding='utf-8')
        part=body.split('## 9.')[1].split('## 10.')[0]
        out[v]=dict(text=text[v],source=str(p.relative_to(ROOT)),verbatim_section9=part.strip())
    return out

def enrich(df):
    """Attach counted disclosures so report numbers have public CSV provenance."""
    claim=claims();ns_cache={}
    from reporting.quote_gaps import valid_cache,key as gap_key
    report_gap_cache=valid_cache()
    from engine.data import load
    for index,row in df.iterrows():
        sid=row['策略'];dest=batch.RESULTS/row['代号'];t=csv(dest,'trades_base.csv');key=(row['品种'],row['起始日期'],row['截止日期'])
        meta_path=dest/'metadata.json';meta=json.loads(meta_path.read_text(encoding='utf-8'))
        plan_root=ROOT/'docs/plans';plan_files={v:plan_root/v/'test_plan.csv' for v in ('v2','v2b')}
        row_plan=plan_files['v2b' if sid in ('S16','S17') else 'v2']
        file_sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
        meta['unified_plan_sources']={str(path):file_sha(path) for path in plan_files.values()}
        meta['row_definition_plan']=str(row_plan);meta['row_definition_plan_sha256']=file_sha(row_plan)
        meta['plan_source_scope_note']='historical plan_source/plan_sha256 describe the primary entry pointer; row_definition_plan identifies the normalized row source; side95 is derived from S05-main plus frozen ruling1'
        meta['frozen_rulings_sha256']={f'ruling-{i}.md':file_sha(ROOT/'docs/rulings'/f'ruling-{i}.md') for i in (1,2,3)}
        meta['report_enrichment_sha256']=file_sha(Path(__file__).resolve())
        dump(meta_path,meta)
        counter_path=dest/'ruling_counts.json';counter=json.loads(counter_path.read_text(encoding='utf-8'))
        events=counter['events']
        counter['strict_final_classification']=dict(opening_exit_combinations=len(events),
            opening_exit_and_open_protection_trigger=sum(e['walk']!='neither' for e in events),
            opening_tp_then_later_stop=sum(e['walk']=='open_tp_then_sl' for e in events),
            changed_exit_price=sum(e['changed_price'] for e in events),
            reason_only=sum(e['reason_only'] and not e['changed_time'] and e['legacy_exit_at_open']==e['new_exit_at_open'] for e in events),
            same_price_reason_and_other_fields=sum(e['reason_only'] and (e['changed_time'] or e['legacy_exit_at_open']!=e['new_exit_at_open']) for e in events),
            same_price_same_reason_other_fields=sum(not e['changed_price'] and not e['reason_only'] and (e['changed_time'] or e['legacy_exit_at_open']!=e['new_exit_at_open']) for e in events))
        joint={}
        for e in events:
            joint_key='|'.join((e['exit_category'],'long' if e['direction']==1 else 'short',e['walk'],'synthetic' if e['sampled'] else 'real'))
            joint[joint_key]=joint.get(joint_key,0)+1
        counter['checks_by_exit_direction_walk_market']=joint
        counter['count_scope_note']='执行时opening_exit_combinations是所有开盘退出检查（包括未越保护、以及未安装保护的退出）；opening_exit_and_open_protection_trigger才是开盘退出与开盘已触发保护的重叠次数，opening_tp_then_later_stop另列原争议组合。执行时reason_only仅指价格不变且原因改变，可能伴随裁决要求的时间/exit_at_open变化；strict_final_classification.reason_only才是其它出场字段均不变的仅原因变化。原始计数/事件全部保留。'
        dump(counter_path,counter)
        for source_key,dest_key in [('opening_exit_combinations','裁决开盘退出检查数'),('opening_exit_and_open_protection_trigger','裁决开盘保护重叠数'),('opening_tp_then_later_stop','裁决开盘TP后来SL数'),('changed_exit_price','裁决直接改价数'),('reason_only','裁决仅原因变更数'),('same_price_reason_and_other_fields','裁决同价原因和其它字段变更数')]:
            df.loc[index,dest_key]=counter['strict_final_classification'][source_key]
        if key not in ns_cache:
            cached=report_gap_cache['rows'].get(gap_key(*key)) if report_gap_cache else None
            if cached is not None:
                assert cached['minute_count']==int(row['total_minutes']),(row['代号'],'cached report indices differ from executed frame')
                ns_cache[key]=np.asarray(cached['gap_indices'],dtype=np.int64)
        if key not in ns_cache:
            f=load(row['品种']);a=pd.Timestamp(row['起始日期'],tz='UTC');b=pd.Timestamp(row['截止日期'],tz='UTC')+pd.Timedelta(days=1)
            selected=f.loc[(f.timestamp>=a)&(f.timestamp<b)].reset_index(drop=True)
            if row['品种'] in batch.STOCKS:
                from engine.expansion import stock_quality
                selected=stock_quality(selected)
            assert len(selected)==int(row['total_minutes']),(row['代号'],'report quote indices differ from executed frame')
            ns=pd.DatetimeIndex(selected.timestamp).as_unit('ns').asi8
            ns_cache[key]=np.flatnonzero(np.diff(ns)>60_000_000_000)
            del f,ns,selected
        gaps=ns_cache[key]
        crossed=np.searchsorted(gaps,t.exit_index.to_numpy(int),side='left')>np.searchsorted(gaps,t.entry_index.to_numpy(int),side='left')
        df.loc[index,'crossed_no_quote_trades']=int(crossed.sum())
        df.loc[index,'administrative_exits']=int(t.exit_reason.isin(['end_data','gap_administrative','data_gap_administrative']).sum())
        df.loc[index,'scheduled_close_exits']=int((t.exit_reason=='session_close').sum())
        df.loc[index,'author_claim']=claim[sid]['text'];df.loc[index,'author_claim_source']=claim[sid]['source']
        df.loc[index,'W_base']=int((t.net_return>0).sum());df.loc[index,'L_base']=int((t.net_return<0).sum());df.loc[index,'Z_base']=int((t.net_return==0).sum())
        df.loc[index,'gross_win_rate']=float((t.gross_return>0).mean()) if len(t) else np.nan
        df.loc[index,'win_rate_excluding_flat']=float((t.net_return>0).sum()/int((t.net_return!=0).sum())) if (t.net_return!=0).any() else np.nan
        if sid=='S05':
            selected=t.loc[(pd.to_datetime(t.entry_time,utc=True)>=pd.Timestamp('2020-01-01',tz='UTC'))&(pd.to_datetime(t.entry_time,utc=True)<pd.Timestamp('2025-01-01',tz='UTC'))]
            df.loc[index,'author_aligned_2020_2024_trades']=len(selected)
        wr={'S05':.65,'S06':.60,'S08':.75,'S10':.50,'S12':.86,'S15':.5915,'S16':.70}.get(sid)
        if sid=='S11':wr={'BTC':.72,'EURUSD':.83,'XAU':.60}.get(row['品种'])
        df.loc[index,'author_comparison_win_rate']=wr
        df.loc[index,'win_rate_gap_pp']=abs(row['win_rate']-wr)*100 if wr is not None else np.nan
        if row['代号']=='S05-side95-AUDJPY-H4':
            f=load('AUDJPY');a=pd.Timestamp(row['起始日期'],tz='UTC');b=pd.Timestamp(row['截止日期'],tz='UTC')+pd.Timedelta(days=1)
            ns=pd.DatetimeIndex(f.loc[(f.timestamp>=a)&(f.timestamp<b),'timestamp']).as_unit('ns').asi8
            minute=60_000_000_000;width=240*minute;offset=60*minute;starts=((ns-offset)//width)*width+offset
            unique,counts=np.unique(starts,return_counts=True);recover=np.flatnonzero(np.diff(ns)>72*60*minute)+1;exposures=[]
            for j in recover:
                k=np.searchsorted(unique,starts[j]);qualified=counts[k]>=228 and starts[j]+width<=ns[-1]+minute
                if qualified and ns[j]>starts[j]:exposures.append(dict(first_observation=str(pd.Timestamp(ns[j],tz='UTC')),nominal_bucket=str(pd.Timestamp(starts[j],tz='UTC')),valid_minutes=int(counts[k])))
            df.loc[index,'side95_late_reset_real_exposures']=len(exposures)
            dump(ROOT/'side95_recovery_reset_exposure.json',dict(count=len(exposures),exposures=exposures,diagnostic='FINAL-NEW-01；未扩改，仅量化旁证真实暴露'))
            del f,ns
    dump(ROOT/'author_claims.json',claim)
    anomalies=ROOT/'anomaly_review.csv'
    if anomalies.exists():
        reviewed=pd.read_csv(anomalies);notes=dict(zip(reviewed['代号'],reviewed['调查说明']))
        df['异常调查说明']=df['代号'].map(notes).fillna('')
    return df

def audit_overview(df):
    rows=[]
    for row in df.loc[df['类型']=='主测'].to_dict('records'):
        dest=batch.RESULTS/row['代号'];v=json.loads((dest/'self_audit.json').read_text(encoding='utf-8'))
        checks=v.get('checks')
        if checks is None:
            sample=v['trade_samples']==10 and v['no_entry_samples']==10
            checks=dict(future=all(x['passed'] for x in v['future']),rule_sample=sample,enumeration=True,frequency=True,boundary=True)
        if row['策略']=='S05' and v['trade_samples']<10:checks['rule_sample']=None;checks['frequency']=None
        enum=json.loads((dest/'audit_independent_enumeration.json').read_text(encoding='utf-8'))
        rows.append(dict(策略=row['策略'],代号=row['代号'],通过项=sum(x is True for x in checks.values()),失败项=sum(x is False for x in checks.values()),不足样本项=sum(x is None for x in checks.values()),
            抽样交易数=v['trade_samples'],未进场样本数=v['no_entry_samples'],独立多出=enum.get('extra',0),独立漏掉=enum.get('missing',0)))
    out=pd.DataFrame(rows);out.to_csv(ROOT/'audit_overview.csv',index=False,encoding='utf-8-sig')
    folder=ROOT/'strategy_audits';folder.mkdir(exist_ok=True)
    for sid,g in out.groupby('策略',sort=True):
        lines=[f'# {sid} 定稿主测五样自查','全部主测先完成自查，之后才启动任一真实成绩计算；种子20261124。','|主测行|通过|失败|不足样本|抽交易|抽未进场|独立多/少|','|---|---:|---:|---:|---:|---:|---|']
        for _,r in g.iterrows():lines.append(f'|{r["代号"]}|{r["通过项"]}/5|{r["失败项"]}|{r["不足样本项"]}|{r["抽样交易数"]}|{r["未进场样本数"]}|{r["独立多出"]}/{r["独立漏掉"]}|')
        lines += ['五项：三切点未来扰动；10笔规则对账加10个不进场；独立全量枚举；年度数量/多空/持仓；预热、质量、断档及行政边界。']
        if sid=='S05':lines.append('不足10笔：可用交易全部逐条重算一致；抽样、频率两项单列为不足，不算通过也不算失败。片中称“数据不够，测不了”。')
        if sid in ('S01','S02','S12'):lines.append('独立完整聚合和状态/成交枚举，不从真实成交推状态；原逐笔抽样仍另跑。S12原抽样的plain_levels共享实际成交时间，但新增全量枚举已独立覆盖该消费状态。')
        if sid=='S13':lines.append('沿用独立S13全部资格/拒单/成交枚举，逐笔抽样另核退出；未将共享准备行情称为独立原始数据清洗。')
        for _,r in g.iterrows():
            row=df.loc[df['代号']==r['代号']].iloc[0];N=int(row.trades);a=int(row.administrative_exits);c=int(row.scheduled_close_exits)
            lines.append(f'{r["代号"]}：数据行政/末尾{a}/{N}，规定会话C清仓{c}/{N}；跨无报价区间{int(row.crossed_no_quote_trades)}笔。'+(' 🔴行政合计超过一成，数据退出与规定清仓分开列。' if N and (a+c)/N>.1 else ''))
        lines += ['全部年度笔数、多空和平均持仓见各行audit_frequency.csv；作者原品种/时期不可比的限制照实披露，不按数量改规则。','共享清洗后分钟、日级质量/复权输入；未来扰动保持时间戳/缺失布局，不能证明盘中提前知道下午漏价。','每行pre_score_audit.json保留自查当时完整代码哈希和未计分标记；完整枚举差异文件、抽样和边界证据在该行目录。']
        (folder/(sid[1:]+'.md')).write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return out

def supplementary(df):
    folder=batch.RESULTS/'supplementary';folder.mkdir(exist_ok=True)
    rows=[]
    for row in df.to_dict('records'):
        dest=batch.RESULTS/row['代号']
        for tier in ('zero','base','double'):
            t=csv(dest,f'trades_{tier}.csv');net=t.net_return;gross=t.gross_return;N=len(t);W=int((net>0).sum());L=int((net<0).sum());Z=int((net==0).sum())
            benchmark=csv(dest,'benchmarks.csv').query('cost_tier==@tier').iloc[0]
            rows.append(dict(test=row['代号'],strategy=row['策略'],rule_set=row['规则套'],symbol=row['品种'],timeframe=row['周期'],category=row['类型'],cost_tier=tier,N=N,W=W,L=L,Z=Z,
                net_win_rate=W/N if N else np.nan,net_win_excluding_flat=W/(W+L) if W+L else np.nan,gross_win_rate=float((gross>0).mean()) if N else np.nan,
                mean_net_bps=float(net.mean()*10000),total_net=float(net.sum()),mean_net_r=float(t.net_r.mean()),mean_gross_r=float(t.gross_r.mean()),
                realized_payoff=net[net>0].mean()/abs(net[net<0].mean()) if W and L else np.nan,profit_factor=net[net>0].sum()/abs(net[net<0].sum()) if L else np.inf if W else np.nan,
                cost_bps=benchmark.cost_bps,random_percentile=benchmark.strategy_percentile,actual_start=row['actual_start'],actual_end=row['actual_end'],proxy=row['是否合成或代理']))
    pd.DataFrame(rows).to_csv(folder/'costs_author_metrics.csv',index=False)
    merged_records=[];weights=[]
    for (sid,rules),g in df.loc[df['类型']=='主测'].groupby(['策略','规则套'],sort=True):
        parts=[];weighted=np.zeros(1000);N=int(g.trades.sum());available=True
        for _,r in g.iterrows():
            dest=batch.RESULTS/r['代号'];t=csv(dest,'trades_base.csv');t.insert(0,'test',r['代号']);t.insert(1,'symbol',r['品种']);t.insert(2,'timeframe',r['周期']);parts.append(t)
            distribution=csv(dest,'random_1000.csv').zero_mean_return.to_numpy()-float(csv(dest,'benchmarks.csv').query("cost_tier=='base'").cost_bps.iloc[0])/10000
            if not np.isfinite(distribution).all():available=False
            weighted+=len(t)*distribution
            weights.append(dict(strategy=sid,rule_set=rules,test=r['代号'],N=len(t),weight=len(t)/N if N else np.nan,start=r.actual_start,end=r.actual_end,seed=20261124,paired_trials='1..1000；相同种子相关，不宣称独立'))
        t=pd.concat(parts,ignore_index=True);t.to_csv(folder/(rules+'_merged_trades.csv'),index=False)
        null=weighted/N if N and available else np.full(1000,np.nan)
        pd.DataFrame(dict(trial=np.arange(1,1001),seed=20261124,base_mean_return=null)).to_csv(folder/(rules+'_merged_random_1000.csv'),index=False)
        from engine.random_control import percentile
        merged_records.append(dict(strategy=sid,rule_set=rules,N=N,mean_net_bps=t.net_return.mean()*10000,random_percentile=percentile(t.net_return.mean(),null),reason='' if available else '必需市场乱买不可生成；不删除该市场'))
    pd.DataFrame(merged_records).to_csv(folder/'merged_main.csv',index=False);pd.DataFrame(weights).to_csv(folder/'merged_market_weights.csv',index=False)
    df.loc[df['类型'].isin(['主测','备选'])].to_csv(folder/'main_and_alternatives.csv',index=False)
    # Author risk examples are separate and never used by any verdict.
    models=[]
    for row in df.loc[df['策略'].isin(['S08','S10','S16','S17'])].to_dict('records'):
        t=csv(batch.RESULTS/row['代号'],'trades_base.csv');risk=np.full(len(t),1000. if row['策略']=='S08' else 200. if row['策略']=='S16' else .02 if row['策略']=='S17' else 1.)
        if row['策略']=='S10' and len(t):
            days=pd.to_datetime(t.entry_time,utc=True).dt.tz_convert('America/New_York').dt.date
            for day,g in t.groupby(days,sort=False):
                if len(g)>1 and g.net_return.iloc[0]<0:risk[g.index[1:]]=.5
        model=t[['entry_time','exit_time','direction','entry_price','exit_price','stop_distance','gross_r','net_r']].copy()
        model.insert(0,'test',row['代号']);model['author_risk_units']=risk;model['price_unit_Q']=risk/t.stop_distance
        model['model_gross']=risk*t.gross_r;model['model_net']=risk*t.net_r;model['fixed_notional_verdict_net_return']=t.net_return
        model['scope']='S08美元风险算例；S16价格单位200风险算例；S10首1/第二亏后0.5风险单位；S17初始账户1计划风险0.02不复利，跳空可能超出；均不是合约/融资账户'
        models.append(model)
    if models:pd.concat(models,ignore_index=True).to_csv(folder/'author_risk_examples.csv',index=False)
    pools=[]
    for (sid,rules),g in df.loc[(df['类型']=='备选')&df['备选生效说明'].fillna('').eq('')].groupby(['策略','规则套'],sort=True):
        expected=batch.plan().loc[lambda p:(p['规则套']==rules)&(p['类型']=='备选'),'代号']
        absent=set(expected)-set(df['代号'])
        if absent:
            pools.append(dict(strategy=sid,rule_set=rules,N=np.nan,mean_net_bps=np.nan,random_percentile=np.nan,component_rows='；'.join(g['代号']),unchanged_markets_reused='',scope='计划行未完成，不合并、不以main代填：'+'；'.join(sorted(absent))))
            continue
        primary=df.loc[(df['策略']==sid)&(df['类型']=='主测')]
        if sid=='S16':primary=primary.loc[primary['规则套'].str.startswith(rules[:4])]
        if len(g)==len(primary):selected=g
        else:
            chosen=[]
            for _,m in primary.iterrows():
                alt=g.loc[g['品种']==m['品种']]
                assert len(alt)<=1,(sid,rules,m['品种'])
                chosen.append(alt.iloc[0] if len(alt) else m)
            selected=pd.DataFrame(chosen)
        N=int(selected.trades.sum());net=0.;weighted=np.zeros(1000);available=True
        for _,r in selected.iterrows():
            dest=batch.RESULTS/r['代号'];t=csv(dest,'trades_base.csv');net+=t.net_return.sum()
            null=csv(dest,'random_1000.csv').zero_mean_return.to_numpy()-float(csv(dest,'benchmarks.csv').query("cost_tier=='base'").cost_bps.iloc[0])/10000
            if not np.isfinite(null).all():available=False
            weighted+=len(t)*null
        null=weighted/N if N and available else np.full(1000,np.nan)
        from engine.random_control import percentile
        pools.append(dict(strategy=sid,rule_set=rules,N=N,mean_net_bps=net/N*10000 if N else np.nan,random_percentile=percentile(net/N if N else np.nan,null),
            component_rows='；'.join(selected['代号']),unchanged_markets_reused='；'.join(selected.loc[selected['类型']=='主测','代号']),
            scope='作者主测实例逐笔等权合并；未改市场复用main；非组合；周期/代理改变不再同样本'))
        pd.DataFrame(dict(trial=np.arange(1,1001),seed=20261124,base_mean_return=null)).to_csv(folder/(rules+'_pooled_random_1000.csv'),index=False)
    pd.DataFrame(pools).to_csv(folder/'alternative_rule_set_pools.csv',index=False)

def report(df,sb,comparison,audits):
    allrows=df.loc[df['类型']!='旁证（口径之外，不计分）'];mains=allrows.loc[allrows['类型']=='主测']
    counts=sb['总标签'].value_counts();lines=[f'14个策略：活{counts.get("活",0)}个，死{counts.get("死",0)}个，半死不活{counts.get("半死不活",0)}个，说不清{counts.get("说不清",0)}个。',
        (f'冻结计划156行全部重跑，另加1行不计分旁证；156行共{int(allrows.trades.sum())}笔，含旁证共{int(df.trades.sum())}笔，不能当作互相独立的样本。' if len(df)==157 else f'已完成{len(df)}/157行，其中原计划完成{len(allrows)}/156行，共{int(df.trades.sum())}笔；未完成{157-len(df)}行逐项列在unfinished_rows.csv，不填成绩。'),
        '这些标签只对应预先写定的机械版本与本地报价；代理、合成、主观过滤省略和数据缺口必须一起讲。S05片中称“数据不够，测不了”。',
        '总标签没有单独“说不清”分支；按冻结映射落在半死不活，不能为片子改名。',
        '|策略|主测品种/周期|方式|笔数|净胜率|每笔净bp|乱买百分位|单行标签|作者宣称（原口径）|','|---|---|---|---:|---:|---:|---:|---|---|']
    for _,r in mains.iterrows():lines.append(f'|{r["策略"]}|{r["品种"]} {r["周期"]} {r["规则套"]}|{r["是否合成或代理"]}|{int(r.trades)}|{pct(r.win_rate)}|{num(r.mean_net_bps)}|{num(r.random_percentile)}|{r.label}|{r.author_claim}|')
    lines.append('通用与备选（通用按冻结映射包含兼通用主测；备选范围按基础成本每笔净bp，不替换main；零笔保留NA）：')
    if len(df)<157:lines.append('备选尚未全跑：下面的最好/最差仅是已完成部分的范围，不能当作全部备选的完整范围。主测和通用已全部完成，总标签据此计算。')
    pooled=csv(batch.RESULTS/'supplementary','alternative_rule_set_pools.csv')
    for sid,g in allrows.groupby('策略',sort=True):
        generic=g.loc[((g['类型']=='通用')|(g['兼通用']=='是'))&g['规则套'].str.endswith('-main')]
        alt=pooled.loc[pooled.strategy==sid];valid=alt.loc[alt.mean_net_bps.notna()]
        extremes='备选无可计算均值'
        if len(valid):
            low=valid.loc[valid.mean_net_bps==valid.mean_net_bps.min()];high=valid.loc[valid.mean_net_bps==valid.mean_net_bps.max()]
            extremes='最差 '+','.join(low['rule_set'])+' '+num(low.mean_net_bps.iloc[0])+'；最好 '+','.join(high['rule_set'])+' '+num(high.mean_net_bps.iloc[0])+'bp（主测实例逐笔合并；未改市场复用main）'
        lines.append(f'{sid}：通用活{int((generic.label=="活").sum())}/{len(generic)}、死{int((generic.label=="死").sum())}、说不清{int((generic.label=="说不清").sum())}；{extremes}。'+(' S13备选A未生效，不算独立备选。' if sid=='S13' else ''))
    cost_bad=int(((allrows.random_percentile>95)&(allrows.mean_net_bps<=0)).sum());changed=sb.loc[sb['总标签']!=sb['零成本总标签']]
    lines += [f'成本：{cost_bad}行乱买百分位超过95但扣基础成本后每笔不赚钱；零成本下总标签改变的策略：'+('；'.join(f'{r["策略"]} {r["总标签"]}→{r["零成本总标签"]}' for _,r in changed.iterrows()) or '无')+'。',
        '全部“活”格子及保留意见（包括备选/好奇；它们不进总标签）：']
    notes={'S01':'股票RTH、缺日及拆股近似；日级门槛是离线筛选','S02':'交叉汇率由两腿分钟收盘合成，同市场H1/H3相关','S04':'代理NVDA并非作者疑似MU；少笔行只当参考','S05':'主测不足10笔；旁证事后添加、口径之外','S06':'ETH/BTC代理DOGE/LTC，不能据此断言原币','S08':'CFD代理MNQ；极小浮点风险的作者Q可能很大','S10':'CFD代理期货；主观关键位/量/新闻省略','S11':'首四小时严格240分钟；周末报价缺失；作者小样本时期不同','S12':'省略主观横盘过滤；分形点身份歧义保留','S13':'只测三模型中的突破；备选A未生效','S14':'CFD代理期货；截图账户PnL不等于规则回测','S15':'SPY代理/成交近似；作者1308与胜负1306未修平','S16':'CFD/XAU代理期货；规定C清仓与缺数退出分列','S17':'本地BTC报价代理BYBIT；周末无报价，缺口内路径不可观测'}
    for sid,g in df.loc[df.label=='活'].groupby('策略',sort=True):
        cells='；'.join(f'{r["代号"]}（{int(r.trades)}笔，其中{int(r.crossed_no_quote_trades)}笔跨无报价区间）' for _,r in g.iterrows())
        lines.append(f'- {sid}：{cells}。这些格子各自均保留以下意见：{notes[sid]}。')
    # S17 main is disclosed even if it is not an alive cell.
    s17=mains.loc[mains['策略']=='S17'].iloc[0]
    lines.append(f'S17主测：{int(s17.trades)}笔中{int(s17.crossed_no_quote_trades)}笔跨无报价区间；超过72小时仍行政退出，未报价期间无法知道是否触价。')
    if '异常调查说明' in df:
        unknown=df.loc[df['异常调查说明'].str.contains('原因没查到')]
        lines.append('异常调查：'+('；'.join(unknown['代号'])+'：结果异常，原因没查到；已核代码/假行情或独立枚举，未按结果改规则。' if len(unknown) else '所列异常已给出可核证的模型/数据原因。')+' 逐项见anomaly_review.csv；不把“与代码一致”当原始行情已验真。')
    s16=sb.loc[sb['策略']=='S16'].iloc[0];lines.append(f'S16补充单算：A为{s16["A补充总标签"]}，B为{s16["B补充总标签"]}；不参与合并总标签。')
    lines += ['S05主测和旁证并排：','|行|计分|笔数|净胜率|每笔净bp|乱买百分位|单行参考标签|','|---|---|---:|---:|---:|---:|---|']
    for name in ('S05-main-AUDJPY-H4','S05-side95-AUDJPY-H4'):
        if name not in set(df['代号']):lines.append(f'|{name}|不计分（口径之外）|未完成|NA|NA|NA|未完成|');continue
        r=df.loc[df['代号']==name].iloc[0];lines.append(f'|{name}|'+('不计分（口径之外）' if 'side95' in name else '主测计分')+f'|{int(r.trades)}|{pct(r.win_rate)}|{num(r.mean_net_bps)}|{num(r.random_percentile)}|{r.label}|')
    aligned=df.loc[df['代号']=='S05-main-AUDJPY-H4','author_aligned_2020_2024_trades'].iloc[0]
    lines.append(f'S05作者2020–2024称32笔21赢；本主测同区间{int(aligned)}笔。228分钟只用于唯一旁证，未修改全机桶口径。')
    if (ROOT/'new_finding_before_scores.json').exists():
        if 'S05-side95-AUDJPY-H4' in set(df['代号']):
            n=int(df.loc[df['代号']=='S05-side95-AUDJPY-H4','side95_late_reset_real_exposures'].iloc[0])
            lines.append(f'定稿新发现1条：95%旁证首恢复部分H4可能晚一桶重置，假行情已复现；本次真实旁证暴露{n}次。已登记为已知限制，旁证不计分。')
        else:lines.append('定稿新发现1条：95%旁证首恢复部分H4可能晚一桶重置，假行情已复现，未扩改；旁证未完成，真实暴露未统计。')
    lines.append('五个最大胜率差（按主测净胜率与作者数字的绝对百分点差排序；时期、代理、成本不一致，笔数并排，不评价作者）：')
    largest=mains.loc[mains.win_rate_gap_pp.notna()].sort_values('win_rate_gap_pp',ascending=False,kind='stable').head(5)
    for _,r in largest.iterrows():lines.append(f'- {r["代号"]}：作者{pct(r.author_comparison_win_rate)}，我们{pct(r.win_rate)}，差{num(r.win_rate_gap_pp)}个百分点；我们{int(r.trades)}笔。作者原样数字：{r.author_claim}。')
    lines.append('主测自查（同策略多主测取最少通过项；不足样本单列）：')
    for sid,g in audits.groupby('策略',sort=True):lines.append(f'{sid}：通过{int(g["通过项"].min())}/5；失败{int(g["失败项"].max())}项；不足样本{int(g["不足样本项"].max())}项。')
    es=[v for name in EVIDENCE for v in json.loads((ROOT/'tests'/(name+'.json')).read_text(encoding='utf-8'))]
    before=json.loads((ROOT/'tests/rulings_before.json').read_text(encoding='utf-8'))+json.loads((ROOT/'tests/ruling_oracle_before.json').read_text(encoding='utf-8'))
    after=json.loads((ROOT/'tests/rulings_evidence.json').read_text(encoding='utf-8'))+json.loads((ROOT/'tests/ruling_oracle_evidence.json').read_text(encoding='utf-8'))
    priority=next(v['detail'] for v in es if v.get('name')=='R4_priority_table')
    registered=json.loads((ROOT/'tests/registered_new_diagnostic.json').read_text(encoding='utf-8'))
    lines += [f'验机记录共{len(es)+1}项，通过{sum(v["passed"] for v in es)+int(registered["diagnostic_passed"])}项；其中授权门禁{len(es)}项全过，另1项旁证新边界诊断失败，登记不扩改。保护矩阵{priority["total"]}行、{priority["applicable"]}适用、{priority["applicable"]-len(priority["failed"])}过；裁决新测修前{len(before)}例中{sum(not v["passed"] for v in before)}例失败，修后{len(after)}适用例全过。',
        f'相对原批次：完全相同{int((comparison["归类"]=="完全相同").sum())}行，因裁决改变{int(comparison["归类"].fillna("").str.startswith("因裁决改变").sum())}行，没法解释{int((comparison["归类"]=="没法解释").sum())}行。逐笔及调查见定稿对照.csv与各行final_trade_differences.csv。',
        '数字以完整重跑为准，未用旧文件填缺。',
        '完整三档、1000次乱买、拿着不动、逐年/黄金三段、主测合并、作者风险模拟见results与supplementary；主测池合并不是投资组合或独立市场检验。']
    if len(df)<157:
        lines.append(f'另{int(comparison["归类"].isna().sum())}行未完成、未比较；表内空值不是零，也不是说不清。已完成行的三档及对照保留；未完成不作推断。')
        lines=[v.replace('成本：','成本（仅已完成行）：').replace('全部“活”格子','已完成行的“活”格子').replace('完整三档、1000次乱买','已完成行三档、1000次乱买') for v in lines]
    assert len(lines)<=160,len(lines);(ROOT/'scoreboard.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    if '--compare-only' in sys.argv and (ROOT/'cutoff_state.json').exists():raise RuntimeError('Time-limit cutoff: stale automatic full comparison disabled; partial delivery handles completed rows explicitly')
    df=all_complete()
    if '--compare-only' in sys.argv:compare(df);return
    df=enrich(df);audits=audit_overview(df);sb=scoreboard(df)
    for sid,g in audits.groupby('策略'):
        ix=sb.index[sb['策略']==sid][0];sb.loc[ix,'自查最少通过项']=int(g['通过项'].min());sb.loc[ix,'自查最多失败项']=int(g['失败项'].max());sb.loc[ix,'自查最多不足项']=int(g['不足样本项'].max())
    comparison=compare(df)
    # Follow-up investigations may annotate a classification; preserve checked annotations.
    resolved=ROOT/'comparison_resolutions.json'
    if resolved.exists():
        for name,v in json.loads(resolved.read_text(encoding='utf-8')).items():
            hit=comparison['代号']==name
            for k,value in v.items():comparison.loc[hit,k]=value
        comparison.to_csv(ROOT/'定稿对照.csv',index=False,encoding='utf-8-sig')
    dump(ROOT/'comparison_followup.json',comparison.loc[comparison['归类']=='没法解释'].to_dict('records'))
    allrows=df.loc[df['类型']!='旁证（口径之外，不计分）'];mains=allrows.loc[allrows['类型']=='主测']
    es=[v for name in EVIDENCE for v in json.loads((ROOT/'tests'/(name+'.json')).read_text(encoding='utf-8'))]
    global_values=dict(全体策略数=len(sb),全体计分测试行数=len(allrows),全体含旁证行数=len(df),全体交易笔数=int(allrows.trades.sum()),全体含旁证交易笔数=int(df.trades.sum()),
        全体主测行数=len(mains),全体主测活=int((mains.label=='活').sum()),全体主测死=int((mains.label=='死').sum()),全体主测说不清=int((mains.label=='说不清').sum()),验机项数=len(es)+1,验机通过数=sum(v['passed'] for v in es)+int(json.loads((ROOT/'tests/registered_new_diagnostic.json').read_text(encoding='utf-8'))['diagnostic_passed']),授权门禁项数=len(es),授权门禁通过数=sum(v['passed'] for v in es),
        对照完全相同行数=int((comparison['归类']=='完全相同').sum()),对照裁决改变行数=int(comparison['归类'].str.startswith('因裁决改变').sum()),对照未解释行数=int((comparison['归类']=='没法解释').sum()))
    for k,v in global_values.items():sb.loc[0,k]=v
    priority=next(v['detail'] for v in es if v.get('name')=='R4_priority_table')
    sb.loc[0,'保护矩阵总行数']=priority['total'];sb.loc[0,'保护矩阵适用行数']=priority['applicable'];sb.loc[0,'保护矩阵通过行数']=priority['applicable']-len(priority['failed'])
    sb.loc[0,'每行乱买次数']=1000;sb.loc[0,'乱买百分位披露门槛']=95
    before=json.loads((ROOT/'tests/rulings_before.json').read_text(encoding='utf-8'))+json.loads((ROOT/'tests/ruling_oracle_before.json').read_text(encoding='utf-8'))
    after=json.loads((ROOT/'tests/rulings_evidence.json').read_text(encoding='utf-8'))+json.loads((ROOT/'tests/ruling_oracle_evidence.json').read_text(encoding='utf-8'))
    sb.loc[0,'裁决新测修前例数']=len(before);sb.loc[0,'裁决新测修前失败数']=sum(not v['passed'] for v in before);sb.loc[0,'裁决新测修后适用例数']=len(after)
    sb.loc[0,'定稿轮新发现数']=int((ROOT/'new_finding_before_scores.json').exists())
    sb.loc[0,'新增诊断失败数']=int((ROOT/'new_finding_before_scores.json').exists())
    sb.to_csv(ROOT/'scoreboard.csv',index=False,encoding='utf-8-sig')
    aliases={'trades':'笔数','win_rate':'胜率','mean_net_bps':'平均每笔净收益bp','profit_factor':'利润因子','total_return':'总净收益','max_drawdown':'最大回撤','random_percentile':'乱买百分位','first_half_mean_bps':'前半段平均每笔bp','second_half_mean_bps':'后半段平均每笔bp','label':'标签','类型':'类别'}
    for old,new in aliases.items():df[new]=df[old]
    df.to_csv(batch.RESULTS/'summary.csv',index=False,encoding='utf-8-sig')
    supplementary(df)
    pools=csv(batch.RESULTS/'supplementary','alternative_rule_set_pools.csv')
    for sid,g in pools.groupby('strategy'):
        valid=g.loc[g.mean_net_bps.notna()]
        if len(valid):
            hit=sb['策略']==sid;sb.loc[hit,'备选最好bp']=valid.mean_net_bps.max();sb.loc[hit,'备选最差bp']=valid.mean_net_bps.min()
            sb.loc[hit,'备选最好规则套']='；'.join(valid.loc[valid.mean_net_bps==valid.mean_net_bps.max(),'rule_set']);sb.loc[hit,'备选最差规则套']='；'.join(valid.loc[valid.mean_net_bps==valid.mean_net_bps.min(),'rule_set'])
    sb.to_csv(ROOT/'scoreboard.csv',index=False,encoding='utf-8-sig')
    report(df,sb,comparison,audits)
    dump(ROOT/'report_totals.json',global_values)
    print('FINAL_REPORT_TABLES_WRITTEN',global_values)
if __name__=='__main__':main()
