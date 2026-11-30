# Test coverage and missing inputs

The package was tested with Python 3.11.9, numpy 2.4.6, pandas 3.0.3 and pyarrow 24.0.0. `python examples/run_tests.py` reported **28 pass, 0 fail, 7 unavailable** and returned exit 2 by design. The seven unavailable checks need historical data or old fixtures that are not distributed with this package. Compilation returned exit 0; synthetic generation produced 17280 minute bars and returned exit 0; all 14 strategies passed the smoke test (exit 0). `python -m reporting.summarize` reported 11 Dead and 3 Half-alive (S05, S06, S17), exit 0.

Run `python examples/run_tests.py` for the unchanged original self-contained suites. It reports omitted checks, returns nonzero if anything fails or is unavailable, and does not manufacture evidence for omitted tests. The seven basic acceptance checks other than 6_resample_dst generate their own prices. That remaining check reads the historical XAU source/cache and inspects the 2024, 2025 and 2026 spring/autumn windows; the small smoke dataset cannot meet it.

Round-3 tests C1, C4, C5, C6 and E6 require these missing archived inputs: E05_input.csv, E01_input.csv, E01b_input.csv, E04_input.csv, E04b_input.csv, E06_input.csv and E03_input.csv. The source package contains no copies; they were not reconstructed or read from another directory. Their relocated location is tests/review_fixtures/. C2, C3 and E5 are self-contained. E7 requires a complete fresh acceptance receipt and is also unavailable while these inputs are absent.

The old-routing before-fix branch points to tests/legacy_inputs/batch_c_run.py, which is not distributed. The current-routing regression uses the included run.py. The pre-fix files are unnecessary for the default regression branches. The original run.py tests mode still expects the full original acceptance gate and cannot complete without the missing inputs.

Historical report/finalize helpers also need archived result ledgers, specifications and prior review evidence deliberately omitted from this public summary package. Their paths now stay within the package; those modes are not advertised as standalone commands. Do not create empty evidence files to bypass the original gate. The supported summary command calls the original scoreboard function directly.

One registered S05 partial-recovery diagnostic is expected to expose a known limitation in the unscored side check. The main-strategy scoring logic was left unchanged. The packaged test runner reports that known diagnostic separately; it never turns a diagnostic failure into a passing regression check.
