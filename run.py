"""Offline command entry point."""
from engine.safety import install,verify_rule,save_access
install()
import argparse
import sys
import time

def main():
    p=argparse.ArgumentParser()
    p.add_argument('task',choices=['data','tests','strategy','batch','report','verify','finalize','plan','audit','all'])
    p.add_argument('--strategy')
    p.add_argument('--plan',help='Alternate CSV plan; plan task reads all strategies without executing')
    p.add_argument('--category',choices=['主测','通用','备选','好奇'])
    p.add_argument('--force',action='store_true',help='Archive selected completed rows inside this folder, then rerun')
    args=p.parse_args();started=time.perf_counter();verify_rule();finalized=False
    try:
        from engine import batch
        if args.plan:batch.PLAN_PATH=__import__('pathlib').Path(args.plan).resolve()
        if args.task=='plan':
            loaded=batch.plan(implemented_only=False)
            print(loaded[['代号','策略']].to_string(index=False));print('PLAN_ROWS',len(loaded));return 0
        if args.task=='audit':
            if not args.strategy:p.error('audit requires --strategy')
            from engine.final_audit import audit_row
            for _,row in batch.plan().query("策略==@args.strategy and 类型=='主测'").iterrows():audit_row(row.to_dict(),force=args.force)
        if args.task in ('data','all'):
            from engine.expansion import prepare_new
            prepare_new()
        if args.task in ('tests','all'):
            from tests.acceptance import run_all
            from tests.expansion import run_new
            from tests.errata import run_errata
            from tests.round3 import run_round3
            old=run_all();new=run_new();errata=run_errata()
            # Fresh code receipt is written only after the original 17 pass.
            if not(old and new and errata):return 1
            from tests.opening_a import run_opening_tests
            from tests.s14_extra import run_extra_s14
            from tests.supplement import run_supplement_tests
            from tests.opening15 import run_s15_tests
            from tests.s15_extra import run_extra_s15
            from tests.ib import run_ib_tests
            from tests.ib_oracle import run_ib_oracle_tests
            from tests.batch_b import run_b
            from tests.batch_c_s17 import run_s17_tests
            from tests.batch_c_s11 import run_s11_tests
            from tests.batch_c_close import run_close_tests
            from tests.batch_c_s10 import run_s10_tests
            for suite in (run_opening_tests,run_extra_s14,run_supplement_tests,run_s15_tests,run_extra_s15,run_ib_tests,run_ib_oracle_tests,run_b,run_s17_tests,run_s11_tests,run_close_tests,run_s10_tests):
                if not suite():return 1
            from tests.rulings import run_rulings
            if not run_rulings():return 1
            from tests.legacy_final import run_legacy_final
            if not run_legacy_final():return 1
            from tests.ruling_oracle import run_deadline_oracle
            if not run_deadline_oracle():return 1
            from reporting.new_findings import diagnose
            registered_diagnostic=diagnose()  # Disclosed diagnostic outside the acceptance gate.
            import json
            (batch.ROOT/'tests'/'acceptance_manifest.json').write_text(json.dumps(batch.code_manifest(),ensure_ascii=False,indent=2),encoding='utf-8')
            current=run_round3()
            if not current:return 1
            from tests.round4 import run_round4
            if not run_round4():return 1
            batch.verify_acceptance()
            from reporting.final_reports import EVIDENCE
            evidence=[dict(item,evidence_file=name) for name in EVIDENCE for item in json.loads((batch.ROOT/'tests'/(name+'.json')).read_text(encoding='utf-8'))]
            __import__('pandas').DataFrame(evidence).to_csv(batch.ROOT/'tests/all_acceptance_summary.csv',index=False)
            complete=[dict(item,authorized_gate=True) for item in evidence]
            complete.append(dict(name='FINAL-NEW-01',passed=registered_diagnostic['diagnostic_passed'],authorized_gate=False,evidence_file='registered_new_diagnostic',detail=registered_diagnostic))
            __import__('pandas').DataFrame(complete).to_csv(batch.ROOT/'tests/all_test_results.csv',index=False)
            print('ACCEPTANCE_TOTAL',len(evidence),'PASS',sum(item['passed'] for item in evidence),flush=True)
            print('ALL_TEST_RECORDS',len(complete),'PASS',sum(item['passed'] for item in complete),'FAIL',sum(not item['passed'] for item in complete),flush=True)
            print('REGISTERED_NEW_DIAGNOSTIC_FAILURES',int(not registered_diagnostic['diagnostic_passed']),'see tests/registered_new_diagnostic.json; kept outside the acceptance gate; side check only',flush=True)
        if args.task in ('strategy','batch','all'):
            if args.task=='strategy' and args.strategy is None:p.error('strategy requires --strategy S01 ... S17 (implemented registry)')
            from engine.batch import run_plan
            run_plan(args.strategy,args.category,force=args.force or args.task=='strategy')
        if args.task in ('report','all','finalize'):
            from reporting.final_reports import main as report
            from reporting.final_facts import main as facts
            report();facts()
        if args.task in ('verify','all','finalize'):
            from reporting.final_checks import verify_delivery
            verify_delivery()
        if args.task in ('all','finalize'):finalized=True
        print('TOTAL_SECONDS',round(time.perf_counter()-started,3),flush=True)
        return 0
    finally:
        save_access('access_'+args.task+'.json')
        if finalized:
            from reporting.final_checks import finalize_last
            finalize_last()

if __name__=='__main__':sys.exit(main())
