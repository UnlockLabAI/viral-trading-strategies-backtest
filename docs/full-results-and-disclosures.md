# Full results and disclosures

Unlock Lab tested mechanical versions written from public videos, not anyone’s account or actual performance. All extra decisions below are ours. This is education and research, not financial advice.

## Final strategy labels

14 strategies: 0 Alive, 11 Dead, 3 Half-alive. The frozen strategy mapping has no separate Unclear branch.

A strategy passes only if a strict majority of its main tests are Alive, none are Dead, and a strict majority of its generalization tests are Alive. Alternatives and curiosity tests cannot replace the main version.

| Strategy | Video/channel | Final label | Reason |
|---|---|---|---|
| S15 | Scarface Trades: My Simple "9:30AM Candle" Scalping Strategy (Backtested 1000 Times) | Dead | All 1 main-test rows were Dead after base costs. |
| S12 | TradingLab: BEST MACD Trading Strategy [86% Win Rate] | Dead | All 1 main-test rows were Dead after base costs. |
| S08 | Jooviers Gems: The Heikin Ashi Scalping Strategy (Stupid Simple And Proven) | Dead | All 1 main-test rows were Dead after base costs. |
| S11 | Data Trader: The BEST 5 Minute Scalping Strategy Ever (Simple and Proven) | Dead | The main tests include 2 Dead rows and 1 Unclear row; the strategy fails the locked mapping. |
| S04 | TradingLab: The Heikin Ashi Trading Strategy (Simple & Effective) | Dead | All 1 main-test rows were Dead after base costs. |
| S01 | TradingLab: Bollinger Band + RSI Trading Strategy That Actually Works | Dead | All 1 main-test rows were Dead after base costs. |
| S02 | Data Trader: BEST Moving Average Strategy for Daytrading Forex (Easy Crossover Strategy) | Dead | All 3 main-test rows were Dead after base costs. |
| S10 | JadeCap: The "Daily Sweep" Is The EASIEST Way To Become Profitable FAST | Dead | All 1 main-test rows were Dead after base costs. |
| S13 | Jdub Trades: This 1 Minute Scalping Strategy Works Everyday (Stupid Simple and Proven) | Dead | All 3 main-test rows were Dead after base costs. |
| S14 | Jesse Rogers at Casper Trading: This Scalping Strategy Works Everyday (Stupid Simple And Proven) | Dead | All 1 main-test rows were Dead after base costs. |
| S16 | Fit Mom Trader: my trading strategy is boring, but it made me $100,000 in 2 months | Dead | All 4 main-test rows were Dead after base costs. |
| S05 | Data Trader: BEST Day Trading Strategy for Beginners (with ZERO experience) | Half-alive | Insufficient main-test data; the relaxed side check is unscored. |
| S17 | Trading Notes: The SIMPLE Strategy That Made Him Turn $1,600 Into $350 MILLION | Half-alive | The Bitcoin main row passed, but most generalization rows did not pass. |
| S06 | TradingLab: Highly Profitable DEMA + SuperTrend Trading Strategy | Half-alive | An Ethereum main row passed; Bitcoin was Unclear and no generalization row passed. |

## Scored test rows

156 scored tests: 10 Alive, 117 Dead, 29 Unclear. The additional side check is excluded. These rows and their trades are correlated, not independent samples.

The Alive cells are:

| Test | Trades | Random percentile | Caution |
|---|---:|---:|---|
| S06-main-ETH-M15 | 1981 | 99.6 | ETH replaces DOGE/LTC; quote gaps. |
| S06-altA-ETH-M15 | 2673 | 99.9 | ETH replaces DOGE/LTC; quote gaps. |
| S06-altB-ETH-M15 | 1302 | 95.1 | ETH replaces DOGE/LTC; quote gaps. |
| S06-altC-ETH-M15 | 2091 | 99.2 | ETH replaces DOGE/LTC; quote gaps. |
| S11-gen-NAS-H4_M5 | 2121 | 98.6 | Nasdaq proxy; strict first-four-hour window; quote gaps; different sample periods. |
| S17-main-BTC | 614 | 100.0 | BTC quote proxy for BYBIT; weekend gaps hide the price path. |
| S17-atrma-BTC | 612 | 100.0 | BTC quote proxy for BYBIT; weekend gaps hide the price path. |
| S17-short-BTC | 1170 | 100.0 | BTC quote proxy for BYBIT; weekend gaps hide the price path. |
| S17-exitclose-BTC | 554 | 99.8 | BTC quote proxy for BYBIT; weekend gaps hide the price path. |
| S17-closeanchor-BTC | 615 | 99.8 | BTC quote proxy for BYBIT; weekend gaps hide the price path. |

## Notes on the film

### Scarface Trades — 9:30AM candle scalping (S15)

