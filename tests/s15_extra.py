"""Additional S15 independent-ledger and state checks; no strategy edits."""
import json
import pandas as pd
from tests.opening_a import fixture,mirror
from strategies.s15_opening_retest import OpeningRetest
from engine.core import run
from engine.oracle_opening import enumerate_retest
from engine.safety import ROOT

def run_extra_s15():
    checks=[]
    def record(name,condition,expected):
        assert condition,(name,expected)
        checks.append(dict(name='S15_extra_'+name,passed=True,manual_expected=expected))
    cases=[[[95,100,90,95]]*5+[[99,103,99,102],[101,104,100,103],[103,104,102,103]],
        [[95,100,90,95]]*5+[[99,103,99,102],[102,103,99,100],[103,104,101,102],[104,105,102,103],[103,104,102.5,103]],
        [[95,100,90,95]]*5+[[99,103,99,102],[101,104,100,103],[99,100,98,99],[99,104,99,103],[103,104,102,103]]]
    cols=['entry_time','direction','entry_price','initial_stop','exit_time','exit_price','exit_reason','exit_at_open']
    for k,rows in enumerate(cases):
        for short in (False,True):
            f=fixture(rows);f=mirror(f) if short else f
            for variant in ('main','altA','altB'):
                a=run(f,OpeningRetest(variant=variant),'NAS').trades;b,_=enumerate_retest(f,'NAS',variant)
                pd.testing.assert_frame_equal(a[cols],b[cols],check_dtype=False)
                record(f'oracle_{k}_{short}_{variant}',True,'independent minute state/execution agrees on hand-priced normal, reconfirm, rejection and mirror geometries')
    rows=[[95,100,90,95]]*5+[[99,103,99,102],[101,110,100,103],[103,111,99,100],[99,103,99,102],[101,104,100,103],[103,104,102,103]]
    for short in (False,True):
        f=fixture(rows);f=mirror(f) if short else f
        for variant in ('main','altA','altB'):
            s=OpeningRetest(variant=variant);a=run(f,s,'NAS')
            record(f'first_minute_count_{short}_{variant}',len(a.trades)==1 and s.entries==1 and a.trades.exit_index.iloc[0]==7,'first fill stops in entry minute; all three variants count that actual fill and block later fresh signal')
    class Observe(OpeningRetest):
        def __init__(self):super().__init__();self.holding_observations=[]
        def on_close(self,ctx):
            q=super().on_close(ctx)
            if ctx.position is not None:self.holding_observations.append(self.qual==0 and self.b0 is None and q is None)
            return q
    rows=[[95,100,90,95]]*5+[[99,103,99,102],[101,104,99,103],[103,104,102,103],[101,104,100,103],[101,104,100,103]]
    s=Observe();run(fixture(rows),s,'NAS')
    record('holding_no_cached_breakout',len(s.holding_observations)>0 and all(s.holding_observations),'a later boundary retest while holding aboveSL99 creates neither qualification nor Intent')
    (ROOT/'tests'/'opening15_extra_evidence.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print('S15_EXTRA_TESTS',len(checks),'passed',flush=True)
    return True

if __name__=='__main__':run_extra_s15()
