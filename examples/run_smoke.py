"""SYNTHETIC DATA ONLY: code execution checks; results have no meaning."""
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd
from engine.batch import factory, IMPLEMENTED
from engine.bars import session_mask
from engine.core import run, TRADE_COLUMNS
from engine.data import validate
from engine.expansion import STOCKS
from engine.safety import verify_rule


def main():
    print("SYNTHETIC DATA ONLY. Invented prices; all performance results are meaningless.")
    verify_rule()
    source = ROOT / "examples/synthetic_data/raw/XAU_M1.csv"
    if not source.is_file():
        print("First run: python examples/make_synthetic_data.py", file=sys.stderr)
        return 1
    minutes = pd.read_csv(source)
    minutes["timestamp"] = pd.to_datetime(minutes.timestamp, utc=True, format="ISO8601").astype("datetime64[ns, UTC]")
    validate(minutes)
    summary = pd.read_csv(ROOT / "results/summary.csv")
    output = ROOT / "examples/smoke_results"
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for sid in IMPLEMENTED:
        count = 0
        try:
            candidates = summary.loc[(summary["策略"] == sid) & (summary["类型"] == "主测")]
            # Exercise both main families of S16 while reporting one strategy row.
            selected = [candidates.iloc[0]] if sid != "S16" else [
                candidates.loc[candidates["规则套"].str.startswith("S16" + family)].iloc[0]
                for family in ("A", "B")
            ]
            for number, selected_row in enumerate(selected, 1):
                row = selected_row.to_dict()
                strategy = factory(row)
                sample = minutes.copy(deep=True)
                if row["品种"] in STOCKS:
                    sample = sample.loc[session_mask(sample.timestamp)].reset_index(drop=True)
                sample["signal_day"] = True
                result = run(sample, strategy, row["品种"])
                if not set(TRADE_COLUMNS).issubset(result.trades.columns):
                    raise RuntimeError("Execution did not return the original trade schema")
                count += len(result.trades)
                result.trades.to_csv(output / f"{sid}_{number}_trades.csv", index=False)
            rows.append({"strategy": sid, "ran": "PASS", "trades": count})
        except Exception:
            traceback.print_exc()
            rows.append({"strategy": sid, "ran": "FAIL", "trades": count})
    table = pd.DataFrame(rows)
    print(table.to_string(index=False))
    table.to_csv(output / "smoke_summary.csv", index=False)
    return 0 if len(rows) == 14 and all(r["ran"] == "PASS" for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
