"""Hand checks for the frozen multi-main mapping and paired random arithmetic."""
import json
from unittest.mock import patch
import numpy as np
import pandas as pd
import finish_batch as reporting
from engine.safety import ROOT

def run_supplement_tests():
    checks=[]
    cases=[
        (['死','死','活','活'],['活']*8,'半死不活'),
        (['死','死','死','说不清'],['活']*8,'死'),
        (['活','活','活','死'],['活']*8,'半死不活'),
        (['活','活','活','说不清'],['活']*5+['说不清']*3,'活'),
        (['活','活','活','说不清'],['活']*4+['说不清']*4,'半死不活'),
        (['死'],['活']*5,'死')]
    for a,b,expected in cases:assert reporting.total_label(a,b)==expected
    checks.append(dict(name='mapping_strict_majorities',passed=True,manual_expected='4 main:2dead is not majority;3dead is dead;anydead blocksalive;general4/8 notstrictmajority'))
    fake=ROOT/'tests'/'supplement_fixture';results=fake/'results';results.mkdir(parents=True,exist_ok=True)
    rows=[];trials=np.arange(1,1001)
    for symbol,N,net,dist in [('FAKE1',1,.125,np.where(trials%2,0.,.5)),('FAKE2',3,-.125,np.where(trials%2,.25,-.25))]:
        name='S99-main-'+symbol;dest=results/name;dest.mkdir(exist_ok=True)
        for tier in ('zero','base','double'):
            pd.DataFrame(dict(net_return=[net]*N,gross_return=[net]*N,net_r=[net]*N,gross_r=[net]*N)).to_csv(dest/f'trades_{tier}.csv',index=False)
        pd.DataFrame(dict(cost_tier=['zero','base','double'],cost_bps=[0.,0.,0.],strategy_percentile=[50.,50.,50.])).to_csv(dest/'benchmarks.csv',index=False)
        pd.DataFrame(dict(trial=trials,seed=20261124,zero_mean_return=dist)).to_csv(dest/'random_1000.csv',index=False)
        rows.append({'代号':name,'策略':'S99','规则套':'S99-main','品种':symbol,'周期':'M1','类型':'主测',
            'trades':N,'actual_start':'2025-01-01','actual_end':'2025-12-31','mean_net_bps':net*10000,'random_percentile':50})
    df=pd.DataFrame(rows)
    with patch.object(reporting,'ROOT',fake),patch.object(reporting,'RESULTS',results):reporting.supplementary(df)
    merged=json.loads((results/'supplementary'/'S99-main_merged.json').read_text(encoding='utf-8'))
    vector=pd.read_csv(results/'supplementary'/'S99-main_merged_random_1000.csv').base_mean_return
    assert merged['N']==4 and merged['mean_net_bps']==-625 and merged['random_percentile']==25
    np.testing.assert_array_equal(vector,np.where(trials%2,.1875,-.0625))
    checks.append(dict(name='paired_random_weighting',passed=True,manual_expected='N1+N3; actual -0.0625; paired k odd .1875/even -.0625; 500ties => percentile25'))
    # A mandatory unavailable market must invalidate the entire merged null.
    p=results/'S99-main-FAKE2'/'random_1000.csv';d=pd.read_csv(p);d['zero_mean_return']=np.nan;d.to_csv(p,index=False)
    with patch.object(reporting,'ROOT',fake),patch.object(reporting,'RESULTS',results):reporting.supplementary(df)
    merged=json.loads((results/'supplementary'/'S99-main_merged.json').read_text(encoding='utf-8'))
    assert merged['N']==4 and np.isnan(merged['random_percentile']) and merged['reason']
    checks.append(dict(name='required_null_NA_not_dropped',passed=True,manual_expected='keep4trades and NA; never drop unavailable FAKE2'))
    (ROOT/'tests'/'supplement_evidence.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print('SUPPLEMENT_TESTS',len(checks),'passed',flush=True)
    return True

if __name__=='__main__':run_supplement_tests()
