# Tasks

The requirements and scenarios below are in `specs/degiro-synchronization/spec.md` in this change.

## 1. Restore the required brokerage field

- [x] Restore strict execution fee checks and the prior exact transaction comparisons. Keep the aggregate diagnostic for missing fields. Correct the source contract.
  - Requirement and scenarios — Supported accounting / Normal trade without a brokerage field, Supported events.
  - Files — `ghostfolio_degiro_sync/accounting.py`, `ghostfolio_degiro_sync/sync.py`, `docs/source-contract.md`, `tests/test_api_format.py`, `tests/test_degiro_fees.py`, `tests/test_degiro_sync.py`, `tests/test_degiro_trades.py`, `tests/test_prospective.py`.
  - Check — `.venv/bin/python -m pytest -q tests/test_api_format.py tests/test_degiro_fees.py tests/test_degiro_sync.py tests/test_degiro_trades.py tests/test_prospective.py`

## 2. Show fixed sync failure reasons

- [x] Keep the existing message lists and their tests. Apply the package and traceback checks to messages outside those lists. Use the generic message if those checks fail.
  - Requirement and scenario — Selected-account refusal / Static and dynamic failure reasons.
  - Files — `ghostfolio_degiro_sync/app.py`, `tests/test_failure_diagnostics.py`.
  - Check — `.venv/bin/python -m pytest -q tests/test_failure_diagnostics.py tests/test_api_format.py tests/test_rolling.py`

## 3. Prove the source split before import

- [x] Keep checks on the raw statement. Use the existing price-times-quantity tolerance and the seven-day exception. In rolling mode, exclude proven rows from both format checks, import preparation and the DRY_RUN reconciliation report. Keep split refusal in prospective and full-history modes.
  - Requirements and scenarios — Stock splits / Incomplete or ambiguous pair, Rounded split price, Start of the source window, Equal raw quantities, Dry-run report after a split. Selected-account refusal / Unsupported selected-account evidence.
  - Files — `ghostfolio_degiro_sync/accounting.py`, `ghostfolio_degiro_sync/degiro.py`, `ghostfolio_degiro_sync/sync.py`, `ghostfolio_degiro_sync/diagnostics.py`, `tests/test_stock_splits.py`.
  - Check — `.venv/bin/python -m pytest -q tests/test_rolling.py tests/test_stock_splits.py -k 'not test_stock_splits or unproved_split_pair or rounded_split_price or split_window_edge or equal_raw_quantities or dry_run_split_report'`

## 4. Check holdings with registered splits

- [x] Read the approved profile routes for raw mismatches or normal executions. Treat a valid profile without `splits` as no splits. Refuse a present but malformed value. Apply exact ratios to holdings and all negative holding controls. Use the fixed instruction when a proven pair still leaves a mismatch. Verify post-split sales, including equal raw quantities, and a later read without source split rows.
  - Requirements and scenarios — Rolling mode / Rolling coverage and holdings. Stock splits / Registered forward split, Missing split registration, Wrong split ratio, Pair older than the window, Sale after a split, Reverse ratio, Profile fallback.
  - Files — `ghostfolio_degiro_sync/ghostfolio.py`, `ghostfolio_degiro_sync/accounting.py`, `ghostfolio_degiro_sync/sync.py`, `ghostfolio_degiro_sync/models.py`, `tests/test_stock_splits.py`.
  - Check — `.venv/bin/python -m pytest -q tests/test_stock_splits.py tests/test_rolling.py`
