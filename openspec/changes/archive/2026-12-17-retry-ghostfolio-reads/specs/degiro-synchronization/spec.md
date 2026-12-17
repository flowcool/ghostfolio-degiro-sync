## MODIFIED Requirements

### Requirement: Supported deployment

The supported deployment SHALL be `compose.yaml`: settings from ENV, DEGIRO login only from one Bitwarden/Vaultwarden item, exactly one Ghostfolio credential, `SYNC_MODE=rolling`, 90 days, `TZ=Europe/Zurich`. `DRY_RUN` absent, blank or `1`/`true`/`yes`/`on` SHALL simulate; `0`/`false`/`no`/`off` SHALL write; another value SHALL stop before broker access. Empty `CRON` SHALL run once; a `CRON` that is not five numeric fields SHALL stop before the connector starts. `APPRISE_URLS` SHALL send failure alerts without secrets.

The image and CI SHALL use Python 3.14 after the pinned runtime dependency set passes import, offline application and native container checks on both supported architectures. Align all Python workflow pins and Renovate ranges. The image SHALL install the connector package and run `python -m ghostfolio_degiro_sync`. Every intermediate extraction SHALL remain runnable in Docker; package installation, build-context inclusion and resources precede imports into the old command. Entrypoint options SHALL retain their meaning. CRON SHALL invoke the installed module with `--sync`. Remove the old script path only at final cutover. Preserve ENV names, supported modes, exit meanings, snapshot formats and recovery commands.

The notification worker SHALL use isolated module execution, bounded lifetime, restricted ENV and stdin payloads. Worker mode SHALL never synchronize or load broker credentials. Developer tools SHALL stay outside the image. Missing or invalid IANA TZ SHALL force simulation before financial dispatch and emit one fixed warning. This is a common runtime safety contract for local-day diagnostics, not a claim that DEGIRO needs Flex suffix parsing. Preserve the existing Europe/Zurich broker window and explicit offset validation. README SHALL declare the changed TZ prerequisite as BREAKING.

#### Scenario: Invalid schedule

- **WHEN** `CRON='bad cron' bash entrypoint.sh` runs
- **THEN** it prints `Invalid CRON: expected five numeric schedule fields` and exits 1.

#### Scenario: Installed image and isolated worker

- **WHEN** `.venv/bin/python scripts/smoke_container.py degiro-foundation:check` runs with no network or real credentials
- **THEN** Python 3.14, installed one-off/cron module execution, UID 10001 and read-only execution pass; the old script and developer tools are absent; worker startup from `/` with malformed stdin exits 10 with no output and no broker access.

#### Scenario: Authentication and timezone guards

- **WHEN** `.venv/bin/python -m pytest -q tests/test_ghostfolio_auth.py tests/test_foundation_runtime.py` runs with synthetic ENV and HTTP
- **THEN** one credential is mandatory, one Security Token exchange can succeed per execution, failed authentication stops reads, origins and redirects stay bounded, and invalid TZ permits no financial write.

Baseline: README, `entrypoint.sh`, `tests/test_notify.py` and `tests/test_ghostfolio_auth.py` at `7751e02f90c73b0e44e67f052c715226af436aa8`. Installed-module execution, Python 3.14 and forced timezone simulation are changes to that baseline.

## ADDED Requirements

### Requirement: Ghostfolio transport recovery

For each Ghostfolio read or anonymous token exchange, the connector SHALL retry connection errors and timeouts up to three times. Wait 1, 2 and 4 seconds before the retries. Process each HTTP response under the existing rules. Each financial write SHALL have one transport attempt.

#### Scenario: Transient transport failure

- **WHEN** a Ghostfolio read or token exchange fails once or twice with a connection error or timeout and a later attempt succeeds
- **THEN** the connector uses the successful response and continues.

#### Scenario: Retry limit and financial writes

- **WHEN** a read or token exchange fails on all four attempts
- **THEN** the connector reports the existing sanitized failure. When a financial write fails, the connector applies the existing uncertain-result rules without resending the write.
