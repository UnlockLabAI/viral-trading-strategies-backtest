"""Run original packaged regression checks and report unavailable checks honestly."""
from pathlib import Path
import importlib
import json
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    from engine.safety import verify_rule
    verify_rule()
    from tests.acceptance import TESTS
    records = []

    def check(name, function):
        try:
            result = function()
            passed = result is not False
            records.append({"test": name, "status": "PASS" if passed else "FAIL"})
        except Exception:
            records.append({"test": name, "status": "FAIL", "error": traceback.format_exc()})
        print(name, records[-1]["status"], flush=True)
        if "error" in records[-1]:
            print(records[-1]["error"], flush=True)

    for name, function in TESTS:
        if name == "6_resample_dst":
            records.append({"test": name, "status": "UNAVAILABLE", "reason": "Needs historical XAU input/cache and six DST windows; see docs/TESTING.md"})
        else:
            check(name, function)
    suites = [
        ("tests.expansion", "run_new"), ("tests.errata", "run_errata"),
        ("tests.opening_a", "run_opening_tests"), ("tests.s14_extra", "run_extra_s14"),
        ("tests.supplement", "run_supplement_tests"), ("tests.opening15", "run_s15_tests"),
        ("tests.s15_extra", "run_extra_s15"), ("tests.ib", "run_ib_tests"),
        ("tests.ib_oracle", "run_ib_oracle_tests"), ("tests.batch_b", "run_b"),
        ("tests.batch_c_s17", "run_s17_tests"), ("tests.batch_c_s11", "run_s11_tests"),
        ("tests.batch_c_close", "run_close_tests"), ("tests.batch_c_s10", "run_s10_tests"),
        ("tests.rulings", "run_rulings"), ("tests.legacy_final", "run_legacy_final"),
        ("tests.ruling_oracle", "run_deadline_oracle"), ("tests.round4", "run_round4"),
    ]
    for module, function in suites:
        def invoke(module=module, function=function):
            return getattr(importlib.import_module(module), function)()
        check(module + "." + function, invoke)
    from tests.round3 import CASES
    for name, function in CASES:
        if name in ("C2", "C3", "E5"):
            check("round3." + name, function)
        else:
            records.append({"test": "round3." + name, "status": "UNAVAILABLE", "reason": "Archived fixture or complete acceptance receipt missing; see docs/TESTING.md"})
    for record in records:
        if record["status"] == "UNAVAILABLE":
            print(record["test"], record["status"], record["reason"], flush=True)
    destination = ROOT / "tests/public_test_results.json"
    destination.write_text(json.dumps(records, indent=2), encoding="utf-8")
    counts = {status: sum(r["status"] == status for r in records) for status in ("PASS", "FAIL", "UNAVAILABLE")}
    print("PUBLIC_TESTS", counts, flush=True)
    if counts["FAIL"]:
        return 1
    return 2 if counts["UNAVAILABLE"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