- I show Claude's s15_opening_retest.py for Scarface Trades and s12_macd_zero.py for TradingLab's MACD strategy.

- I use real SPY 1-minute candles from 2025-04-10, 09:30–11:29 New York time, for the example chart.

- I test a 5-minute opening range followed by a break and retest. I redraw his backtest panel rather than use a screenshot; I cannot compare the periods one to one because his panel gives no dates.

- I read 773 winning trades, 533 losing trades and a profit factor of 4.15 on his backtest screen.

- I test SPY shares with 5-minute and 1-minute charts from 2020-05-04 to 2026-04-30, with 1,297 trades: 405 net wins and 892 net losses.

- I compare his displayed 59.15% win rate with my 31.23% after costs, a gap of 27.92 percentage points. I get a net total of −$132.12 and beat 47.4% of random traders.

- I test SPY shares only, with no options, futures or account simulation. I add up separate $1,000 orders rather than report an account return.

- I show a SPY long trade from 2022-12-21: entry at 10:01 at 383.61, exit at 10:31 at the take-profit level, and +0.41% after costs.

- I assume 1 bp per trade, or −$129.70 over the 1,297 trades from 2020-05-04 to 2026-04-30.

- I use real SPY mornings starting at 09:30 in the session grid; I use the jumping bracket to illustrate random entries.

- I take the quote about waiting for weak price action from 7:36–8:14 in Scarface Trades' video. I show the short side; I mirror it for the long side by requiring a touch of the high, a close above it and a green candle.

- I choose a clear example from 534 valid signals: the SPY 1-minute candle at 2021-02-05 09:43 New York time. I use 387.71 as the low of the first five minutes; I show a red candle closing below it at 387.63. I show the matching code in s15_opening_retest.py, lines 65, 72 and 73.

### Random traders, scoring and the reversal check

- I match the market, eligible hours, trade count, direction of each trade, holding time and costs when I draw random entries by computer. I treat higher percentiles as better and count ties as half.

- I wrote the pass-or-fail rules before testing: a test must beat more than 95% of 1,000 random traders. I label each test Alive, Dead or Unclear and score 156 tests across 14 strategies.

- I reverse the same trades at the same times and prices, keep costs unchanged and reverse the random traders too. I assume 1 bp per round trip for Scarface Trades. I added this check after the results, outside the locked rules, and give it no verdict labels.

- I cannot tell skill from luck with fewer than 20 trades.

- I show all 1,297 Scarface Trades trades after costs, with green for gains and red for losses. I get 848 winners after reversal, compared with the original 31.23% win rate.

- I get +$2.42 from reversed price moves, −$129.70 in unchanged costs and −$127.28 net for Scarface Trades.

- I report the share of the also-reversed 1,000 random traders each reversed test strictly beats. I get the highest share, 94.2%, for Jdub Trades on NVDA with 15-minute candles.

- I get main-test random percentiles of 47.4% for Scarface Trades, 31.7% for TradingLab's MACD and 99.1% for Jooviers Gems, using matched markets, trade counts, directions and holding times with random entries.

- I require more than half of the main tests Alive, none Dead, and more than half of the other-market tests Alive for a strategy to pass. I label it Dead if most main tests are Dead, and Half-alive otherwise. I do not treat one green test as a strategy pass.

- I count ten Alive tests across three strategies: TradingLab DEMA + SuperTrend's Ethereum main test and three alternatives; Trading Notes' Bitcoin main test and four alternatives; and Data Trader's first-four-hour-candle test on the Nasdaq proxy. I list each of these ten tests in the scored-test table above.

- I require at least three of four other-market tests Alive. I get zero of four for TradingLab's DEMA + SuperTrend and one of four for Trading Notes. I count Trading Notes' Bitcoin main test on both sides because it is also a general-market test.

### TradingLab — MACD (S12)

- I test Ethereum on 15-minute bars from 2022-01-01 to 2026-05-04. I get 147 wins and 260 losses after costs over 407 trades, a 36.12% win rate, 49.88 percentage points below the title's 86%.

- I place a separate fixed $1,000 order per signal, without a running account balance, and assume 8 bp per trade, totaling −$325.60 over 407 trades.

- I keep the same 407 trades when I set costs to zero; I still get −$281.77 and a Dead label.

- I get a random percentile of 31.7%: 683 of the 1,000 random traders do better with the same trade count, directions and holding times.

### Jooviers Gems — Heikin Ashi + 100 EMA (S08)

- I use a Nasdaq 100 CFD on 1-minute candles in place of micro Nasdaq futures. I do not match their contract size, rolls or costs.

- I compare his eight replayed trades with every signal from my rules between 2020-05-04 and 2026-05-03: 1,737 trades, with 612 wins and 1,125 losses after costs. I allow new trades only from 10:00 to 12:00 New York time.

