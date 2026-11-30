"""Diagnostic only: record the known side-check mismatch."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import pandas as pd
from engine.core import run
from engine.api import Strategy

def diagnose():
    class Probe(Strategy):
        strict_rules=True;timeframes=('4h_utc01',);day_mode='utc0'
        def __init__(self,relaxed):
            self.callbacks=[]
            if relaxed:self.intraday_minimum=228
        def on_close(self,ctx):
            bar=ctx.history['4h_utc01'][-1]
            self.callbacks.append(dict(open_time=str(bar.open_time),minutes=bar.minute_count,reset=ctx.reset_required))
    def frame(start,n):return pd.DataFrame(dict(timestamp=pd.date_range(start,periods=n,freq='min',tz='UTC'),open=100.,high=100.,low=100.,close=100.))
    f=pd.concat([frame('2025-01-01 01:00',240),frame('2025-01-06 01:01',479)],ignore_index=True)
    side=Probe(True);default=Probe(False);run(f,side,'AUDJPY');run(f,default,'AUDJPY')
    actual=[v['reset'] for v in side.callbacks];expected=[False,True,False]
    assert len(actual)==3 and [v['minutes'] for v in side.callbacks]==[240,239,240]
    assert [v['reset'] for v in default.callbacks]==[False,True]
    before_scores=not any((ROOT/'results').glob('*/row_summary.json'))
    original=ROOT/'new_finding_before_scores.json'
    first_seen=json.loads(original.read_text(encoding='utf-8'))['first_seen_before_scoring'] if original.exists() else before_scores
    record=dict(id='FINAL-NEW-01',first_seen_before_scoring=first_seen,this_run_before_scoring=before_scores,specification='裁决1第3条：超过72小时断档仍行政退出并重置；只放宽桶合格门槛',
        diagnostic_passed=actual==expected,expected_reset_flags=expected,actual_reset_flags=actual,side_callbacks=side.callbacks,default_callbacks=default.callbacks,
        scope='仅新增95%旁证可纳入首恢复部分H4；14策略默认完整日内桶路径不受此例影响',
        cause='核心日内重置仍比较名义桶open_time；首恢复01:01晚于名义01:00，使239分钟恢复桶漏掉reset，下一完整桶才重置。与S17日线问题同型；此处仅记录旁证限制。',
        action='保留已知限制；旁证不计分。真实旁证是否触发另量化，不用结果调整。')
    if not original.exists():
        assert before_scores
        original.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'tests/registered_new_diagnostic.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    p=ROOT/'docs/rule_questions.md';text=p.read_text(encoding='utf-8')
    marker='## 已知旁证限制\n无新增。'
    assert marker in text or 'FINAL-NEW-01' in text
    text=text.replace(marker,'## 已知旁证限制\n1. 【FINAL-NEW-01；未修；仅旁证】S05的95%旁证若长断档后首个合格H4桶缺开头分钟，核心仍按名义桶起点消费reset：首恢复部分桶没有重置，下一桶才重置。假行情旧段240分钟、断档超过72小时、恢复01:01起239分钟，再接完整240分钟；应为[False, True, False]，实际[False, False, True]。默认完整桶路径为[False, True]，不受此例影响。相关修复仅限S17日线。旁证不计分；真实触发次数另量化。')
    p.write_text(text,encoding='utf-8')
    print('REGISTERED_DIAGNOSTIC',record['id'],'PASS' if record['diagnostic_passed'] else 'FAIL (known side-check limitation)',flush=True)
    return record
if __name__=='__main__':diagnose()
