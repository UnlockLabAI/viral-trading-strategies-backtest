"""strategy group routing; historical batch functions and plans remain intact."""
import json
import time
import pandas as pd
from .safety import ROOT

IMPLEMENTED=['S17','S11','S10']

def plan_c(strategy=None):
    a=pd.read_csv(ROOT/'docs/plans'/'v2'/'test_plan.csv')
    a=a.loc[a['策略'].isin(['S11','S10'])].copy()
    b=pd.read_csv(ROOT/'docs/plans'/'v2b'/'test_plan.csv')
    b=b.loc[b['策略']=='S17'].copy()
    b['截止日期']=b['终止日期'];b['截止年份']=b['终止年份']
    b['唯一改动']=b['变更'];b['兼通用']=b['类型'].map(lambda x:'是' if x=='主测' else '否')
    b['品种']=b['品种'].map({'比特币 BTCUSD':'BTC','黄金 XAUUSD':'XAU','纳指差价合约':'NAS','欧元兑美元 EURUSD':'EURUSD'})
    b['周期']=b['周期'].map({'1小时':'H1','1分钟':'M1','日线':'D1'})
    # Preserve summary schema of saved results; full original v2b row is in plan_source.csv.
    b=b.reindex(columns=a.columns)
    p=pd.concat([b,a],ignore_index=True)
    if strategy:p=p.loc[p['策略']==strategy]
    return p

def factory_c(row,trace=False):
    sid=row['策略'];variant=row['规则套'].split('-')[-1]
    if sid=='S17':
        from strategies.s17_twenty_breakout import TwentyBreakout
        s=TwentyBreakout(variant,{'H1':'1h','M1':'1min','D1':'1D'}[row['周期']],row['品种'])
    elif sid=='S11':
        from strategies.s11_first_four import FirstFour
        s=FirstFour(variant=variant,symbol=row['品种'])
    else:
        from strategies.s10_daily_sweep import DailySweep
        s=DailySweep(variant=variant,symbol=row['品种'])
    s.trace=trace
    return s

def dispatch_c(args):
    if args.task in ('report','finalize'):
        from .delivery_c import deliver
        deliver(final=args.task=='finalize');return 0
    from . import batch
    batch.verify_acceptance()
    for sid in ([args.strategy] if args.strategy else IMPLEMENTED):
        if sid not in IMPLEMENTED:raise RuntimeError(sid+' implementation is not complete')
        e=json.loads((ROOT/'tests'/(sid.lower()+'_evidence.json')).read_text(encoding='utf-8'))
        assert e and all(x['passed'] for x in e),sid+' new acceptance tests failed'
        e=json.loads((ROOT/'tests'/'close_c_evidence.json').read_text(encoding='utf-8'))
        assert e and all(x['passed'] for x in e),'E3 close endpoints not accepted'
        p=plan_c(sid)
        if args.category:p=p.loc[p['类型']==args.category]
        if args.task=='audit':p=p.loc[p['类型']=='主测']
        priority=p['类型'].map({'主测':0,'通用':1,'备选':2,'好奇':3})
        # The expensive native-minute variant is explicitly last.
        p=p.assign(priority=priority+(p['规则套']=='S17-m1')*10).sort_values('priority',kind='stable')
        for _,r in p.iterrows():
            row=r.drop('priority').to_dict();dest=batch.RESULTS/row['代号']
            if (dest/'row_summary.json').exists() and not args.force:continue
            if dest.exists() and (args.force or not (dest/'row_summary.json').exists()):
                archive=ROOT/'results_archive'/('rerun_'+time.strftime('%Y%m%d_%H%M%S'))
                archive.mkdir(parents=True,exist_ok=True)
                assert dest.resolve().is_relative_to(ROOT.resolve())
                dest.rename(archive/dest.name)
            print('START',row['代号'],flush=True)
            batch.run_row(row,do_audit=row['类型']=='主测')
            (dest/'plan_source.csv').write_text(pd.Series(row).to_csv(),encoding='utf-8')
            from compact_c import compact_dir
            compact_dir(dest)
        from quality_c import quality
        quality(sid)
        from .delivery_c import deliver
        deliver()
    return 0

