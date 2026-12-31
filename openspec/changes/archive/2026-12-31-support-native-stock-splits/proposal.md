# Proposal

## Why

A stock split stopped the rolling sync. The two split transactions were the only transactions in the observed window. Version 0.7.6 used their missing fee field to infer a change to the format of normal trades.

## What Changes

- Require `feeInBaseCurrency` on normal trades again. Keep the diagnostic that reports missing execution fields.
- In rolling mode, skip proven split rows when preparing imports. Check quantities against DEGIRO using the splits already registered in Ghostfolio.
- If an in-window split still prevents the quantities from matching, tell the operator to register or correct it on the Ghostfolio asset profile and run again.

The reported DEGIRO rows establish the forward split format. This example uses synthetic data. On day D, Lumen Orchard (`JP0000007310`) has two type 101 transactions with zero fees. It sells 30 shares at 3 480 JPY and buys 60 shares at 1 740 JPY. The two `Ajustement fractionnement` cash rows are on day D−1. They show +104 400 JPY and −104 400 JPY and have no order ID. The prices use U+202F as the thousands separator.

| DEGIRO event | Scope |
| --- | --- |
| Normal buy and sell executions | In scope. Restore the required fee field. |
| Type 101 stock split transactions and their `TRANSACTION` cash adjustments | In scope in rolling mode. Require proof for the complete event, with a limited exception at the start of the window. |
| Reverse split with the same row format | In scope for the same proof rule. Open question. Does DEGIRO use this format for a reverse split? |
| Split with cash paid for fractional shares or with a changed ISIN | Out of scope. Refuse the event. |
| Other corporate actions, historical fund events and unrelated cash events | Out of scope for this change. |

## Capabilities

Modify `degiro-synchronization` to cover split proof, holdings checks and safe failure messages.

## Impact

Rolling sync can read two Ghostfolio asset profile routes. The connector does not write splits.

## Non-goals

- Split support in prospective or full-history mode.
- Changes to stored activities, identities, imported values, the shared core, other connectors or lab tooling.
- New modules, classes, dependencies, environment variables, state fields, journal fields, version checks or evidence stores.
