"""SYNTHETIC DATA ONLY: invented prices for code checks; results have no meaning.

This is a seeded random walk, not observations from any market.
"""
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SEED = 20261124
WARNING = "SYNTHETIC DATA ONLY. Invented prices; all performance results are meaningless."


def main():
    print(WARNING)
    rng = np.random.default_rng(SEED)
    count = 12 * 1440
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.0005, count)))
    opening = np.r_[100.0, close[:-1]]
    spread = rng.uniform(0.005, 0.06, count)
    frame = pd.DataFrame({
        "timestamp": pd.date_range("2025-01-06", periods=count, freq="min", tz="UTC"),
        "open": opening,
        "high": np.maximum(opening, close) + spread,
        "low": np.minimum(opening, close) - spread,
        "close": close,
    })
    out = HERE / "synthetic_data"
    (out / "raw").mkdir(parents=True, exist_ok=True)
    frame.to_csv(out / "raw" / "XAU_M1.csv", index=False)
    (out / "WARNING.txt").write_text(WARNING + "\nSeed: " + str(SEED) + "\n", encoding="utf-8")
    print("Generated", len(frame), "invented minute bars in examples/synthetic_data/raw/XAU_M1.csv")


if __name__ == "__main__":
    main()
