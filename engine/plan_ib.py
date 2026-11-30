"""Normalize the different v2b columns without changing either source plan."""
import pandas as pd
from .safety import ROOT

def normalize_ib(p):
    p=p.loc[p['策略']=='S16'].copy()
    names={'纳指差价合约':'NAS','黄金 XAUUSD':'XAU','比特币 BTCUSD':'BTC','欧元兑美元 EURUSD':'EURUSD'}
    assert p['品种'].isin(names).all() and p['周期'].eq('5分钟').all()
    out=pd.DataFrame({'代号':p['代号'],'策略':p['策略'],'规则套':p['规则套'],'品种':p['品种'].map(names),
        '品种中文':p['品种'],'是否合成或代理':p['是否合成或代理'],'周期':'M5','时段':p['时段'],
        '起始年份':p['起始年份'],'截止年份':p['终止年份'],'起始日期':p['起始日期'],'截止日期':p['终止日期'],
        '类型':p['类型'],'兼通用':p['类型'].map(lambda z:'是' if z=='主测' else '否'),'唯一改动':p['变更'],
        '锚点覆盖':'纽约[09:30,10:30)六十个真实分钟','成本档':'零/基础/翻倍（同一交易集，额外统计）'})
    columns=pd.read_csv(ROOT/'docs/plans/v2/test_plan.csv',nrows=0).columns
    return out[list(columns)]