- I use real Nasdaq 100 CFD 1-minute prices from 2022-02-24 on the New York clock for the setup chart. I show Heikin-Ashi candles with EMA 100 calculated on their closes to illustrate the rules rather than a result.

- I assume 1 bp per trade, or 10¢ on each fixed $1,000 order, and get −$55.49 net. I use the same trades at every cost level; I could get a different result with another broker's costs.

### Data Trader — First four-hour candle (S11)

- I use real EURUSD 4-hour prices from my data on the New York clock in the week of 2026-03-16 for the chart.

- I use 01:00–05:00 New York time as the first four-hour EURUSD candle, following his chart. I use the same start for gold as my own assumption.

- I compare my test with his six EURUSD examples, five of them winners, for which he reports about 83%. I count wins after costs, and I use a different test period.

- I refer to 8:22–8:46 in his video for his point that a more accurate Bitcoin result needs far more than seven trades.

- I test 4,977 EURUSD trades during 2010–2026 with a fixed $1,000 per trade and trading costs. I beat 43.0% of the random traders; 570 of 1,000 do better with matched trade counts, directions, holding times and costs.

- I split the gold test from 2010-01-01 to 2026-11-13 at 2018-06-08 and assign trades by exit time. I get 2,631 trades and +$437.55 in the first half, then 2,808 trades and −$196.24 in the second half.

- I require at least 100 trades and a random percentile above 95 under my rules written before testing. I get a 99.6% percentile and +$241.31 overall for gold, but I label it Unclear because the second half loses money.

- I derive this strategy's Dead label from three main tests: EURUSD and Bitcoin with stand-in data are Dead, and gold is Unclear.

### Rule decisions, code reviews and illustrations

- I count 201 decisions as 173 + 28 rows in two lists, listing shared execution rules once per strategy. I count my choices rather than creator mistakes, and I use short English summaries of those lists.

- I kept only the first review batch, covering S01, S02, S12 and S13, fully blind. I did not fully isolate later reviews; in one, the reviewer could see scores in a script but did not use them to judge the rules. I had three separate reviews.

- I found six kinds of mismatch with the written rules: old signals re-dated as new, splits guessed from price jumps, orders kept across gaps, stop-versus-target ordering within a minute, frozen stop updates after a missing minute, and a setup used up by a rejected order.

- I fixed the old-signal problem by keeping the first confirmation time while a setup remains valid in Jdub Trades' opening-breakout code, s13_opening_breakout.py, line 77.

- I count 5,114 trades that differ between buggy and fixed runs: 2,855 + 2,259 added, cancelled or changed trades. I do not report that as a net change in trade count.

- I changed my data rules twice, both times after the first run.

- I use an illustration for another coder's possible version: I show the same real code with two lines marked where another coder could choose differently.

- I use illustrations for the test-run screen and comment box. I use the real deliberately broken test-suite copy, s14_extra.py, for the broken code. I give my tests code I know is broken and trust them after they catch it; I show broken code failing and fixed code passing.

### TradingLab — Heikin Ashi + stochastic (S04)

- I show an NVDA entry signal on 15-minute Heikin-Ashi candles at 2019-06-10 13:00 New York time, using split-adjusted prices. I draw the long line from daily closes.

- I chose Nvidia as a stand-in because I could not reliably identify the stock in his video.

- I get one short trade: entry on 2019-06-10 at $3.73 and exit on 2025-11-11 at $194.45 on the opposite signal. I test from 2019-01-02 to 2026-06-02 and assume 1 bp per trade.

- I do not simulate margin, borrowing costs or forced liquidation. I therefore do not present the −5,119.09% loss on this single 15-minute alternative trade as a loss a real margin account could have carried.

- I use an illustration for the exit-rule picture rather than price data.

### Other strategies and the quick-round chart

- I show net results after costs for fixed $1,000 orders. I get 18 daily TSLA trades, 50.00% winners and −$1,912.54 for TradingLab's Bollinger Band + RSI (S01). I get 1,594 EURGBP 1-hour trades and −$300.27, 410 EURGBP 3-hour trades and −$254.67, and 1,464 GBPJPY 1-hour trades and −$36.44 for Data Trader's moving-average crossover (S02). I get 221 trades, 28.05% winners and −$125.93 for JadeCap's Daily Sweep (S10), using daily, 1-hour and 5-minute Nasdaq proxy candles. I get 1,459 TSLA, 1,431 NVDA and 1,312 QQQ trades with −$312.77, −$520.78 and −$74.64 respectively for Jdub Trades' breakout (S13), using 15-minute, 5-minute and 1-minute candles. I get 1,533 trades, 33.01% winners and −$211.72 for Jesse Rogers at Casper Trading's scalping strategy (S14), using 5-minute and 1-minute Nasdaq proxy candles. I get 1,074, 2,760, 575 and 1,785 trades, with −$123.65, −$535.10, −$84.39 and −$350.31 respectively, for Fit Mom Trader's two 5-minute variants on Nasdaq and gold (S16).

