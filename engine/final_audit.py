"""Audit-only execution: no cost tiers, benchmark, score or label is computed."""
import gc,json,time,traceback
import pandas as pd
from .safety import ROOT

def audit_row(row,force=False):
    from . import batch
    from .core import run
    from .expansion import prepare_minutes
    from compact_c import compact_dir
    batch.verify_acceptance();dest=batch.RESULTS/row['代号'];dest.mkdir(exist_ok=True,parents=True)
    marker=dest/'pre_score_audit.json';manifest=batch.code_manifest()
    if marker.exists() and not force:
        old=json.loads(marker.read_text(encoding='utf-8'))
        if old.get('completed') and old.get('code_sha256')==manifest:return old
    start=time.perf_counter();print('AUDIT_START',row['代号'],flush=True)
    try:
        f=prepare_minutes(row);s=batch.factory(row,trace=True);result=run(f,s,row['品种'])
        if row['策略'] in ('S01','S02','S12'):
            from .oracle_legacy_final import enumerate_legacy,COLS
            expected,moments,ind=enumerate_legacy(row,f)
            expected.to_csv(dest/'audit_full_independent_trades.csv',index=False)
            actual=result.trades[COLS].reset_index(drop=True)
            ak=set(map(tuple,actual[['entry_index','direction']].to_numpy()));ek=set(map(tuple,expected[['entry_index','direction']].to_numpy()))
            enumeration=dict(expected_fills=len(expected),actual_fills=len(actual),extra=len(ak-ek),missing=len(ek-ak),
                extra_examples=list(ak-ek)[:10],missing_examples=list(ek-ak)[:10],state_from_actual_trades=False)
            (dest/'audit_independent_enumeration.json').write_text(json.dumps(enumeration,ensure_ascii=False,indent=2,default=int),encoding='utf-8')
            pd.testing.assert_frame_equal(actual,expected,check_dtype=False,rtol=1e-9,atol=1e-9)
        if row['策略'] in ('S14','S15','S16'):
            from .audit_opening import audit_opening
            audit_opening(row,f,s,result,dest)
        else:
            from .self_audit import self_audit
            self_audit(row,f,s,result,dest)
        result.trades.to_csv(dest/'audit_execution_trades.csv',index=False)
        (dest/'audit_ruling_counts.json').write_text(json.dumps(dict(counts=result.ruling_counts,events=result.ruling_events),ensure_ascii=False,indent=2),encoding='utf-8')
        compact_dir(dest)
        out=dict(test=row['代号'],completed=True,completed_at_utc=str(pd.Timestamp.now(tz='UTC')),code_sha256=manifest,
            seconds=time.perf_counter()-start,scored=False)
        marker.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
        print('AUDIT_DONE',row['代号'],round(out['seconds'],2),flush=True)
        del result,f,s;gc.collect();return out
    except Exception:
        (dest/'AUDIT_FAILED.txt').write_text(traceback.format_exc(),encoding='utf-8');raise

def audit_ready(row):
    p=ROOT/'results'/row['代号']/'pre_score_audit.json'
    if not p.exists():return False
    from .batch import code_manifest
    e=json.loads(p.read_text(encoding='utf-8'))
    return e.get('completed') and e.get('code_sha256')==code_manifest()
