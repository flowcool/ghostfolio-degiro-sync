# Observed DEGIRO contract

This documents the supported adapter contract, backed by pinned connector source
and synthetic regressions. The private API can change without notice.
`ghostfolio_degiro_sync/cash-rules.yaml` owns classifications; unexpected or ambiguous data blocks writes.

## Authentication and raw data

Each execution obtains broker username/password/TOTP from the configured vault.
The bounded broker session retains canonical connector headers and approved exact
origins, refuses redirects and exposes fixed diagnostics instead of raw responses.

The raw `cashMovements` fields observed include `id`, `type`, `description`,
`currency`, `change`, `date`, `valueDate`, `balance`, optional `productId`,
`orderId` and `exchangeRate`. Modeled cash responses would omit the extra fields.
Cash IDs are stable across wide/split reads. The `balance` field changes with
the requested date window; ignore only that field for overlap equality and never
use it as the current balance. All financial event fields must still agree.

## History and statement comparison

Window overlap compares stable IDs and exact financial fields, excluding only
derived cash `balance`. Cash statements use local offset timestamps and minute
precision, and UTF-8 decoding is validated. Order history is diagnostic and cannot
establish execution completeness. Cash-sweep annotations without amounts remain
distinct from cash-only signed sweep transfers. Private account history is not
community compatibility evidence or a proof of global broker retention limits.

The prospective checks permit a difference of at most0.01 only for uniquely associated
STOCK execution cash in a supported cent-valued currency, with contract size1.
Declared execution total, API cash and CSV amounts must remain within0.01 of each
other and of signed unrounded quantity times price; API/CSV amounts must be
cent-valued, while the declared execution total may retain subcent precision.
All identities, dates, descriptions, currencies, references and row multiplicities
remain exact. Other categories and ambiguous associations retain strict refusal;
this approval does not authorize arbitrary financial discrepancies.

See [history reach and request limits](degiro-history-limits.md) for the
distinction between observed historical access, unpublished broker limits and
repository policies.

## Extended historical read-only characterization

The exact cash-overview `data: {}` envelope is accepted as an empty collection;
other missing/malformed shapes fail. Empty historical windows do not establish
account inception or unlimited retention. Legacy `CASH_FUND_NAV_CHANGE` records
may share ID0 and differ across windows; the overlap guard refuses distinct rows
with the same identity. Never invent IDs, ignore financial changes or apply the
execution-cent tolerance to unstable fund records. Full-history completeness and
basis remain unverified until independently proved for the actual account.

## Cash taxonomy and dividend association

Observed types: `CASH_TRANSACTION`, `FLATEX_CASH_SWEEP`, `TRANSACTION`,
`COMPENSATION_BOOKING`. `CASH_TRANSACTION` contains paid dividends, withholding,
brokerage, FX, funding, annual exchange fees and interest. Its type alone is
insufficient. The observed exact French labels and restricted patterns live in
`ghostfolio_degiro_sync/cash-rules.yaml`; language changes need deliberate rules review.

Ten paid dividend rows and ten withholding rows form unique one-to-one groups on
product ID, currency and exact `date` and `valueDate`. Dividend changes are positive
and tax changes negative. There is no explicit shared payment-reference field;
matching requires exact grouping, a unique association and statement evidence.
Multiple same-product/date candidates remain separate and block ambiguous pairing.
Payment identity is the stable dividend row ID, never a calendar-day key. Upcoming
payments are excluded. No date-proximity matching or unconditional summation is safe.

Under the [adopted cash-yield convention](interest-compensation-policy.md),
characterized zero EUR Flatex interest is retained as zero INTEREST and positive
EUR monetary-fund compensation as separately identified INTEREST. Exact type,
description, cent-valued amount, offset dates and stable ID are required. Unobserved
nonzero interest, zero/negative compensation, unknown fields/relationships or other
currencies block account writes; no gross income or tax is inferred.
Known cash-only FX/funding/sweep rows are not security trades or fee activities.

## Execution, commission and FX

Observed SELL executions have negative quantities; Ghostfolio uses absolute
quantity plus explicit BUY/SELL type. Prices and fractional quantities come from
raw execution data. Product metadata supplies ISIN, security currency and product
type; broker tickers do not establish Yahoo identities.