- I treat TradingLab's 18 Bollinger Band + RSI main-test trades as reference only because there are fewer than 100, and I use no stop-loss under the written rules. I build EURGBP and GBPJPY from two legs for Data Trader's moving-average crossover. I use a Nasdaq CFD in place of futures for JadeCap and Jesse Rogers at Casper Trading. I test stocks and an ETF directly for Jdub Trades, using only the breakout model and leaving out subjective filters. I use a Nasdaq CFD for MNQ micro futures and XAUUSD for MGC micro gold futures for Fit Mom Trader.

- I show 13 main tests after costs in the quick-round chart, and I shorten the Bollinger Band + RSI bar with an axis break.

- I treat Fit Mom Trader's account payouts as withdrawals rather than backtests of these rules. I run four main tests and use the first 60-minute range for her strategy.

- I test Data Trader's beginner strategy (S05) on synthetic AUDJPY 4-hour candles. I get five trades in the order loss, win, loss, loss, loss, for one winner and four losers and a single-test Unclear label.

- I add an unscored side check after seeing the results, allowing a 4-hour candle to contain 228 of its 240 minutes. I get 50 trades, 20.00% winners and −$227.33 after costs. I do not use it to replace the main test or change the strategy label.

### Trading Notes — 20-period breakout (S17)

- I test the rules in his video, not Richard Dennis's complete historical method.

- My Bitcoin quotes stand in for the BYBIT BTCUSDT feed shown in his video: same coin, a different price feed.

- I show a real Bitcoin 1-hour breakout trade: entry at 2018-07-16 10:00 UTC, exit at 2018-07-18 20:08 UTC and +$120.89 on a $1,000 order. I calculate the chart's 20-bar high line on whole hours.

- I test Bitcoin on 1-hour candles from 2017-05-09 to 2026-11-13, with 614 separate $1,000 trades and +$3,728.61 net. I beat all 1,000 random traders and label this main test Alive.

- I measure missing minutes in my Bitcoin data by UTC weekday from 2017-05-09 to 2026-11-13: Monday 1.0%, Tuesday 1.0%, Wednesday 1.1%, Thursday 0.6%, Friday 4.5%, Saturday 30.2% and Sunday 27.1%.

- I show a real trade from 2017-06-22 to 2017-06-25 in the gap chart. I know only the two endpoints of the dashed line, not the price path between them.

### TradingLab — DEMA + SuperTrend (S06)

- I use ETH and BTC because my data does not cover DOGE or LTC.

- I get 1,981 Ethereum 15-minute trades, +$1,276.37 net and a 99.6% random percentile, with an Alive main-test label. I get 3,848 Bitcoin 15-minute trades and a 98.7% random percentile, with an Unclear main-test label. I report Trading Notes' 614 Bitcoin trades and Alive main-test label separately.

- I assume 8 bps per round trip on ETH and BTC in the main test and 16 bps when doubled.

### Data and scope

- I use stand-ins or synthetic prices in 16 of 24 main tests: Nasdaq CFDs for futures, ETH and BTC for DOGE and LTC, and AUDJPY, EURGBP and GBPJPY built from two other pairs.

## Complete limitations and process record

The following items translate every bullet in the frozen disclosure list.

- Completed 157/157 rows in two parts: the first 81 reached the time limit, and this continuation ran 76. Code was frozen at the accepted second-version baseline; the first 81 result files and all their existing summary fields were unchanged byte for byte.
### Data and execution

