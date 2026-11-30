"""Frozen test-plan runner. Execution and self-audit precede all performance scoring."""
import gc
import json
import time
import traceback
import numpy as np
import pandas as pd
from .safety import ROOT,verify_rule
from .data import file_sha
from .expansion import prepare_minutes,STOCKS
from .core import run,reprice,BASE_COST_BPS
from .metrics import score_tables,buy_hold
from .random_control import matched_distribution,matched_distribution_exact,percentile,SEED
from .verdict import instrument_label
from .bars import utc_index,MINUTE

SPECROOT=ROOT/'docs/plans'/'v2'
RESULTS=ROOT/'results'

PLAN_PATH=SPECROOT/'test_plan.csv'
IMPLEMENTED=('S01','S02','S04','S05','S06','S08','S10','S11','S12','S13','S14','S15','S16','S17')
def plan(path=None,implemented_only=True):
    from .plan_ib import normalize_ib
    from .batch_c import plan_c
    if path is not None or PLAN_PATH!=SPECROOT/'test_plan.csv':
        p=pd.read_csv(path or PLAN_PATH)
        if not implemented_only:return p
        if '终止日期' in p.columns:
            return pd.concat([normalize_ib(p),plan_c('S17')],ignore_index=True)
        return p.loc[p['策略'].isin(IMPLEMENTED)].copy()
    p=pd.read_csv(PLAN_PATH)
    b=pd.read_csv(ROOT/'docs/plans/v2b/test_plan.csv')
    out=pd.concat([p,normalize_ib(b),plan_c('S17')],ignore_index=True)
    side=out.loc[out['代号']=='S05-main-AUDJPY-H4'].copy()
    side['代号']='S05-side95-AUDJPY-H4';side['类型']='旁证（口径之外，不计分）';side['兼通用']='否'
    side['唯一改动']='裁决1第3条：H4有效分钟≥228；不计入任何总标签'
    return pd.concat([out,side],ignore_index=True)


def factory(row,trace=False):
    if row['策略'] in ('S06','S04','S08','S05'):
        from strategies.s06_dema_supertrend import DEMASuperTrend
        from strategies.s04_ha_stochastic import HAStochastic
        from strategies.s08_ha_ema100 import HAEMA100
        from strategies.s05_ema_pullback import EMAPullback
        cls={'S06':DEMASuperTrend,'S04':HAStochastic,'S08':HAEMA100,'S05':EMAPullback}[row['策略']]
        tf={'M1':'1min','M5':'5min','M15':'15min','H1':'1h','H4':'4h'}[row['周期']]
        if row['策略']=='S05' and row['周期']=='H4':tf='4h_utc01'
        s=cls(variant=row['规则套'].split('-')[-1],timeframe=tf,symbol=row['品种'])
        if row.get('代号')=='S05-side95-AUDJPY-H4':s.intraday_minimum=228
        if row['品种'] in STOCKS:s.day_mode='ny_session'
        s.trace=trace
        return s

    if row['策略'] in ('S17','S11','S10'):
        from .batch_c import factory_c
        return factory_c(row,trace)
    if row['策略']=='S16':
        from strategies.s16_initial_balance import InitialBalance
        s=InitialBalance(family=row['规则套'][3],variant=row['规则套'].split('-')[-1],symbol=row['品种'])
        s.trace=trace
        return s
    if row['策略']=='S15':
        from strategies.s15_opening_retest import OpeningRetest
        variant=row['规则套'].split('-')[-1] if row['类型']!='好奇' else 'main'
        s=OpeningRetest(variant=variant,symbol=row['品种']);s.trace=trace
        if row['品种'] in STOCKS:s.day_mode='ny_session'
        return s
    if row['策略'] in ('S14',):
        from strategies.s14_opening_gap import OpeningGap
        variant=row['规则套'].split('-')[-1] if row['类型']!='好奇' else 'main'
        s=OpeningGap(variant=variant,symbol=row['品种']);s.trace=trace
        if row['品种'] in STOCKS:s.day_mode='ny_session'
        return s
    from strategies.s01_bollinger_rsi import BollingerRSI
    from strategies.s02_ma_cross import MACross
    from strategies.s12_macd_zero import MACDZero
    from strategies.s13_opening_breakout import OpeningBreakout
    cls={'S01':BollingerRSI,'S02':MACross,'S12':MACDZero,'S13':OpeningBreakout}[row['策略']]
    variant=row['规则套'].split('-')[-1]
    tf={'D1':'1D','H1':'1h','H3':'3h','M15':'15min'}.get(row['周期'])
    s=cls(variant=variant,timeframe=tf,symbol=row['品种'])
    if row['品种'] in STOCKS:s.day_mode='ny_session'
    s.trace=trace
    return s