For the three observed cross-currency executions, `fxRate` and `grossFxRate`
reconstruct base total from security-currency total to one base-currency cent.
`nettFxRate` does not; never use it to apply fees a second time. Base currency is
EUR. Normal executions include `feeInBaseCurrency`. Brokerage and AutoFX fees
are zero or negative, and
`totalFeesInBaseCurrency = feeInBaseCurrency + autoFxFeeInBaseCurrency`.
Each brokerage cash row has a unique matching execution on exact timestamp and
product; its EUR change equals that execution's `feeInBaseCurrency` exactly.
These cash rows must not become separate FEE activities in addition to execution
fees. Unknown signs/rates, refunds, multiple candidate matches or unsupported units
remain fail-closed. Unobserved BUY/unit cases need validation in their owning gate.

Standalone annual exchange fees follow the separately verified
[FEE/MANUAL contract](fee-contract.md). Brokerage and AutoFX are excluded from
those fees; ambiguous commission-to-execution reconciliation blocks the account.

## Stock split rows

The 2026-12-30 observation contained only a stock split pair. It did not show
a change to the format of normal trades.

Synthetic example: Lumen Orchard (`JP0000007310`) has two transactions at the
same instant on day D for the same product. The sell leg has 30 shares at
3 480 JPY. The buy leg has 60 shares at 1 740 JPY. Both have
`transactionTypeId` 101 and zero fees. Both omit the `feeInBaseCurrency` key.
The security totals are +104 400 JPY and −104 400 JPY. The base totals are
also equal and opposite.

On day D−1, two `TRANSACTION` cash rows show the same signed JPY amounts. They
have no `orderId`. Their descriptions are
`Ajustement fractionnement: 30 Lumen Orchard @ 3 480 JPY (JP0000007310)` and
`Ajustement fractionnement: 60 Lumen Orchard @ 1 740 JPY (JP0000007310)`.
The price uses U+202F as the thousands separator.

## Import format diagnostics

The operator distinguishes the supported financial contract from recognized legacy
fund markers and unknown/incompatible response shapes. No broker-provided format
version or calendar cutoff has been proved: a compatible 2019 payload uses the
same checks as one dated 2026. `CASH_FUND_NAV_CHANGE` and `CASH_FUND_TRANSACTION`
produce a legacy monetary-fund format error; missing/nonfinite execution fields
and nonpositive FX rates produce separate incompatible-contract errors. A zero
rate is not automatically evidence that an API response is old.

Errors are fixed strings, preserved through the sanitized broker reader and both
CLI modes. Execution financial and FX failures also log one summary with the
rejected and total row counts, field names and fixed issue counts, and the number
of rejected rows containing each of `transactionTypeId` and `productId`. The
summary includes up to 20 unexpected top-level key names that match
`^[A-Za-z][A-Za-z0-9_]{0,40}$` and contains no row values.
Only the exact cash-overview `data: {}` envelope is an empty cash
collection; other unknown envelopes are never converted to empty history. Known legacy detection stops before merging cash events or any
financial dispatch; preflight still validates the entire account afterward for
compatible shapes. No missing amount, identity, currency or rate is synthesized.
Read-only diagnostics still guarantee logout and retain credential privacy.
Future historical support is separately tracked; these messages do not broaden
import support or authorize a cash/category exception.

## Current cash

`account_info.data.baseCurrency` isEUR. `update` returns three named wrappers:
`portfolio`, `totalPortfolio`, `cashFunds`, each with a `value` list. The named
`totalPortfolio` values include `totalCash`, `degiroCash`, `flatexCash` and
`pendingSettlement`. Observed `totalCash = degiroCash + flatexCash`; `degiroCash`
must be zero under the supported EUR cash contract. The EUR cash-fund value and `FLATEX_EUR` pseudo-position
size both equal `totalCash`: these are cross-checks, not extra amounts to sum.
Adding them would double-count cash. Other currencies are not converted silently.
`cryptoTotalCash` also equals `totalCash` in the observed response and is an
optional cross-check, not a new balance to add. Cash pseudo-positions include
optional `accruedInterest` fields with no `value` key; required cash amount
fields must still be present and numeric.

The adapter records UTC fetch start/end timestamps separately from source
`lastUpdated` values, whose units are not assumed. Only a fresh live snapshot with
consistent wrappers and target currency equal to the broker base currency can
drive a cash update. Historical overview balances cannot. Freshness, missing
fields, conflicting duplicate names and account-currency mismatch remain guards.