- AAPL coverage in this run: 2020-05-04 to 2026-04-30. The endpoint years are incomplete and must not be described as full years.
- AUDJPY coverage in this run: 2010-01-03 to 2026-06-09. The endpoint years are incomplete and must not be described as full years.
- BTC coverage in this run: 2017-05-09 to 2026-11-13. The endpoint years are incomplete and must not be described as full years.
- ETH coverage in this run: 2022-01-01 to 2026-05-04. The endpoint years are incomplete and must not be described as full years.
- EURGBP coverage in this run: 2010-01-01 to 2026-04-30. The endpoint years are incomplete and must not be described as full years.
- EURUSD coverage in this run: 2010-01-01 to 2026-05-03. The endpoint years are incomplete and must not be described as full years.
- GBPJPY coverage in this run: 2010-01-03 to 2026-04-30. The endpoint years are incomplete and must not be described as full years.
- NAS coverage in this run: 2020-05-04 to 2026-05-03. The endpoint years are incomplete and must not be described as full years.
- NVDA coverage in this run: 2019-01-02 to 2026-06-02. The endpoint years are incomplete and must not be described as full years.
- QQQ coverage in this run: 2020-05-04 to 2026-05-01. The endpoint years are incomplete and must not be described as full years.
- SPY coverage in this run: 2020-05-04 to 2026-04-30. The endpoint years are incomplete and must not be described as full years.
- TSLA coverage in this run: 2019-01-02 to 2026-06-02. The endpoint years are incomplete and must not be described as full years.
- XAU coverage in this run: 2010-01-01 to 2026-11-13. The endpoint years are incomplete and must not be described as full years.
- BTC does not have continuous 7×24 quotes. There are quote gaps on weekends, especially early in the sample. Price touches inside gaps are unobservable; no prices were invented to fill them.
- S16 also selects days by whether the last minute before its prescribed cutoff has a quote, an after-the-fact endpoint filter. Missing session minutes trigger an administrative exit at the last visible close before the gap under the data convention. This is a cleanup convention, not an execution knowable in advance during trading. Future-price perturbations hold the missing-data layout fixed and cannot remove this limitation.
- For BTC, using quoted UTC days within the test dates as the denominator, 964/3298 days (29.23%) had fewer than 1368 minutes, blocking new entries; existing positions still received protection at visible quotes. Days with no quotes at all are excluded from this denominator.
- For ETH, using quoted UTC days within the test dates as the denominator, 293/1585 days (18.49%) had fewer than 1368 minutes, blocking new entries; existing positions still received protection at visible quotes. Days with no quotes at all are excluded from this denominator.
- Gold is missing the first quarter of 2020. The sample includes 2011–2015, but cannot be described as continuous and gap-free since 2010.
- Stocks/ETFs include regular trading hours only. Half days, days with fewer than 371 bars, and specifically flagged abnormal days were excluded. The final TSLA/NVDA days whose prices were not independently checked were excluded. Splits are recognized only on fixed dates.
- The split factor is the event day's first open divided by the preceding eligible day's last close; this removes the actual overnight return. If either day is ineligible, an administrative exit and a new segment are used.
- EURGBP=EURUSD/GBPUSD; GBPJPY=GBPUSD×USDJPY; AUDJPY=AUDUSD×USDJPY. Only exact timestamp intersections of the two legs are used. Minute closes generate identical open/high/low/close values, narrowing the high-low range. These are not executable cross-currency quotes.
- The whole-day 371/1368 quality filters select the sample after the fact: during trading, afternoon missing quotes are not yet knowable. Future-price perturbations preserve the missing-data layout and cannot detect this limitation.
- A single missing minute invalidates an intraday bucket. Opening-range/first-four-hour setups are skipped if required minutes are absent. The sole exception is the after-the-fact S05-side95 side check, which is unscored.
- CSV timestamps are interpreted as UTC according to prior data checks. New York/London conversions are done by date, without fixing EST year-round. Missing-quote days cannot always be distinguished from actual market closures. Stock discontinuities use a consecutive-business-day convention.
- The test uses OHLC only, without measured historical spreads or order-book data. Base costs are fixed basis-point assumptions, and all cost levels use the same trades. Funding fees, stock-borrow fees, overnight interest, financing, market impact and volume limits are excluded.
- Fixed notional returns are added trade by trade without compounding. Losses may exceed the order notional; this is not a margin or financing-account simulation. When SL and TP are both touched within a minute, their ordering follows a convention rather than tick evidence.
- When an open beyond TP coincides with an opening exit, the ruling retains the existing end-of-minute timestamp and exit_at_open=False representation. This must not be presented as the actual tick execution time.
### Changes after the initial run

- Erratum 1: E1 stopped incorrectly resetting stocks over ordinary long holidays after 72 hours; stocks now require at least 3 consecutive business days without an eligible day, while other markets retain >72 hours. E2 requires daily BTC/ETH coverage ≥1368 minutes. E3 aligns random traders' last-minute-close endpoints with real trades. E4 marks S13 alternative A as ineffective.
- Erratum 2, E5: the stock daily threshold changed from 390 to ≥371. Intraday buckets and opening ranges remain strict; flagged bad days, half days and fixed split requirements were not relaxed.
- C1: valid S13 M5 eligibility is not refreshed by another same-direction signal. C2: splits use fixed dates only. C3: administrative boundaries cancel old pending orders. C4: an ordinary minute touching both levels takes SL first. C5: confirmed protection updates still execute when the first minute is absent. C6: eligibility is consumed only on an actual fill. Equivalent misreadings in independent reconciliation were handled at the same time.
- E6: random trades cannot cross splits that were not made continuous or administrative gaps. E7: validation evidence must match the hashes of all current engine code before execution is allowed.
- The fourth round retained two changes: the final bar also consumes a reset, and a timely SL update precedes opening protection. The fifth round withdrew full-minute protection taking priority over a voluntary open exit: that minute's later high/low cannot override an exit already executed at the open.
- Ruling 1 keeps the S05 main-test definition unchanged and adds a single unscored 95% bucket side check. Rulings 2/3 prioritize protection on opening exits, price gap-through SL at the open, and retain existing TP price/time conventions, including voluntary, timed and recovery administrative exits. The S17 daily first-recovery day, old batch routing and residual time-window state were repaired as specifically identified.
### Reviews and research conventions

