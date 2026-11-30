"""Prepare user-supplied minute files offline with the original cleaning functions."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd
from engine.safety import SOURCES, verify_rule
from engine.data import CACHE, file_sha, validate, prepare_all
from engine.expansion import STOCKS, CROSSES, prepare_new, synthesize


def main():
    verify_rule()
    # Match the original raw-source preparation before applying stock-specific rules.
    prepare_all()
    # prepare_new preserves existing stock caches. Remove only the just-built raw
    # stock caches so that its original session/split rules prepare them afresh.
    for symbol in STOCKS:
        target = CACHE / f"{symbol}_M1.parquet"
        if target.parent.resolve() != (ROOT / "cache").resolve():
            raise RuntimeError("Expected package-local cache")
        target.unlink()
    prepare_new()
    for symbol, (left, right, operation) in CROSSES.items():
        a = pd.read_parquet(CACHE / f"{left}_M1.parquet")
        b = pd.read_parquet(CACHE / f"{right}_M1.parquet")
        result = synthesize(a, b, operation)
        validate(result)
        result.to_parquet(CACHE / f"{symbol}_M1.parquet", index=False, compression="zstd")
        print("PREPARED", symbol, len(result))
    # Stock caches above intentionally replace raw caches. Record their final bytes
    # so the original source-verification routine sees the prepared files.
    cache_records = []
    for target in sorted(CACHE.glob("*_M1.parquet")):
        cache_records.append({"symbol": target.name.removesuffix("_M1.parquet"),
                              "filename": target.name,
                              "rows": len(pd.read_parquet(target, columns=["timestamp"])),
                              "bytes": target.stat().st_size,
                              "sha256": file_sha(target)})
    pd.DataFrame(cache_records).to_csv(ROOT / "pilot/cache_manifest.csv", index=False)
    print("Data prepared. Read docs/TESTING.md before attempting the full original acceptance gate.")


if __name__ == "__main__":
    main()
