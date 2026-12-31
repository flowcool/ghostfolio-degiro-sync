## MODIFIED Requirements

### Requirement: Rolling mode

Rolling SHALL read the 90 days that end today in Europe/Zurich, including events before the first run, and propose only activities missing in Ghostfolio. After a long outage, an explicit earlier catch-up SHALL cover the recorded gap; an uncovered gap SHALL stop the run. Positions and the DEGIRO statement MUST agree. Older history and cost basis stay unverified.

#### Scenario: Read-only run

- **WHEN** `docker compose up` runs with `DRY_RUN=1`
- **THEN** logs show `Sync DRY_RUN: <n> proposed activities, 0 accepted` and `Rolling 90-day contract verified; historical completeness and basis remain unverified`.

Proof: retained real DRY_RUN through `--sync`, not Compose, 2026-10-10 (log wording before commit c795f24): 2 proposed, 0 accepted, Ghostfolio unchanged, coverage not advanced. Offline: `.venv/bin/python -m pytest -q tests/test_rolling.py` reports passed, including first-run and catch-up tests.

The comparison with DEGIRO MUST use Ghostfolio quantities adjusted under the Stock splits requirement.

#### Scenario: Rolling coverage and holdings

- **WHEN** `.venv/bin/python -m pytest -q tests/test_rolling.py tests/test_stock_splits.py` runs the first-run, catch-up and split cases
- **THEN** uncovered gaps still stop the run. With valid coverage, the run requires exact holdings equality after split adjustment.

### Requirement: Supported accounting

The connector SHALL produce BUY/SELL; gross DIVIDEND with its one matching tax as fee; FEE for an exchange connection charge; INTEREST of zero for EUR Flatex interest; separate INTEREST for positive EUR fund compensation. Brokerage and currency conversion cost SHALL go into the execution fee. Currency exchange, withdrawals, cash sweeps and execution cash rows SHALL create no activity. Announced dividends SHALL be ignored. Instruments MUST remain STOCK with contract size 1.

BUY/SELL and paid dividends SHALL support compatible currencies and quote units under Currency evidence and units. This currency extension SHALL NOT change the EUR standalone-fee or cash-yield conventions, tax pairing, stable identities or unknown-category guards. New currencies SHALL NOT activate new instrument classes or income categories.

#### Scenario: Supported events

- **WHEN** `.venv/bin/python -m pytest -q tests/test_degiro_trades.py tests/test_degiro_dividends.py tests/test_degiro_fees.py tests/test_degiro_cash_yield.py` runs existing and additional verified currency cases
- **THEN** amounts, units and identities are preserved, with no duplicate fees, inferred tax or unqualified income policy.

Baseline: the same test files and `docs/source-contract.md` cover the current event classes. Only the fixed trade/dividend currency restriction changes.

Every normal execution MUST include a valid `feeInBaseCurrency` field. This restores the requirement from `594a699`. The connector SHALL report a missing field through the execution field diagnostic.

#### Scenario: Normal trade without a brokerage field

- **WHEN** `.venv/bin/python -m pytest -q tests/test_api_format.py -k normal_execution_requires_brokerage` runs a normal trade without `feeInBaseCurrency`
- **THEN** the run stops before any financial write and the field diagnostic reports `feeInBaseCurrency/missing`.

### Requirement: Selected-account refusal

Unknown, unsupported or ambiguous evidence relevant to the selected operation MUST stop all writes for the selected account. Relevance SHALL include candidate construction, position quantities, manual matching, broker ownership, protected history and pending-result recovery. A date before the selected source interval alone SHALL NOT make evidence irrelevant. This includes manual-match date ranges that overlap that interval.

Structurally valid historical activities SHALL remain in complete read evidence. Unavailable monetary units SHALL NOT block only when the connector proves those units do not affect any required control. Such history SHALL remain unverified. Position controls SHALL still require exact quantities and security identity. Broker-owned activities SHALL retain exact identity and financial checks. The connector SHALL NOT suppress, rewrite, delete or silently certify a historical row to pass admission.

A tax without exactly one matching dividend, wrong units used in an operation or changed ownership MUST block the account. Malformed, masked, duplicated, inactive or future selected-account context SHALL retain its existing refusal rules. Old fund history and corporate actions SHALL remain unsupported when relevant, except for stock splits that meet the Stock splits requirement in rolling mode.