def code_manifest():
    files=[p for folder in ('engine','strategies','tests','reporting','merge_work') for p in (ROOT/folder).rglob('*.py')]
    files += [p for p in ROOT.iterdir() if p.is_file() and p.suffix in ('.py','.cmd','.ps1')]
    return {str(p.relative_to(ROOT)):file_sha(p) for p in sorted(files)}


def verify_code_evidence():
    receipt=json.loads((ROOT/'tests'/'acceptance_manifest.json').read_text(encoding='utf-8'))
    if receipt!=code_manifest():raise RuntimeError('E7: acceptance code hash differs from current code')

def verify_acceptance():
    verify_code_evidence()
    for name,n in [('evidence.json',8),('expansion_evidence.json',5),('errata_evidence.json',4)]:
        e=json.loads((ROOT/'tests'/name).read_text(encoding='utf-8'))
        assert len(e)==n and all(x['passed'] for x in e),name
    e=json.loads((ROOT/'tests'/'round3_evidence.json').read_text(encoding='utf-8'))
    assert len(e)==9 and all(x['passed'] for x in e),'round3_evidence.json'
    e=json.loads((ROOT/'tests'/'round4_evidence.json').read_text(encoding='utf-8'))
    assert len(e)==4 and all(x['passed'] for x in e),'round4_evidence.json'
    e=json.loads((ROOT/'tests'/'opening_a_evidence.json').read_text(encoding='utf-8'))
    assert len(e)>=31 and all(x['passed'] for x in e),'opening_a_evidence.json'
    for name,n in [('opening_extra_evidence.json',25),('supplement_evidence.json',3)]:
        e=json.loads((ROOT/'tests'/name).read_text(encoding='utf-8'))
        assert len(e)==n and all(x['passed'] for x in e),name
    e=json.loads((ROOT/'tests'/'opening15_evidence.json').read_text(encoding='utf-8'))
    assert len(e)>=50 and all(x['passed'] for x in e),'opening15_evidence.json'
    e=json.loads((ROOT/'tests'/'opening15_extra_evidence.json').read_text(encoding='utf-8'))
    assert len(e)==25 and all(x['passed'] for x in e),'opening15_extra_evidence.json'
    e=json.loads((ROOT/'tests'/'ib_evidence.json').read_text(encoding='utf-8'))
    assert len(e)>=129 and all(x['passed'] for x in e),'ib_evidence.json'
    e=json.loads((ROOT/'tests'/'ib_oracle_evidence.json').read_text(encoding='utf-8'))
    assert len(e)==52 and all(x['passed'] for x in e),'ib_oracle_evidence.json'

    for name in ('batch_b_evidence.json','s17_evidence.json','s11_evidence.json','s10_evidence.json','close_c_evidence.json','rulings_evidence.json','legacy_final_evidence.json','ruling_oracle_evidence.json'):
        e=json.loads((ROOT/'tests'/name).read_text(encoding='utf-8'))
        assert e and all(x['passed'] for x in e),name