The current-cash adapter deliberately accepts only the observed EUR configuration:
zero `degiroCash`, signed `totalCash` equal to `flatexCash`, exact cent units,
zero pending settlement, one agreeing EUR cash fund and `FLATEX_EUR` position.
Other fund currencies and FLATEX positions must be zero. Missing fields never
become zero. A duplicate name/currency/position or conflicting optional alias
blocks. Positive, zero and negative totals use the same evidence checks. A negative
balance authorizes no borrowing transaction. Nonzero DEGIRO-held cash, nonzero
foreign components and pending settlement need separate source evidence before
broadening this policy; no inferred settled-cash subtraction.
An explicitly removed/ambiguous `isAdded` flag or mismatched wrapper name also
blocks; a full update must not treat removed rows as current values.

The client fetch start/end must both fall within the previous five minutes and
be ordered before the aware validation clock. This is a conservative operational
freshness policy, not a documented broker guarantee or proof of source cache age.
Saved snapshots cannot be replayed as fresh by using an old clock in operation.
The diagnostic saved-shape check used its original fetch-time clock explicitly
and is not current-cash acceptance.

`apply_cash_balance` defaults to DRY_RUN and invokes its supplied writer only
after strict successful-import evidence, no uncertainty and complete cash checks.
An invalid flag, ambiguous/failed import, unknown ledger category or stale data
blocks before any writer call. The callback is a functional boundary: the
orchestrator owns target URL validation, complete active-context reconciliation,
fresh target-account currency verification and binding the immutable core writer.
This pure gate adds no Ghostfolio HTTP request and does not activate CLI writes.

## Trade normalization policy

The pure adapter normalizes each execution independently using Decimal arithmetic.
An explicit ISIN-to-Yahoo mapping and independently verified Yahoo quote currency
are required inputs. Broker tickers never supply a fallback. Each comment is
`DEGIRO#<source-account>:TRADE:<execution-id>`; reconciliation also keys by target
account. Equal overlaps are retained once, while changed financial content under
an existing identity blocks the batch. Separate fills retain separate identities.

Only STOCK metadata with contract size 1 and verified monetary units is accepted.
ETF, derivative and transfer cases remain blocked. Currency recognition alone
does not establish instrument support or a cash conversion. Price times signed quantity must reconstruct
the signed total within one security-currency quantum. Both gross FX rates must
reconstruct the base total within one base-currency quantum, with division from
security to base. Same-currency rates must be 1. Brokerage and AutoFX must both
be non-positive, and their sum must equal the total fee exactly. The activity fee
is the negated total base fee multiplied once by `fxRate`; `nettFxRate` is unused.
An explicit major/derived quote relationship then scales price and fee exactly
once into the configured Yahoo quote unit. Quantity and execution identity stay
unchanged. No refund clamping, inferred scaling or hidden commission is applied.

Source timestamps require an explicit UTC offset and are converted to the same
instant in UTC, including local-to-UTC calendar-day shifts. JSON numbers are
finite; malformed financial input errors never include the original value.

The holdings guard consumes normalized activities and a complete, active target
snapshot supplied by future orchestration. An already imported execution must
match canonical financial content and is excluded from pending holdings changes.
Only the same target account and Yahoo symbol contribute to the holding baseline.
Pending executions are applied chronologically with no quantity epsilon; any
negative position blocks the batch. A nearby manual trade of the same account,
symbol and side blocks explicit reconciliation, regardless of quantity. Date
proximity never creates a broker identity in full-history/prospective modes.
Rolling mode applies the reviewed IBKR manual matching rules: closest same-account/symbol/side trade within2days and quantity
difference below0.001 is consumed once; same-account/symbol dividend within3days
is treated as represented. Canonical identities still require exact financial
content. See [the rolling contract](prospective-sync.md) for limits; these
heuristics are not historical accounting certification.
The guard is conservative: missing opening holdings and buys already represented
in a later current baseline can require operator reconciliation.

Offline regressions cover these boundaries with synthetic data. A separate local
arithmetic characterization against the existing private snapshot accepted all
three observed executions, using placeholder symbols and source currencies. It
made no network requests and does not establish Yahoo mapping validity, history
completeness, or authorization for import.

## Paid dividend normalization policy

Cash classification checks the complete ledger before constructing a dividend.
Reviewed YAML rules must match exactly one category, with validated row identities,
offset timestamps, required relations, financial signs and currencies. Equal
cash overlap rows may differ only in the window-derived balance.

`cash_sweep_annotation` describes Virement rows with null amounts and blank CSV
movement/currency fields. `cash_sweep_transfer` describes signed Degiro Cash Sweep
Transfer movements, which stay cash-only. These keys correct the initial inverted
neutral-sweep interpretation. Any future annotation with a financial amount blocks
classification. Observed zero-valued Flatex interest is still recognized as an
unsupported account-level blocker; zero is not an exemption from the supported policy.