A golden snapshot MAY contain incomplete or unsupported activities belonging to other accounts. The connector SHALL preserve those rows for evidence and SHALL NOT let them block the selected account.

#### Scenario: Unsupported selected-account evidence

- **WHEN** `.venv/bin/python -m pytest -q tests/test_degiro_sync.py tests/test_rolling.py tests/test_foundation_acceptance.py` runs relevant unknown units, ambiguous dividend tax, changed ownership, masked context and pending recovery
- **THEN** synchronization refuses before financial writes and preserves the existing uncertainty fences.

#### Scenario: Historical currencies without a special-case exception

- **WHEN** `.venv/bin/python -m pytest -q tests/test_foundation_acceptance.py tests/test_rolling.py` runs old unowned dividends and holdings in several currencies, unknown historical monetary units and rows near the manual-match boundary
- **THEN** valid compatible currencies are admitted, irrelevant unavailable monetary evidence remains explicitly unverified, relevant unavailable evidence blocks, and no activity is dropped or changed.

#### Scenario: Unrelated golden history

- **WHEN** `.venv/bin/python -m pytest -q tests/test_degiro_sync.py` runs unsupported rows on another account with valid selected-account evidence
- **THEN** those rows remain in the readback evidence and the selected account continues through reconciliation.

Baseline changed: `tests/test_foundation_acceptance.py` currently preserves unsupported inherited holding units but not inherited dividend units. `tests/test_degiro_sync.py` and `tests/test_rolling.py` own selected-account and complete-context refusal.

For synchronization failures, the connector SHALL continue to show messages in `API_FORMAT_ERRORS`, `PROSPECTIVE_FAILURES` and `ROLLING_FAILURES`. For other messages, the connector SHALL show the text if the exception is a `RuntimeError`, the last traceback frame is in the `ghostfolio_degiro_sync` package and that frame's code constants contain the exact exception text. Otherwise use the generic sync message. Keep the existing field diagnostic.

#### Scenario: Static and dynamic failure reasons

- **WHEN** `.venv/bin/python -m pytest -q tests/test_failure_diagnostics.py -k sync_failure_message` exercises a literal package `RuntimeError`, a dynamic package message, a foreign frame and a different exception type
- **THEN** the log shows the literal message from the package `RuntimeError`. The other cases show the generic sync failure message without the exception text.

## ADDED Requirements

### Requirement: Stock splits

In rolling mode, the connector SHALL exclude proven DEGIRO split rows from both execution format checks. It SHALL remove those rows before execution cash matching, import preparation and the DRY_RUN reconciliation report. It SHALL check the statement against the raw cash rows. Prospective and full-history modes SHALL continue to refuse split rows.

A pair MUST have exactly one sell and one buy at the same instant for the same `productId`. Both MUST have `transactionTypeId` 101, zero fees and no `feeInBaseCurrency` key. The quantities MUST differ in magnitude. With the correct sign for the side, the quantity times price MUST match the trade total within the existing execution tolerance of one quantum of the security currency. The two security totals MUST be exactly equal and opposite. The two base totals MUST also be exactly equal and opposite. All totals MUST be nonzero.

The pair MUST have exactly two `TRANSACTION` cash rows with the `Ajustement fractionnement` description and no order ID. Each row MUST match a different leg by quantity, price, currency, ISIN and signed amount. The connector SHALL accept U+202F thousands separators. Cash and transaction timestamps MAY differ. A complete transaction pair with neither cash row MAY pass this proof only in the first seven days of the source window, starting on its first day in Europe/Zurich. Exact holdings equality remains required. An incomplete pair, a single cash row, extra split rows or ambiguous evidence MUST stop the run with `Unproved DEGIRO stock split`. Splits with cash paid for fractional shares or with a changed ISIN MUST stop the run. Use the same proof for either ratio direction.

After reading the Ghostfolio activities in rolling mode, the connector SHALL read splits for a symbol if its raw Ghostfolio quantity differs from the DEGIRO holding or the source window contains a normal execution for that symbol. It SHALL skip the read if neither condition holds. A split leg does not count as a normal execution. These rules also apply when the split pair is outside the window. The only new approved requests are GET `/api/v1/asset-profiles/YAHOO/<symbol>` and GET `/api/v1/asset/YAHOO/<symbol>`. Use the second route only if the first returns HTTP 403. HTTP 404 or a valid profile without a `splits` key means no splits. Other failures and a present but malformed `splits` value MUST stop the run. The connector SHALL NOT write or delete splits.