def run_row(row,do_audit=False):
    verify_acceptance(); verify_rule()
    if do_audit:
        from .final_audit import audit_row,audit_ready
        if not audit_ready(row):audit_row(row)
        do_audit=False
    start=time.perf_counter();f=prepare_minutes(row);s=factory(row,trace=do_audit)
    result=run(f,s,row['品种'])
    dest=RESULTS/row['代号'];dest.mkdir(parents=True,exist_ok=True)
    if do_audit:
        if row['策略'] in ('S14','S15','S16'):
            from .audit_opening import audit_opening
            audit_opening(row,f,s,result,dest)
        else:
            from .self_audit import self_audit
            self_audit(row,f,s,result,dest)
        print('AUDIT_COMPLETED',row['代号'],'see self_audit.json for required sample count',flush=True)
    (dest/'ruling_counts.json').write_text(json.dumps(dict(counts=result.ruling_counts,events=result.ruling_events,definition='Opening exit combinations classified by legacy and frozen-ruling exit fields; price changes and reason-only changes are disjoint. Ordinary minutes without an opening exit retain C4.'),ensure_ascii=False,indent=2),encoding='utf-8')
    result.signals.to_csv(dest/'signals.csv',index=False)
    result.events.to_csv(dest/'events.csv',index=False)
    if row['策略'] in ('S17','S11','S10') and row['品种'] not in STOCKS:
        from .close_endpoint_c import profile_c
        close_day_end=17 if row['规则套']=='S11-altD' else 0
        close_flags,_=profile_c(f,result.trades,close_day_end)
        f.attrs['batch_c_close_enabled']=bool(close_flags.any())
        f.attrs['batch_c_close_day_end']=close_day_end
    basecost=BASE_COST_BPS[row['品种']]
    ib_e6_before=f.attrs.get('E6_rejected_proposals',0) if row['策略']=='S16' else None
    # Exact-duration matching must retain available RTH quotes; no absent minute is sampled.
    # Synthetic entry times are all shifted by one minute equally; wall durations unchanged.
    try:
        distribution=matched_distribution(f,result.trades,1000,SEED,entry_session=s.entry_session,
            eligible_mask=f.signal_day.to_numpy(dtype=bool),symbol=row['品种'])
        random_reason=''
        random_method='original_rejection_sampling'
    except (RuntimeError,ValueError) as exc:
        try:
            distribution=matched_distribution_exact(f,result.trades,1000,SEED,entry_session=s.entry_session,
                eligible_mask=f.signal_day.to_numpy(dtype=bool),symbol=row['品种'])
            random_reason='';random_method='exact_valid_pool_same_conditional_uniform_null'
        except ValueError as exact_error:
            distribution=np.full(1000,np.nan);random_reason=str(exact_error);random_method='unavailable_empty_exact_pool'
    if row['品种'] in STOCKS and len(result.trades):
        from .close_control import close_exit_profile,matched_close_distribution
        if close_exit_profile(f,result.trades)[0].any():
            try:
                distribution=matched_close_distribution(f,result.trades,1000,SEED,entry_session=s.entry_session,eligible_mask=f.signal_day.to_numpy(dtype=bool),symbol=row['品种'])
                random_reason='';random_method='E3_matching_last_minute_close_endpoint'
            except ValueError as exc:
                distribution=np.full(1000,np.nan);random_reason=str(exc);random_method='unavailable_empty_exact_pool'
    if row['策略'] in ('S17','S11','S10') and row['品种'] not in STOCKS:
        if close_flags.any():random_method='E3_hybrid_last_session_C_and_ordinary_O' if np.isfinite(distribution).all() else 'unavailable_E3_exact_endpoint_pool'
        if len(result.trades)==0:random_reason='零笔交易，无法生成按实际方向/持仓时长匹配的乱买分布';random_method='unavailable_no_trades'
        pd.DataFrame({'trade':np.arange(len(result.trades)),'last_session_C_endpoint':close_flags,'day_end_hour_NY':close_day_end}).to_csv(dest/'random_endpoint_profile.csv',index=False)
    if row['策略']=='S16':
        from .ib_control import matched_ib_distribution
        f.attrs['E6_rejected_proposals']=ib_e6_before
        try:
            result.trades.attrs['symbol']=row['品种']
            distribution=matched_ib_distribution(f,result.trades,1000,SEED,s.close_deadline_clock)
            random_reason='';random_method='S16_exact_duration_actual_C_endpoint_daily_and_gap_boundaries'
        except ValueError as exc:
            distribution=np.full(1000,np.nan);random_reason=str(exc);random_method='S16_unavailable_exact_pool'
    pd.DataFrame({'trial':np.arange(1,1001),'seed':SEED,'zero_mean_return':distribution,'method':random_method}).to_csv(dest/'random_1000.csv',index=False)
    result.correction_counts['E6']=f.attrs.get('E6_rejected_proposals',0)
    result.correction_counts['E7']=1
    if row['品种'] in STOCKS:
        from .expansion import dates,KNOWN_SPLITS
        ds=dates(f);dc=pd.Series(ds).value_counts()
        result.correction_counts['E5']=int(((dc>=371)&(dc<390)).sum())
        result.correction_counts['C2']=sum(ds[0]<=d<=ds[-1] for d in KNOWN_SPLITS.get(row['品种'],{}))
    (dest/'correction_counts.json').write_text(json.dumps(dict(triggers=result.correction_counts,
        direct_order_or_trade_impacts=result.correction_impacts,
        definitions='C1 retained-M5 refreshes / fills on M5 boundary; C2 fixed events in row; C3 cancelled stale entry instructions; C4 open-over-TP dual stops; C5 delayed management / distinct managed positions; C6 rejected qualified attempts / subsequent fills from retained qualification; E5 restored days; E6 rejected candidate examinations including retries and fallback pools; E7 hash gate checks. Counts are direct mechanisms, not isolated causal attribution.'),ensure_ascii=False,indent=2),encoding='utf-8')
    result.trades[['direction','hold_minutes']].to_csv(dest/'random_matched_profile.csv',index=False)
    tables=[];annual=[];benchmarks=[];tiers={}
    for tier,multiple in [('zero',0),('base',1),('double',2)]:
        cost=basecost*multiple;t=reprice(result.trades,cost)
        t.to_csv(dest/f'trades_{tier}.csv',index=False)
        scores,yearly,curves=score_tables(f,t,row['品种'])
        scores.insert(0,'cost_tier',tier);scores.insert(1,'cost_bps',cost)
        yearly.insert(0,'cost_tier',tier);yearly.insert(1,'cost_bps',cost)
        tables.append(scores);annual.append(yearly)
        allrow=scores.loc[(scores.side=='all')&(scores.period=='all')].iloc[0]
        first=scores.loc[(scores.side=='all')&(scores.period=='first_half')].iloc[0]
        second=scores.loc[(scores.side=='all')&(scores.period=='second_half')].iloc[0]
        rank=percentile(t.net_return.mean(),distribution-cost/10000)
        if 'segment' in f and f.segment.nunique()>1:
            benchmark={'net_return':np.nan,'max_drawdown':np.nan,'exposure_scaled_net_return':np.nan,
                'reason':'拆股有效两日不完整，按说明书禁止跨事件持仓，无法同口径全程持有'}
        else:benchmark=buy_hold(f,cost,allrow.exposure_calendar)
        benchmark.update(cost_tier=tier,cost_bps=cost,random_seed=SEED,random_runs=1000,
            strategy_percentile=rank,random_failure_reason=random_reason,
            random_mean_bps=float(np.mean(distribution-cost/10000)*10000))
        benchmarks.append(benchmark)
        tiers[tier]=dict(all=allrow,first=first,second=second,rank=rank)
        picks=[np.arange(0,len(f),60),np.array([len(f)-1])]
        if len(t):picks.extend([t.entry_index.to_numpy(dtype=int),t.exit_index.to_numpy(dtype=int)])
        for nominal,risk in curves.values():
            peak=np.maximum.accumulate(np.r_[1.,nominal])[1:]
            picks.append(np.array([np.argmin(nominal),np.argmax(nominal),np.argmax((peak-nominal)/peak)]))
        ix=np.unique(np.concatenate(picks));eq=pd.DataFrame({'time':utc_index(f.timestamp)[ix]+pd.Timedelta(minutes=1)})
        for side,(nominal,risk) in curves.items():
            eq['nominal_'+side]=nominal[ix];eq['risk_1pct_'+side]=risk[ix];eq['cumulative_net_r_'+side]=(risk[ix]-1)/.01
        eq.to_csv(dest/f'equity_{tier}.csv',index=False)
        del curves,eq
    pd.concat(tables,ignore_index=True).to_csv(dest/'scorecard.csv',index=False)
    pd.concat(annual,ignore_index=True).to_csv(dest/'yearly.csv',index=False)
    pd.DataFrame(benchmarks).to_csv(dest/'benchmarks.csv',index=False)
    base=tiers['base'];zero=tiers['zero'];double=tiers['double']
    label=instrument_label(base['all'].mean_net_bps,zero['all'].total_return,base['rank'],
        base['first'].mean_net_bps,base['second'].mean_net_bps,int(base['all'].trades))
    out=dict(row);out['计分']=row['类型']!='旁证（口径之外，不计分）';out['日内桶合格门槛']=getattr(s,'intraday_minimum',None);out['备选生效说明']='备选 A 未生效（与主测逐笔相同）' if row['规则套']=='S13-altA' else '';out.update(trades=int(base['all'].trades),win_rate=base['all'].win_rate,
        mean_net_bps=base['all'].mean_net_bps,profit_factor=base['all'].profit_factor,total_return=base['all'].total_return,
        max_drawdown=base['all'].max_drawdown,random_percentile=base['rank'],
        first_half_mean_bps=base['first'].mean_net_bps,second_half_mean_bps=base['second'].mean_net_bps,label=label,
        zero_mean_bps=zero['all'].mean_net_bps,double_mean_bps=double['all'].mean_net_bps,
        zero_label=instrument_label(zero['all'].mean_net_bps,zero['all'].total_return,zero['rank'],zero['first'].mean_net_bps,zero['second'].mean_net_bps,int(zero['all'].trades)),
        double_label=instrument_label(double['all'].mean_net_bps,zero['all'].total_return,double['rank'],double['first'].mean_net_bps,double['second'].mean_net_bps,int(double['all'].trades)),
        execution_seconds=result.seconds,pipeline_seconds=time.perf_counter()-start,
        actual_start=str(f.timestamp.iloc[0]),actual_end=str(f.timestamp.iloc[-1]),signal_minutes=int(f.signal_day.sum()),
        total_minutes=len(f),quality_blocked_minutes=int((~f.signal_day).sum()),random_failure_reason=random_reason,
        random_sampling_method=random_method)
    (dest/'row_summary.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    meta=dict(out,rule_sha256=verify_rule(),mapping_sha256=file_sha(ROOT/'docs/verdict_mapping.md'),
        supplementary_sha256=file_sha(SPECROOT/'supplementary_statistics.md'),code_sha256=code_manifest(),seed=SEED,
        cost_bps=basecost,timeframes=s.timeframes,day_mode=s.day_mode,
        specification_sha256={p.name:file_sha(p) for p in (SPECROOT/'specs').glob(row['策略'][1:]+'-*.md')})
    if row['策略']=='S17':
        source=ROOT/'docs/plans'/'v2b'
        meta['specification_sha256']={p.name:file_sha(p) for p in (source/'specs').glob('17-*.md')}
        meta['plan_sha256']=file_sha(source/'test_plan.csv')
    if row['策略'] in ('S17','S11','S10') and row['品种'] not in STOCKS:
        meta.update(E3_profile_checked=True,E3_sampler_sha256=file_sha(ROOT/'engine'/'close_endpoint_c.py'),E3_close_endpoint_count=int(close_flags.sum()),E3_day_end_hour_NY=close_day_end,E3_C_pool_sizes=f.attrs.get('E3_C_pool_sizes',{}))
    if row['策略'] in ('S14','S15','S16'):
        meta.update(plan_source=str(PLAN_PATH),plan_sha256=file_sha(PLAN_PATH),
            correction_counts_scope='legacy diagnostic keys do not quantify counterfactual impacts of new strategy states')
    if row['策略']=='S16':
        source=ROOT/'docs/plans/v2b'
        meta.update(specification_sha256={p.name:file_sha(p) for p in (source/'specs').glob('16-*.md')},
            IB_quality=f.attrs.get('IB_quality'),entry_window='NY[10:30,15:00)',
            decision_window='NY[09:30,15:00) except B-dir H1 prehistory',close_deadline_clock=s.close_deadline_clock)
    (dest/'metadata.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    if (dest/'FAILED.txt').exists():
        (dest/'FAILED.txt').rename(dest/('RESOLVED_FAILURE_'+time.strftime('%Y%m%d_%H%M%S')+'.txt'))
    print('DONE',row['代号'],'label='+label,'seconds='+str(round(out['pipeline_seconds'],2)),flush=True)
    del result,f,s;gc.collect()
    collect_summary()
    return out

def collect_summary():
    if globals().get('ISOLATED_WORKER',False):return pd.DataFrame()
    RESULTS.mkdir(exist_ok=True)
    rows=[json.loads(p.read_text(encoding='utf-8')) for p in RESULTS.glob('*/row_summary.json')]
    df=pd.DataFrame(rows)
    if len(df):
        aliases={'trades':'笔数','win_rate':'胜率','mean_net_bps':'平均每笔净收益bp','profit_factor':'利润因子',
            'total_return':'总净收益','max_drawdown':'最大回撤','random_percentile':'乱买百分位',
            'first_half_mean_bps':'前半段平均每笔bp','second_half_mean_bps':'后半段平均每笔bp','label':'标签','类型':'类别'}
        for old,new in aliases.items():df[new]=df[old]
    df.to_csv(RESULTS/'summary.csv',index=False)
    return df

def run_plan(strategy=None,category=None,force=False):
    p=plan()
    if strategy:p=p.loc[p['策略']==strategy]
    if category:p=p.loc[p['类型']==category]
    from .final_audit import audit_row
    for r in p.loc[p['类型']=='主测'].to_dict('records'):audit_row(r,force=force)
    if force:
        archive=ROOT/'results_archive'/('rerun_'+time.strftime('%Y%m%d_%H%M%S'))
        archive.mkdir(parents=True,exist_ok=True)
        for name in p['代号']:
            source=(RESULTS/name).resolve();target=(archive/name).resolve()
            assert source.is_relative_to(ROOT.resolve()) and target.is_relative_to(ROOT.resolve())
            if source.exists():source.rename(target)
    priority={'主测':0,'通用':1,'备选':2,'好奇':3,'旁证（口径之外，不计分）':4}
    p=p.assign(priority=p['类型'].map(priority)).sort_values('priority',kind='stable')
    for _,row in p.iterrows():
        row=row.drop(labels=['priority']).to_dict()
        if (RESULTS/row['代号']/'row_summary.json').exists():continue
        try:
            run_row(row,do_audit=row['类型']=='主测')
            from compact_c import compact_dir
            compact_dir(RESULTS/row['代号'])
        except Exception:
            dest=RESULTS/row['代号'];dest.mkdir(parents=True,exist_ok=True)
            (dest/'FAILED.txt').write_text(traceback.format_exc(),encoding='utf-8')
            print('FAILED',row['代号'],traceback.format_exc(),flush=True)
            # Failed main audit must not be scored; other independent strategies can progress.
    incomplete=[x for x in p['代号'] if not (RESULTS/x/'row_summary.json').exists()]
    if incomplete:raise RuntimeError('Incomplete test rows (see FAILED.txt): '+', '.join(incomplete))