A dividend and withholding must form a unique group on product, currency and exact
offset-aware payment/value-date instants. Multiple same-day payments at different
instants remain separate. Missing tax, isolated tax, multiple candidates, new
relation fields, reversal signs and mixed-currency tax block the batch. Untaxed
payments need separate broker evidence before relaxing the missing-tax guard.
Withholding must not exceed the gross payment.

The activity uses the gross paid amount as unitPrice, quantity 1 and the positive
linked withholding as fee, all in the verified instrument/Yahoo quote currency.
The comment is `DEGIRO#<source-account>:DIVIDEND:<payment-row-id>`; target account
remains part of the eventual dedup key. Current holdings, partial sales and upcoming
payments never enter this calculation. STOCK/unit/currency restrictions match the
trade gate; no amount or tax conversion is inferred for unsupported instruments.
A successful pure conversion does not override history, fee, cash or live-write gates.

The local immutable statement characterization now classifies all 88 movements and
finds the 10 observed unique dividend/withholding pairs without network requests.
Normalizing that full snapshot still fails at the preserved unsupported-category
account gate. Synthetic tests own regression coverage; private data stays off Git.

## Versioned ownership qualification

The reader accepts legacy DEGIRO comments and `DEGIRO#v1#<account>:<kind>:<id>`.
Both spellings reserve the same numeric source account, event kind and positive
source-row ID. The full destination snapshot reserves these identities before
account filtering. A duplicate claim or a changed financial payload blocks sync.
Moving the configured target does not move ownership or borrow old holdings.
Inactive rows still reserve identities. Normal sync does not rewrite comments.

Comments must be ASCII and at most 2000 characters. TRADE maps to BUY/SELL;
DIVIDEND and FEE retain their types. INTEREST and COMPENSATION map to INTEREST
while remaining distinct source kinds. Reserved malformed or unknown versions
fail closed. Identical IDs in different source accounts remain distinct.

Synthetic overlap fixtures prove only the reader and local overlap checks.
They do not establish broker lifetime uniqueness. Live writer qualification must
record source-account scope, repeated overlapping source windows, event-kind
uniqueness and exact target comment/readback preservation on the candidate image.
Any missing account, window or target-image proof remains pending in the operation
record. No fixture or single observed source window fills that gap.

## Currency evidence and reference data

`currency-units.yaml` is the versioned keyed registry. It records the ISO 4217
minor units from SIX List One (publication 2026-09-17), their input hash, and the
recognized domain of Ghostfolio 3.99.0's pinned validator 13.15.35. The registry
also records Ghostfolio's exact derived units: GBp/GBP, ILA/ILS and ZAc/ZAR, with
100 derived units per major unit. USX is recognized but has no proved arithmetic
factor here. Codes without numeric ISO minor units remain readable, but cannot
enter monetary arithmetic. No runtime lookup or new dependency is required.
Reference URLs and exact upstream commits live with the registry.

Raw activity currency and effective currency are distinct. An explicit recognized
code takes precedence. A null field can resolve from the same row's current
`assetProfile`, or `SymbolProfile` only when the current profile field is absent.
Missing fields and invalid current profiles do not fall back. This projection
never changes the source object. Current matching, owned-row comparison and
recovery require proved units. Unowned old rows outside the rolling start and
three-day dividend match margin can retain unavailable monetary evidence after
all structural, ownership, active-state and position checks pass. The boundary
accounts for the broker's Europe/Zurich dates and matching's UTC dates.

Trades and gross dividends use the same quote-unit relationship. Dividend tax
pairing still requires exact product, source currency, date and value date.
Both gross dividend and withholding scale together. EUR standalone fee and
income conventions remain unchanged. A registry entry is a unit reference,
not evidence that a particular broker instrument or new cash layout was observed.

Typed CASH positions with recognized major-currency IDs are classified before
security product lookup, including nonzero balances. FLATEX pseudo-positions
follow the same unit checks. This does not qualify their valuation: complete
cash evidence is still checked independently before any financial dispatch.
The one account must use the broker base currency. Only a source-qualified
broker aggregate can support foreign cash. No trade rate, external rate, sum of
unlike currencies or extra account can replace that proof. Retained source proof
currently establishes EUR with zero foreign components only. A nonzero foreign
layout remains blocked until denomination, coverage and cross-checks are proved.
