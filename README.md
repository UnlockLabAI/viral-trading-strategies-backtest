# Unlock Lab: 14 trading strategies, tested

This is the code, locked judging rules and saved result summaries for the Unlock Lab video testing mechanical versions of 14 public YouTube trading strategies. Start with the video: https://youtu.be/s2eL2gYJTQc. The strategy code uses the original experiment IDs.

Spoiler warning: the results below give away the ending of the video.

**14 strategies: 0 Alive, 11 Dead, 3 Half-alive.** See [all 14 videos and final labels](docs/STRATEGIES.md), [the saved test summaries](results/summary.csv) and [full results and disclosures](docs/full-results-and-disclosures.md).

## How the test worked

- A fixed $1,000 on every signal, with no compounding.
- Trading costs are fixed assumptions.
- The pass-or-fail rules were locked before the strategies were tested.
- Every test is compared with 1,000 random traders: same number of trades, same direction, same holding time, random entries.
- Each test is labelled Alive, Dead or Unclear. A whole strategy can also be Half-alive.

The exact locked rules are in [verdict_rule.md](docs/verdict_rule.md), with the [multi-main-test mapping](docs/verdict_mapping.md). A test needs positive average net return, a random percentile strictly above 95, positive average net returns in both time halves, and at least 100 trades to be Alive. With trades present, nonpositive base-cost average return or nonpositive zero-cost total return makes it Dead. Zero trades are Unclear; otherwise the remaining cases are Unclear. A small losing sample is still Dead.

For a whole strategy to be Alive, a strict majority of its main tests must be Alive, none may be Dead, and a strict majority of its generalization tests must be Alive. A strict majority of Dead main tests makes it Dead; the remainder are Half-alive. Alternatives and the unscored side check do not replace the main tests.

## Limits

- Costs are fixed assumptions: no measured spreads, funding or borrowing fees.
- Some markets are stand-ins: Nasdaq and gold proxies in place of futures, Ethereum and Bitcoin in place of Dogecoin and Litecoin, and my Bitcoin data in place of the exchange feed shown in one video. EURGBP, GBPJPY and AUDJPY are synthetic cross rates. Nvidia was my own pick for one test.
- The Bitcoin data has gaps, and days with missing minutes were filtered out after the fact, which shrinks some samples.
- No margin or forced liquidation is simulated.
- More than two hundred rule decisions are mine, not the creators'.
- I changed my own data rules twice along the way.
- One later code review was not fully blind.
- The "take the other side" check was added after the results were in. It is outside the locked rules.

## Try the code

Use Python 3.11 or newer (tested on 3.11.9 with numpy 2.4.6, pandas 3.0.3, pyarrow 24.0.0). Run these commands from this folder:

```text
python -m pip install -r requirements.txt
python examples/make_synthetic_data.py
python examples/run_smoke.py
python examples/run_tests.py
```

**SYNTHETIC DATA ONLY: these are invented random prices, used only to check that the code runs. Every result from them is meaningless.** The generator writes only to examples/synthetic_data. The smoke test imports and executes all 14 strategies, keeps their original timeframes, and accepts zero trades. It does not repeat the historical experiment or judge performance. Generated trade tables go to examples/smoke_results.

The test entry point reported **28 pass, 0 fail, 7 unavailable** with the tested dependencies. The seven unavailable checks require historical data or old fixtures that are not distributed with this package. The runner therefore returns a nonzero status (exit 2) by design. See [test details and missing inputs](docs/TESTING.md).

For real prices, read [DATA.md](docs/DATA.md) for instruments, dates, UTC format, file names and preparation commands. No price data is distributed. The original run.py is retained for regression coverage; its historical report/finalize modes need excluded production archives and are not supported as public entry points. Use `python -m reporting.summarize` to regenerate a strategy table from the included summary using the original mapping.

## A note on language

Code comments, result-table column names, test plans and labels are written in Chinese. These terms appear in the package:

| Chinese | English |
|---|---|
| 死 | Dead |
| 活 | Alive |
| 半死不活 | Half-alive |
| 说不清 | Unclear |
| 主测 | main test |
| 备选 | alternative version |
| 旁证 | side check |
| 裁决 | a written ruling on an ambiguous rule |
| 代号 | test id |
| 策略 | strategy |
| 品种 | market |
| 周期 | timeframe |

## How the code was written

Code was written with Claude and reviewed by a second AI model.

Not financial advice. For education and research.

Thanks to these creators for explaining their rules in public. I tested mechanical versions written from the videos, not anyone's account or actual performance.
