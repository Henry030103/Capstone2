# Stage 6 results — implemented and verified locally; two manual checks open

Stage 6 is installed on the Windows project and verified locally on 17 November 2026 (see below). `python -m src.verify_stage6` loads the real saved classifier and monitoring data for all supported stocks, checks explanation reconstruction, records the exact background provenance and verifies protected data/model files before and after. It saves only new Stage 6 reports and does not compute research performance metrics. If a stock is unavailable or a checksum differs, record the failure instead of marking it passed.

Full regression suite re-run on 17 November 2026 before the documentation cleanup and Git backup: **442 passed**, with upstream market-calendar deprecation warnings only.

Remaining verification (both still manual and open):
- Live intraday fragment behaviour with explanations installed.
- Historical/unavailable explanation messages, if not yet checked manually.

Completed local checks are recorded below.

The protected-file report covers data and models, not all source files. Concurrent auto-refresh or a second app process can legitimately change monitoring/intraday files during verification; stop the app first and inspect any differences rather than masking them.

No Stage 6 completion is claimed solely from the earlier Stage 5 passing tests.

## Local verification — 17 November 2026

- Dependency check: passed; no broken requirements.
- Explanation and intraday dashboard tests: 35 passed.
- One upstream market-calendar deprecation warning.
- Saved-model explanation verification: passed for AAPL, MSFT,
  AMZN, GOOGL and NVDA.
- All 216 protected data/model files remained unchanged.
- AAPL explanation panel visually checked in the running dashboard.
- Other-stock and narrow-window visual checks: passed.