- Review A matched all 75 checks and requested no strategy changes. Its item 13 used 8 synthetic-price cases showing opening TP followed by later SL on recovery administrative exits; ruling 3 expanded the scope and time representation accordingly. The earlier historical count of 12 was not individually recounted in that review; this run counts actual executions row by row.
- Review B matched all 99 checks. It identified 6 same-name rebindings at the engine tail, now expanded into explicit routing. Low trade counts in S04/S05 were not treated as code errors. S05's low count reflects both restrictive rules and strict bucket filtering; the main test was not changed for that reason.
- Review C matched 84 of 85 checks. One S17 daily recovery reset was a bar late. M01, a truncated old batch entry point, and M02, time-window attributes contaminating subsequent random sampling, were also specifically addressed.
- Our decisions, counted as decisions.csv rows: 173 (v2) + 28 (v2b) = 201. Shared items are expanded once per strategy; sentences are not split into extra decisions.
- Rows below 100 trades are reference only: S01-main-TSLA-D1(18); S01-altA-TSLA-D1(19); S01-altB-TSLA-D1(33); S01-gen-XAU-D1(52); S01-gen-NAS-D1(12); S01-gen-BTC-D1(25); S01-gen-EURUSD-D1(38); S04-main-NVDA-M5(13); S04-altA-NVDA-M1(52); S04-altB-NVDA-M15(1); S04-altC-NVDA-M5(13); S04-altD-NVDA-M5(25); S04-altE-TSLA-M5(9); S04-gen-XAU-M5(37); S04-gen-NAS-M5(11); S04-gen-BTC-M5(20); S04-gen-EURUSD-M5(35); S05-main-AUDJPY-H4(5); S05-altB-AUDJPY-H4(5); S05-altC-AUDJPY-H4(5); S05-gen-XAU-H4(1); S05-gen-NAS-H4(2); S05-gen-BTC-H4(30); S05-gen-EURUSD-H4(30); S10-altB-NAS-D1_H1_M5(0); S11-altD-XAU-H4_M5(0); S17-d55-BTC(13). Rows with trades and losses remain Dead under the frozen rules; a small sample does not exempt them from that label.
- Main-test proxy/synthetic rows: S02-main-EURGBP-H1; S02-main-EURGBP-H3; S02-main-GBPJPY-H1; S04-main-NVDA-M5; S05-main-AUDJPY-H4; S06-main-ETH-M15; S06-main-BTC-M15; S08-main-NAS-M1; S10-main-NAS-D1_H1_M5; S11-main-BTC-H4_M5; S14-main-NAS-M5_M1; S16A-main-NAS; S16A-main-XAUUSD; S16B-main-NAS; S16B-main-XAUUSD; S17-main-BTC. ETH/BTC replacing DOGE/LTC, CFDs replacing futures, and synthetic AUDJPY are not the authors' original quotes.
- S13 tests only the breakout among the three models; alternative A is still ineffective. S12's point-identity ambiguity when a candle is both a high and low fractal was not changed. Restrictions in the old direct-reversal Intent entry point were not expanded; strategies submit new entries only when flat.
- In a few S08 cases, floating-point values produce tiny initial risk and extremely large author-risk quantity Q. No rounding or position cap was added; this is not treated as a financeable contract. S08/S10/S16 author-risk simulations are reported separately and do not affect fixed-notional labels.
- For S15, the subtitle reads 1,38, the screen shows 1308, and 773+533=1306; the remaining 2 trades are unexplained. The negative sign on Biggest Winner is preserved. S12's title figure of 86% is not treated as spoken performance data. S13/S14 account screenshots and S16 withdrawals are not treated as backtests of these rules.
- Random traders' directions, exact calendar holding durations, 1000 repetitions and seed 20261124 are fixed. No valid endpoint pool yields NA. Main-test pooling pairs the kth random run across rows. Shared seeds and overlapping trades create correlation; this is not a portfolio or independent-market experiment.
- Alternatives, curiosity tests and side checks do not enter overall strategy labels. S16 A/B main tests are combined under the frozen mapping, with separate supplementary figures. Zero-cost/double-cost levels do not select new signals.
- The old batch briefly filled the disk around local November 24 at 22:22; individual old files might have been affected. This run's complete rerun and trade-level comparisons are authoritative. Possible damage is not established damage.
- Process deviation: before results, the S11 alternative-B independent-reconciliation helper branch failed ruling-priority checks in 6 of 8 cases, while the execution core was already fixed. To preserve the execution freeze, the helper was synchronized only after all results. All 8 cases then passed; re-enumerating the four S10/S11 main tests found no trade changes. The helper does not calculate scored results.
- Counters separately track all opening-exit checks, overlaps between opening exits and already-triggered protection, and opening TP followed by later SL. The original reason_only means unchanged price with changed reason, but time/open flags may also change. Supplementary strict_final_classification and final-comparison reason-only classifications exclude accompanying field changes; the original counter does not capture that narrower category.
- Main-test self-checks share prepared OHLC, daily filters and split-adjusted inputs; they cannot establish that the raw prices are correct. Alternatives/generalization rows did not each repeat all five full-history independent audits used for the main tests.
- All outputs retain trade-level records for all cost levels, full random distributions, frozen hashes, counters and lossless-compression SHA verification. Old results were not used to fill this run's numbers.
- Ruling 4: FINAL-NEW-01 remains unfixed; the side check uses the current engine and is unscored. The real sample had 4 gaps longer than 72 hours, each with a complete 240-minute first eligible H4 bucket. There were 0 first eligible recovery buckets of 228–239 minutes, 0 known late-reset exposures, and 0 related entries within the following 50 nominal H4 buckets. Event times and window definitions are recorded in the side-check known-deviation statistics artifact.
- At base costs, the side check has 50 trades, a 20% net win rate, mean net return of -45.466202693974054bp, random percentile 5, and reference row label Dead. It is excluded from the 14 strategy labels. Trade counts inside the statistical window are not causal attribution.
- The original A-batch count of 12 refers to row events: 6 in S16A euro, 3 in S16B euro, and 1 each in gold main/stop/wick. The gold rows share the same entry/exit event, leaving 10 distinct instrument/entry/exit events. In 9 row events only TP remained unchanged; the 3 gold rows changed price.
- The three S11-altB rows were initially held as unexplained. Replaying the complete pre-ruling engine attributed them to ruling 2's first section, protection priority on timed exits. There were 42 trade changes: 13 price changes and 29 reason-only changes. All original cost levels and 1000 random runs reproduced exactly. These rows were not included in the original A-batch count of 12.
- Independent enumeration also found zero trades for S10-altB, but the full-history exclusive-filter funnel remains unexplained: abnormal result, cause not found. Conditions were not changed in response. S11-altD gold's zero count was traced to no complete 240-minute New York 17–21 window.
- The complete 156-row comparison found 150 identical rows, 6 changed by rulings, and 0 unexplained rows. In this sample, all cost-level trade records and summaries for S17-d55 were identical; the recovery-reset fix was not triggered in real data.

