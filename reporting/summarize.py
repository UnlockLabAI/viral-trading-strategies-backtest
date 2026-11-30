"""Regenerate the strategy table using the original final scoreboard function."""
from pathlib import Path
import pandas as pd
from .final_reports import scoreboard


def main():
    root = Path(__file__).resolve().parents[1]
    result = scoreboard(pd.read_csv(root / "results/summary.csv"))
    print(result[["策略", "总标签"]].to_string(index=False))
    # Keep supplied results unchanged; write a separate derived summary.
    result.to_csv(root / "results/strategy_summary_regenerated.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
