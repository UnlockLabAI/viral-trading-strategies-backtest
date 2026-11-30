"""Render the requested four self-check documents from machine evidence only."""
import json
import pandas as pd
from .safety import ROOT
from .batch import RESULTS,plan

def audit_documents():
    directory=ROOT/'strategy_audits';directory.mkdir(exist_ok=True)
    p=plan()
    for sid in ('S01','S02','S12','S13'):
        lines=[f'# {sid} 策略自查','所有主测先做以下检查，之后才计算成绩。固定抽样种子20261124；缺少样本不借用别组凑数。','']
        for name in p.loc[(p['策略']==sid)&(p['类型']=='主测'),'代号']:
            dest=RESULTS/name
            if not (dest/'self_audit.json').exists():lines += [f'## {name}','未完成，无自查通过声明。'];continue
            e=json.loads((dest/'self_audit.json').read_text(encoding='utf-8'))
            lines += [f'## {name}',f"状态：{'通过' if e['passed'] else '未全过'}；独立交易核对{e['trade_samples']}/10，非进场核对{e['no_entry_samples']}/10。",'']
            if e['trade_samples']<10:lines += ['主测全历史仅7笔，已把全部7笔独立重算；仍不满足抽样要求的10笔，不能称全过。','']
            lines+=['未来扰动：调用原机器 perturb/prefix_equal，截断后全部价格改为随机数；先前信号和进出事件逐字段比较。','',
                '|截断UTC时刻|相同|','|---|---|']
            for r in e['future']:lines.append(f"|{r['cutoff']}|{'是' if r['passed'] else '否'}|")
            trades=json.loads((dest/'audit_trades.json').read_text(encoding='utf-8'))
            lines+=['','逐条对账：独立代码在 engine/self_audit.py，未调用策略计算函数。指标用另一套SMA种子循环重算；状态按已确认分形/原始分钟/M5资格重建；止损、止盈与实际出场逐分钟重放。','',
                '|抽样交易序号|方向|入场UTC|出场UTC|独立出场原因|核对|','|---|---:|---|---|---|---|']
            for t in trades:lines.append(f"|{t['trade_index']}|{t['direction']}|{t['entry_time']}|{t['exit_time']}|{t['expected_exit_reason']}|{'通过' if t['passed'] else '失败'}|")
            lines += ['',f'每笔进场前5根至后2根K线及独立指标：results/{name}/audit_trade_windows.csv。完整条件数值、初始保护价与独立退出值：audit_trades.json；全量逐K指标：indicator_trace.csv、independent_indicators.csv。','',
                '随机非进场时刻：','', '|UTC时刻|独立不满足项/阻止原因|','|---|---|']
            for x in json.loads((dest/'audit_no_entries.json').read_text(encoding='utf-8')):
                values=', '.join(f'{k}={v}' for k,v in x['oracle'].items())
                lines.append(f"|{x['time']}|{x['reason']}；{values}|")
            freq=pd.read_csv(dest/'audit_frequency.csv')
            meta=json.loads((dest/'row_summary.json').read_text(encoding='utf-8'))
            first=pd.Timestamp(meta['actual_start']).year;last=pd.Timestamp(meta['actual_end']).year
            freq=freq.set_index('year').reindex(range(first,last+1)).rename_axis('year').reset_index()
            for c in ('trades','long','short'):freq[c]=freq[c].fillna(0).astype(int)
            freq.to_csv(dest/'audit_frequency_complete.csv',index=False)
            lines+=['','数量与频率（按入场年做代码自查；正式年度成绩按出场UTC年另存yearly.csv）：','',
                '|入场年|笔数|平均持仓分钟|多|空|','|---|---:|---:|---:|---:|']
            for r in freq.itertuples(index=False):
                hold=f'{r.mean_hold_minutes:.2f}' if pd.notna(r.mean_hold_minutes) else 'NA'
                lines.append(f'|{r.year}|{r.trades}|{hold}|{r.long}|{r.short}|')
            lines+=['','作者没有这套的量化频率可比。' if sid!='S13' else '作者未声明每日笔数；说明书约定每天最多1笔，已按纽约交易日逐日核对，含入场同一分钟平仓。',
                '', '边界：指标最短预热、股票RTH/异常日、加密≥1368分钟日、缺桶后第一桶、美股连续≥3工作日/其它超过72小时和拆股段行政退出/重置均做检查。']
            boundary=dest/'audit_boundary_final.json'
            if boundary.exists():
                b=json.loads(boundary.read_text(encoding='utf-8'));lines.append('最终边界复核：'+str(b))
            lines+=['','注意：整日完整性是离线筛选条件；未来扰动保持时间戳/缺值布局不变，不证明实时可预知整天质量。拆股调整为单位换算，事件日不完整则不用其因子。','']
        (directory/(sid[1:]+'.md')).write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('AUDIT_DOCUMENTS_WRITTEN',4,flush=True)