For each registered split, multiply the quantity of each BUY or SELL strictly before its UTC day by the exact numerator divided by the denominator. The adjusted Ghostfolio quantity, including pending trades, MUST equal the DEGIRO holding. The existing controls against negative quantities MUST also use adjusted quantities, during activity indexing, reconciliation and recording of accepted trades. The connector SHALL keep stored activities, identities and imported values.

If quantities still differ for a symbol with a proven pair in the window, the connector MUST stop before financial writes. It SHALL log `Register the stock split or correct its ratio on the Ghostfolio asset profile, then run again`. If no proven pair exists for a mismatched symbol, retain `Rolling broker holdings do not reconcile`. Raw quantities that already agree MAY pass without a registered split.

Open question. DEGIRO has not been observed reporting a reverse split.

#### Scenario: Registered forward split

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k registered_forward_split` runs a proven pair with cash rows one day earlier and the correct registered split
- **THEN** the holdings agree, neither split leg becomes an activity, and existing activity values and identities are preserved.

#### Scenario: Rounded split price

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k rounded_split_price` runs synthetic 3-for-2 pairs with a price-times-quantity difference of one currency quantum and a difference above that limit
- **THEN** only the pair within the tolerance passes the source proof. The security totals and the base totals must still match exactly with opposite signs.

#### Scenario: Dry-run report after a split

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k dry_run_split_report` runs a proven pair against history already corrected by hand, with both raw and parsed source evidence
- **THEN** the report omits the split rows, reports the other existing evidence and does not show `Source normalization unavailable`. The run makes no financial writes.

#### Scenario: Missing split registration

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k missing_split_registration` runs a proven pair with unequal holdings and an empty splits list, a valid profile without the key or HTTP 404
- **THEN** the run stops before financial writes and logs the registration instruction.

#### Scenario: Wrong split ratio

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k wrong_split_ratio` runs a proven pair with a ratio that leaves holdings unequal
- **THEN** the run stops before financial writes and logs the same instruction.

#### Scenario: Incomplete or ambiguous pair

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k unproved_split_pair` runs cases missing one transaction or one cash row, cases with extra or ambiguous rows, cases with a changed ISIN, and cases with fractional cash
- **THEN** each case stops before financial writes and logs the fixed split refusal.

#### Scenario: Pair older than the window

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k pair_older_than_window` runs unequal raw holdings after both source legs have left the window
- **THEN** the connector reads the profile and passes when its splits explain the difference. If the quantities still differ, it stops with `Rolling broker holdings do not reconcile`.

#### Scenario: Start of the source window

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k split_window_edge` runs a complete pair on day seven and day eight without its cash rows, and a pair with one cash row on day seven
- **THEN** only the complete pair with neither cash row on day seven passes the source proof. It can proceed only if the final holdings check passes.

#### Scenario: Sale after a split

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k sale_after_split` runs post-split sales that fit the adjusted quantity. One sale exceeds the raw quantity, first pending and then already stored. Another sells exactly half of the 2-for-1 adjusted holding. For example, 48 shares become 96, and the pending sale of 48 leaves the DEGIRO holding equal to the raw Ghostfolio quantity of 48.
- **THEN** the normal execution triggers the split read even when the raw quantities are equal. The negative holding controls use the adjusted amount. The connector accepts the original sale quantity and does not propose it again.

#### Scenario: Equal raw quantities

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k equal_raw_quantities` runs a proven pair against history already corrected by hand, with no normal execution for that symbol in the window
- **THEN** the run continues without either profile request and does not import the split rows.

#### Scenario: Reverse ratio

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k reverse_split_ratio` runs a synthetic pair with fewer shares on the buy side and a matching registered ratio
- **THEN** the pair is removed and the adjusted quantity agrees exactly with DEGIRO.

#### Scenario: Profile fallback

- **WHEN** `.venv/bin/python -m pytest -q tests/test_stock_splits.py -k split_profile_transport` exercises HTTP 403 followed by a valid legacy response, HTTP 404, a valid profile without `splits`, other failures, malformed splits and disallowed requests
- **THEN** only the primary HTTP 403 triggers the fallback. HTTP 404 and the valid profile without `splits` yield no splits. Other failures and a present but malformed `splits` value stop before financial writes. The transport refuses requests outside the approved routes and methods.
