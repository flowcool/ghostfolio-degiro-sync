## Why

A transient Ghostfolio timeout can stop a complete sync cycle.

## What Changes

- Retry failed Ghostfolio reads and the token exchange after 1, 2 and 4 seconds.
- Send each financial write once and keep the existing recovery checks.

## Capabilities

### Modified Capabilities

- `degiro-synchronization`: Recover from a transient Ghostfolio transport failure.

## Impact

The adapter and offline tests change. Existing configuration and journal formats stay valid.