The initial independent review hid results. A later reviewer encountered hardcoded results in reporting code, so that later review was not fully blind. The final wording edits made for voice recording were not sent back to a second model; they changed phrasing, not figures.

## Reversing the recorded trades

This is post-hoc arithmetic, outside the locked scoring rules. Entry and exit times and recorded prices are unchanged, directions are reversed, and the same costs are paid. Random opponents are reversed too, using the stored random samples. No reversed result receives a verdict label. This does not rerun reversed entry, stop, target or trailing rules; administrative exits remain recorded cleanup conventions.

For fixed times and prices, reversed net = negative original gross minus original cost. Costs do not reverse. A different reverse-rule execution could have different trades and prices; the stored ledger cannot determine that.

Across 24 main tests, 18 remain negative and 6 become positive. None of those positive main tests exceeds the stored random opponents’ 95 percentile after both sides are reversed. 2 of the 6 positive main tests have fewer than twenty trades: S01-main-TSLA-D1 (18); S04-main-NVDA-M5 (13).

| Test | Trades | Original net USD | Cost USD | Reversed net USD | Reversed net win % | Original random percentile | Both sides reversed percentile |
|---|---:|---:|---:|---:|---:|---:|---:|
| S01-main-TSLA-D1 | 18 | -1912.54 | 1.80 | 1908.94 | 50.000000 | 10.4 | 89.6 |
| S02-main-EURGBP-H1 | 1594 | -300.27 | 318.80 | -337.33 | 63.488080 | 53.1 | 46.9 |
| S02-main-EURGBP-H3 | 410 | -254.67 | 82.00 | 90.67 | 60.975610 | 16.8 | 83.2 |
| S02-main-GBPJPY-H1 | 1464 | -36.44 | 292.80 | -549.16 | 60.928962 | 79.2 | 20.8 |
| S04-main-NVDA-M5 | 13 | -490.80 | 1.30 | 488.20 | 38.461538 | 33.5 | 66.5 |
| S05-main-AUDJPY-H4 | 5 | 2.29 | 1.00 | -4.29 | 80.000000 | 49.0 | 51.0 |
| S06-main-ETH-M15 | 1981 | 1276.37 | 1584.80 | -4445.97 | 61.988894 | 99.6 | 0.4 |
| S06-main-BTC-M15 | 3848 | 202.38 | 3078.40 | -6359.18 | 63.747401 | 98.7 | 1.3 |
| S08-main-NAS-M1 | 1737 | -55.49 | 173.70 | -291.91 | 55.497985 | 99.1 | 0.9 |
| S10-main-NAS-D1_H1_M5 | 221 | -125.93 | 22.10 | 81.73 | 71.945701 | 9.5 | 90.5 |
| S11-main-BTC-H4_M5 | 2635 | -815.26 | 2108.00 | -3400.74 | 63.301708 | 78.1 | 21.9 |
| S11-main-EURUSD-H4_M5 | 4977 | -543.78 | 497.70 | -451.62 | 65.923247 | 43.0 | 57.0 |
| S11-main-XAU-H4_M5 | 5439 | 241.31 | 1087.80 | -2416.91 | 63.963964 | 99.6 | 0.4 |
| S12-main-ETH-M15 | 407 | -607.37 | 325.60 | -43.83 | 62.407862 | 31.7 | 68.3 |
| S13-main-TSLA-M15_M5_M1 | 1459 | -312.77 | 145.90 | 20.97 | 66.346813 | 25.1 | 74.9 |
| S13-main-NVDA-M15_M5_M1 | 1431 | -520.78 | 143.10 | 234.58 | 68.413697 | 5.8 | 94.2 |
| S13-main-QQQ-M15_M5_M1 | 1312 | -74.64 | 131.20 | -187.76 | 65.091463 | 71.6 | 28.4 |
| S14-main-NAS-M5_M1 | 1533 | -211.72 | 153.30 | -94.88 | 66.992825 | 28.6 | 71.4 |
| S15-main-SPY-M5_M1 | 1297 | -132.12 | 129.70 | -127.28 | 65.381650 | 47.4 | 52.6 |
| S16A-main-NAS | 1074 | -123.65 | 107.40 | -91.15 | 56.890130 | 44.1 | 55.9 |
| S16A-main-XAUUSD | 2760 | -535.10 | 552.00 | -568.90 | 51.123188 | 52.4 | 47.6 |
| S16B-main-NAS | 575 | -84.39 | 57.50 | -30.61 | 74.260870 | 27.0 | 73.0 |
| S16B-main-XAUUSD | 1785 | -350.31 | 357.00 | -363.69 | 58.375350 | 56.0 | 44.0 |
| S17-main-BTC | 614 | 3728.61 | 491.20 | -4711.01 | 64.983713 | 100.0 | 0.0 |

