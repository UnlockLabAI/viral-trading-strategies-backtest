"""Run new groups separately and retain machine-readable evidence."""
import json,traceback,time
from engine.safety import ROOT

def run_b():
    from .batch_b_s06 import TESTS
    tests=list(TESTS);evidence=[]
    from .batch_b_s04 import TESTS as S04_TESTS
    tests.extend(S04_TESTS)
    from .batch_b_s08 import TESTS as S08_TESTS
    tests.extend(S08_TESTS)
    from .batch_b_s05 import TESTS as S05_TESTS
    tests.extend(S05_TESTS)
    for test in tests:
        start=time.perf_counter()
        try:test();e=dict(test=test.__name__,passed=True)
        except Exception:e=dict(test=test.__name__,passed=False,error=traceback.format_exc())
        e['seconds']=time.perf_counter()-start;evidence.append(e);print('B_TEST',e,flush=True)
    (ROOT/'tests'/'batch_b_evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    return all(e['passed'] for e in evidence)