Outside the main tests, the following 3 rows have positive reversed net and exceed that random-percentile threshold. They are disclosed here without rescoring. The S04 rows have very small samples.

| Test | Trades | Original net USD | Cost USD | Reversed net USD | Reversed net win % | Original random percentile | Both sides reversed percentile |
|---|---:|---:|---:|---:|---:|---:|---:|
| S02-gen-NAS-H3 | 149 | -496.71 | 14.90 | 466.91 | 65.771812 | 3.5 | 96.5 |
| S04-altB-NVDA-M15 | 1 | -51190.90 | 0.10 | 51190.70 | 100.000000 | 3.3 | 96.7 |
| S04-altE-TSLA-M5 | 9 | -5510.99 | 0.90 | 5509.19 | 55.555556 | 1.7 | 98.3 |

The percentiles are exact counts for the stored random samples, not exact population rankings. In these data there were no ties, so both-sides-reversed percentile equals the complement of the original percentile. Zero-trade rows do not provide a valid reversal test.

## Decisions we supplied

201 decision rows: 173 from the earlier specification batch and 28 from the added batch. Shared decisions are expanded per strategy, not split by sentence. Every one is ours, not the creators’. They were recorded before each strategy was coded; another implementation can reasonably differ.

| Strategy | Our decision rows |
|---|---:|
| S15 | 15 |
| S12 | 12 |
| S08 | 15 |
| S11 | 14 |
| S04 | 17 |
| S01 | 14 |
| S02 | 13 |
| S10 | 16 |
| S13 | 14 |
| S14 | 15 |
| S16 | 14 |
| S05 | 15 |
| S17 | 14 |
| S06 | 13 |
