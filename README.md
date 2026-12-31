<div align="center">

<img src="docs/assets/readme-banner.svg" alt="DEGIRO to Ghostfolio — portfolio sync on your infrastructure" width="880">

# DEGIRO → Ghostfolio

**Your broker activity. Your portfolio. Your infrastructure.**

Synchronize supported DEGIRO trades, dividends, fees and current EUR cash with your existing [Ghostfolio](https://ghostfol.io) account. Docker Compose includes the connector, Bitwarden CLI and scheduler; credentials come from Bitwarden or Vaultwarden.

[![Build and checks](https://github.com/flowcool/ghostfolio-degiro-sync/actions/workflows/checks.yml/badge.svg)](https://github.com/flowcool/ghostfolio-degiro-sync/actions/workflows/checks.yml)
[![Release](https://img.shields.io/github/v/release/flowcool/ghostfolio-degiro-sync)](https://github.com/flowcool/ghostfolio-degiro-sync/releases)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](compose.yaml)
[![License](https://img.shields.io/badge/License-MIT%20NON--AI-64748B)](LICENSE)

[**Compose**](#docker-compose) · [**Options**](#options-and-recommendations) · [**Simulation**](#review-a-simulation) · [**Troubleshooting**](#troubleshooting)

</div>

## What the tool does

Imports supported executions, paid dividends, characterized fees and cash yield into one existing Ghostfolio account, then sets independently verified current EUR cash. It preserves broker identities and durable write intent, blocks uncertain results, and offers a financial simulation before enabling writes.

## Prerequisites

The Python 3.14 image installs `ghostfolio_degiro_sync`, the pinned core and
its cash-rules resource. `python -m ghostfolio_degiro_sync` accepts the same
options as documented below. The module works from any directory in
the image. Compose continues to select the command and schedule automatically.

- Docker Compose v2, an existing Ghostfolio instance and a Docker network reaching it.
- A DEGIRO account using **TOTP** and a Bitwarden or Vaultwarden Login item containing its username, password and TOTP seed. App confirmation (`in_app_required`) and captcha (`captcha_required`) are unsupported.
- Vault API credentials, exactly one Ghostfolio credential, and explicitly selected source and destination accounts.
- An instrument mapping and a private persistent journal directory; prepare the mounts below before starting.

## Limits

- Trades and dividends accept currencies with verified monetary units that Ghostfolio recognizes. The packaged [currency registry](ghostfolio_degiro_sync/currency-units.yaml) records the reference sources. Proven major/minor quote relationships include GBP/GBp, ILS/ILA and ZAR/ZAc. Unknown units and unrelated quote currencies block.
- Current cash uses **one account and the verified broker total in its base currency**. The qualified layout remains **EUR with zero foreign cash components**. Positive, zero and negative verified totals are accepted. Nonzero foreign balances and other layouts remain blocked until their aggregate denomination and independent checks are proved.
- Cash-statement relationships are characterized for **French (`fr`) statements**; other statement languages are not verified.
- Normal Compose operation reads a **rolling 90-day window** through the Europe/Zurich date. It reconstructs neither complete history nor historical cost basis.
- Existing activities are never automatically corrected or deleted. Unknown or ambiguous relevant evidence blocks synchronization.
- Rolling sync skips proven DEGIRO split rows and checks share quantities against splits registered in Ghostfolio. If the run reports a split mismatch, register the split or correct its ratio on the Ghostfolio asset profile, then run again. If the security has no Ghostfolio asset profile, create it before you register the split.

**Unofficial API:** this project is not affiliated with DEGIRO. Its reverse-engineered API can change without notice. Automated access may conflict with DEGIRO's terms of use and carries an account-blocking risk. Assess that risk before using the connector.

## Docker Compose

Paste this into a Portainer stack or save it as `compose.yaml`. Supply the variables through Portainer's stack environment or a local `.env` ([template](.env.example)). No clone or local build is needed; the published image supports amd64 and arm64.

```yaml
# Existing Ghostfolio network; run once by default, CRON is opt-in.
services:
  degiro-sync:
    image: ${DEGIRO_IMAGE:-ghcr.io/flowcool/ghostfolio-degiro-sync:v0.7.7}
    restart: ${RESTART_POLICY:-no}
    user: "10001:10001"
    read_only: true
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    tmpfs: ["/tmp:rw,nosuid,nodev,size=32m"]
    environment:
      BW_SERVER: ${BW_SERVER:-https://vault.bitwarden.com}
      BW_CLIENTID: ${BW_CLIENTID:-}
      BW_CLIENTSECRET: ${BW_CLIENTSECRET:-}
      BW_PASSWORD: ${BW_PASSWORD:-}
      BW_ITEM_ID: ${BW_ITEM_ID:-}
      GHOST_TOKEN: ${GHOST_TOKEN:-}
      GHOST_ACCESS_TOKEN: ${GHOST_ACCESS_TOKEN:-}
      GHOST_HOST: ${GHOST_HOST:-http://ghostfolio:3333}
      DEGIRO_ACCOUNT_ID: ${DEGIRO_ACCOUNT_ID:?Set source account}
      GHOST_ACCOUNT_ID: ${GHOST_ACCOUNT_ID:?Set target account}
      MAPPING_FILE: /config/mapping.yaml
      STATE_DIR: /state
      SYNC_MODE: rolling
      LOOKBACK_DAYS: "90"
      DRY_RUN: ${DRY_RUN:-1}
      TZ: Europe/Zurich
      CRON: ${CRON:-}
      APPRISE_URLS: ${APPRISE_URLS:-}
      APPRISE_TIMEOUT: ${APPRISE_TIMEOUT:-10}
    volumes:
      - type: bind
        source: ${DEGIRO_MAPPING_PATH:-./mapping.yaml}
        target: /config/mapping.yaml
        read_only: true
        bind: {create_host_path: false}
      - type: bind
        source: ${DEGIRO_STATE_PATH:-./state}
        target: /state
        bind: {create_host_path: false}
    networks: [ghostfolio]
networks:
  ghostfolio:
    external: true
    name: ${GHOST_NETWORK:?Set existing Ghostfolio network}
```

Start with `DRY_RUN=1` and an empty `CRON`. In Portainer, use absolute host paths for both mounts.

## Options and recommendations

| Option | Role | Default | Recommendation |
| --- | --- | --- | --- |
| `BW_SERVER` | Vault HTTPS origin | `https://vault.bitwarden.com` | Use your final origin without a trailing slash; EU cloud: `https://vault.bitwarden.eu` |
| `BW_CLIENTID` | Personal Bitwarden API-key client ID | Required | Use a dedicated vault account containing only the needed item |
| `BW_CLIENTSECRET` | Personal API-key secret | Required | Obtain with the client ID from **Security → Keys → API key** |
| `BW_PASSWORD` | Vault master password | Required | Needed to unlock the encrypted vault |
| `BW_ITEM_ID` | DEGIRO Login item UUID | Required | Exact UUID, not the display name |
| `GHOST_HOST` | Ghostfolio origin | `http://ghostfolio:3333` | Prefer the existing Docker hostname on the shared network; no trailing slash |
| `GHOST_ACCESS_TOKEN` | Ghostfolio Security Token | One credential required | Recommended: exchanged for a fresh bearer on every execution |
| `GHOST_TOKEN` | Legacy expiring bearer | Unset | Alternative only; configure exactly one Ghostfolio credential |
| `DEGIRO_ACCOUNT_ID` | Numeric source `intAccount` | Required | Discover below if unknown |
| `GHOST_ACCOUNT_ID` | Destination account UUID | Required | Select the intended EUR account; discover below if unknown |
| `GHOST_NETWORK` | Existing Docker network | Required | Must reach the configured Ghostfolio hostname |
| `DEGIRO_MAPPING_PATH` | Host mapping file | `./mapping.yaml` | Verify every ISIN, Yahoo ticker and quote currency; readable by UID 10001 |
| `DEGIRO_STATE_PATH` | Persistent journal directory | `./state` | Owned by UID/GID 10001, mode 0750 (0700 accepted); include in backups |
| `DRY_RUN` | Financial simulation | `1` | Keep enabled until proposals are reviewed; `0` permits financial writes |
| `CRON` | Schedule | Empty: run once | After a manual simulation, `'15 6 * * *'` runs daily at 06:15 |
| `RESTART_POLICY` | Docker restart policy | `no` | With `CRON`, set `unless-stopped` to restart the scheduler after a crash or host reboot |
| `APPRISE_URLS` | Failure alerts | Empty: disabled | Recommended for scheduled runs; JSON list, e.g. `'["ntfy://notification-host/topic"]'` |
| `APPRISE_TIMEOUT` | Alert deadline | `10` seconds | Keep the default; allowed range 1–30 |
| `DEGIRO_IMAGE` | Published image tag or digest | `ghcr.io/flowcool/ghostfolio-degiro-sync:v0.7.7` | Follow a reviewed release, pin an immutable digest for controlled upgrades, or explicitly choose `:latest` |

**BREAKING:** a valid IANA `TZ` is required for financial writes. Missing or invalid `TZ` forces simulation and emits a fixed warning. Absent or blank `DRY_RUN` also simulates and emits `DRY_RUN not set: simulation, nothing written`. Values are trimmed and case-insensitive: `1`/`true`/`yes`/`on` simulate; `0`/`false`/`no`/`off` request writes. Any other value stops before broker or Ghostfolio access.

Compose fixes `SYNC_MODE=rolling`, `LOOKBACK_DAYS=90`, `TZ=Europe/Zurich`, `/config/mapping.yaml` and `/state`. Both cron and the broker date boundary use Europe/Zurich. The container runs as UID/GID 10001 with a read-only root filesystem and no Linux capabilities.

Synchronization requires an explicit `SYNC_MODE`; absent or blank values fail at configuration before credential loading. The supported Compose definition already supplies `rolling`. Advanced contributor invocations must explicitly select `rolling`, `prospective` or `full_history`; selecting a mode does not bypass its evidence requirements.

Use single quotes around secrets in `.env` to preserve literal `$` and `#`. Restrict access to this file, the Docker host and backups. Environment changes require recreating the container.

## Vault and mapping

The vault item must be a **Login** containing the DEGIRO username, password and **TOTP secret**, not a temporary code. Supported TOTP uses SHA1, six digits and a 30-second interval, with a Base32 seed or `otpauth://totp/...` URI. Every broker execution opens an isolated vault session; failure blocks login. Remove direct `DEGIRO_USERNAME`, `DEGIRO_PASSWORD` and `DEGIRO_TOTP_SECRET` variables: they are rejected even when empty.

Create `mapping.yaml` from [mapping.yaml.example](mapping.yaml.example), with an entry for every instrument:

```yaml
US0378331005:
  symbol: AAPL
  currency: USD
```

Keys must be valid ISINs; entries contain exactly `symbol` and `currency`, without surrounding whitespace. Quote currencies must have verified units in the packaged currency registry. For a GBP-priced security quoted by Yahoo in pence, set `currency: GBp`: prices and fees scale by 100, while quantities stay unchanged. This uses an explicit unit relationship, never an inferred exchange rate. Conflicting currencies for the same symbol reject the mapping. See [cash qualification limits](#limits).

Prepare the mounts, using your configured host paths if different:

```sh
mkdir -p state
chmod 600 mapping.yaml
sudo chown 10001:10001 mapping.yaml state
sudo chmod 750 state
# If using a local .env:
chmod 600 .env
```

Both mounts must already exist; Compose refuses to create missing paths silently. On NAS hosts, also check bind-mount ACLs.

## Discover account IDs

Skip this if both IDs are known. Use nonempty placeholders for unknown IDs in the Compose environment. For DEGIRO, replace the dates with a recent interval, then read `source_account` from the private capture:

```sh
docker compose run --rm degiro-sync --read-only \
  --from-date YYYY-MM-DD --to-date YYYY-MM-DD \
  --output /state/account-discovery.json
```

For Ghostfolio, read the account ID, name and currency from this private output:

```sh
docker compose run --rm degiro-sync --ghost-accounts --output /state/ghostfolio-accounts.json
```

Set both real IDs before synchronizing. Discovery performs authentication and reads only: the first command contacts the vault and DEGIRO, the second contacts Ghostfolio. Private outputs are never overwritten; use a new name when repeating a capture.

## Review a simulation

With `DRY_RUN=1` and an empty `CRON`:

```sh
docker compose run --rm degiro-sync --sync
```

Docker output shows each proposed activity, the cash change and exclusion counts. Example with synthetic values:

```text
INFO: Sync DRY_RUN: 1 proposed activities, 0 accepted
INFO: [DRY RUN] "2026-10-09T00:00:00Z" "DIVIDEND" "TEST" qty=1 price=12.5 USD fee=1.8
INFO: [DRY RUN] Ghostfolio cash: EUR 30.00 -> 42.50 (no update sent)
INFO: [DRY RUN] Candidate exclusions: already_imported=2 manual_match=1 duplicate_candidate=1
INFO: Rolling 90-day contract verified; historical completeness and basis remain unverified
```

Review dates, tickers, quantities, prices, fees and cash against DEGIRO and Ghostfolio. `already_imported` counts unchanged canonical activities, `manual_match` matching manual entries, and `duplicate_candidate` repeated normalized candidates. Counts cover activity candidates, not every broker cash row. Zero accepted is expected: no financial write is sent. Logs contain financial details; keep them private.

No report is created automatically. Optionally add `--plan-output /state/first-plan.json` for the exact proposal, period, cash before/after and exclusion counts in a private JSON file (mode 0640, no overwrites).

Unknown events, ambiguous matches, mismatched holdings, incomplete statements or uncertain imports block synchronization. Rolling mode verifies the last 90 days, not earlier history or cost basis. Older holdings and corporate actions need separate reconciliation. Cash relationships are characterized for French statements and EUR cash; the unofficial broker API is not a universal history importer. See [synchronization contracts](docs/synchronization.md) and the [cash-yield accounting policy](docs/interest-compensation-policy.md).

## Scheduled runs and alerts

Set `CRON='15 6 * * *'`, `RESTART_POLICY=unless-stopped`, and keep `DRY_RUN=1` for daily simulations:

```sh
docker compose up -d
docker compose logs --tail 100 -f
```

Keep the default `RESTART_POLICY=no` for run-once operation. With a nonempty `CRON`, set `RESTART_POLICY=unless-stopped` so Docker restarts the scheduler after a crash or host reboot, unless you explicitly stopped it. Leaving the default in scheduled mode can silently stop future runs: the failed-run alert cannot execute when the scheduler is absent. A restart policy does not detect missed runs or guarantee scheduler health.

Scheduling waits for the first cron tick. The optional [dry-run overlay](compose.dry-run.yaml) fixes both simulation and this schedule. Stop the scheduler before a manual run against the same account state.

Images published from `v0.4.0` include a local healthcheck. The probe verifies that scheduled PID 1 is Supercronic in a running or sleeping state; it detects a stopped process without network or credential access. Docker marks repeated failures `unhealthy`; an exited container already has an exited status. Run-once mode bypasses the probe. Health status does not prove a job ran, detect missed ticks or deliver an alert. Docker restart policies respond to process exit, not `unhealthy`; external monitoring is needed for alerts or successful-run silence detection. A manual command overriding a scheduled container's entrypoint is not a scheduler and may be marked unhealthy if it lasts beyond the probe grace period.

After reviewing a successful simulation and verifying your Ghostfolio backup, set `DRY_RUN=0` and recreate the service to enable imports and cash updates. Existing activities are not automatically corrected or deleted. Preserve state: removing the journal cannot resolve an uncertain import, and image rollback cannot undo financial changes.

Apprise sends one sanitized alert for each failed invocation, including manual and scheduled simulations. Successful simulations are silent. An explicit live request forced into simulation by missing or invalid `TZ` sends one summary. A failure takes precedence over that summary. No separate Apprise server is required; configure destinations through `APPRISE_URLS`. See [notifications](docs/notifications.md) and [recovery](docs/recovery.md).

## Troubleshooting

Failures return exit code 1 and a stable `stage=... reason=...` diagnostic. Invalid CLI arguments return 2. Diagnostics exclude credentials, raw responses and private exception text.

| Stage | Check |
| --- | --- |
| `config` | Required values, exactly one Ghostfolio credential, mapping, account IDs and mount permissions |
| `vault` / `login` | Personal API key, master password, item UUID and supported TOTP secret |
| `login` / `in_app_required` | DEGIRO requires app confirmation; this flow is unsupported. Use an account configured for supported TOTP |
| `login` / `captcha_required` | DEGIRO requires a captcha; automated solving is unsupported. Resolve the broker challenge separately before retrying |
| Broker read stages | Broker availability and response compatibility; a generic failure does not prove missing history |
| `ghostfolio` | Reachable final origin, Docker network, credential and destination account |
| `sync` | Statement/holdings reconciliation, rolling coverage and unresolved write intent. For a stock split, see [below](#register-a-stock-split) |
| `output` | New writable private capture/proposal path |

Keep DRY_RUN enabled while resolving failures. Details: [read-only captures](docs/read-only.md), [authentication](docs/ghostfolio-auth.md), [recovery](docs/recovery.md). [Report an issue](https://github.com/flowcool/ghostfolio-degiro-sync/issues) with image version, options, exit code and sanitized diagnostic; redact financial proposal lines and keep credentials and captures private.

### Register a stock split

The connector never writes splits. If the log shows `Register the stock split or correct its ratio on the Ghostfolio asset profile, then run again`, nothing was imported. Correct the split in Ghostfolio (steps checked with 3.111):

1. Sign in as a Ghostfolio administrator and enable **Experimental Features** in your user settings. The **Splits** tab is hidden without it.
2. Open **Admin Control → Market Data**, then the asset profile of the security, then **Splits**.
3. Enter the first trading day at the new price, **Shares After** and **Shares Before** (a 2-for-1 split is `2 : 1`), then add the split.
4. Run the connector again.

A split applies to **every account and user** that holds this asset profile. Ghostfolio adjusts trades dated before the split and keeps the stored activities unchanged. Do not register a split if you already converted your past trades to the new share count: it would count twice. To undo it, delete the split in the same tab.

## Development and compatibility

[Documentation index](docs/README.md) separates user contracts from contributor material. [CONTRIBUTING.md](CONTRIBUTING.md) covers offline tests and contributor builds. See [architecture](docs/architecture.md) for module contracts and [upstreams](docs/upstreams.md) for compatibility monitoring. Host Python is a developer workflow. Release notices do not deploy or establish compatibility automatically.

The connector reads both legacy DEGIRO comments and generation-1 comments
(`DEGIRO#v1#<source-account>:<kind>:<source-id>`). Both forms identify the same
source event. Conflicting or duplicate ownership stops the account. Ownership is
checked across the complete destination, so changing the target account cannot
make an old event new. Normal synchronization does not move or rewrite history.
Source lifetime identity and target-image compatibility require separate
qualification; see the [source contract](docs/source-contract.md).

New imports write generation 1. Historical comments remain unchanged until an
explicit, qualified maintenance operation. After any v1 rows exist, safe halt uses
the exact qualified candidate digest with `DRY_RUN=1` and the existing Compose
target. If that candidate cannot start, leave writers stopped for a compatible
repair. A Git revert or comment reversal alone does not qualify an older binary.
Candidate lab proof and historical conversion require their own authorization.

Simulation reconciliation compares source events with owned destination rows before
import deduplication. It uses the original JSON decimals when both read phases
provide them. Missing wire evidence, ownership contention or unsupported units
remain uncertain; no amount threshold hides a difference. Dividend activity
quantity `1` does not prove a security quantity. The report adds no reads or
writes and does not change import selection, exit status or notifications. Private
captures may retain original financial JSON for this comparison; protect them as
financial data. They are not source lifetime-coverage proof.


Currency evidence in the reconciliation report identifies the original field and
its effective value. A null activity currency can use that activity's own asset
profile. An absent field, invalid current profile or unknown unit stays unproved.
Old unowned rows outside the rolling interval and its manual-match margin can
remain as historical evidence. They are never rewritten or certified. Relevant
ownership, holdings, matching and uncertain-result checks still require evidence.
The private simulation plan includes `cash_currency`, the broker `cash` aggregate
and `cash_components` in their original currencies. Components are cross-checks;
they are never added to the aggregate.

Simulation prints a plain DEGIRO reconciliation report, including runs without
dividends. Each finding names its source identity, exact compared destination ID,
expected and observed values, coverage and one Action line. Unavailable evidence
is explicit. Display uses currency minor units; comparison keeps the original
decimals and zero quantity tolerance. An inspection action does not authorize an
update. Weak evidence never recommends a row to keep. This report can contain
private account and activity identities; do not post raw logs publicly.

Validate a retained simulation log for lab acceptance with:

```sh
.venv/bin/python scripts/check_degiro_report.py private-simulation.log
```

The checker rejects an Action that names a different activity from its comparison.
It validates report structure and consistency, not financial truth or live target
qualification. Keep the exact candidate, inputs and clock with the lab evidence.


`LOG_LEVEL` accepts `INFO` (default) or `DEBUG`, ignoring case and surrounding
spaces. Other values stop before network access. DEBUG enables only connector
logging. Broker, HTTP and generated-core diagnostics keep their existing privacy
controls. At DEBUG, one-line `LAB_EVIDENCE ` records contain compact finite JSON
with exactly `kind` and `value`: the proven DEGIRO `window`, complete simulated
`preview` (including an empty list), and validated `cash` target. A cash target
is not proof of a write. Missing/nonfinite evidence emits no invented record and
fails candidate qualification. These logs contain private financial payloads and
source/account identities. Store them privately; never share them without review.
INFO emits no machine-evidence records. DEBUG adds no broker or Ghostfolio reads.


### Candidate and stable images

New release images derive software version `X.Y.Z` and the full source commit
from their checked Git tag and commit. Both architectures embed the same values
in runtime metadata and OCI labels. A fixed `DEGIRO SYNC` banner appears once
at connector container startup. Startup and each application run report:

```text
ghostfolio-degiro-sync version 1.2.3 — commit 0123456789ab
```

The twelve-character prefix identifies the source. An RC reports its target
software version; this line does not certify stable publication. Its registry
tag retains the full `vX.Y.Z-rc.N` suffix. No version setting is required for
published images. Contributor builds without metadata report `dev` and `unknown`.
To check a local release build, pass `--build-arg APP_VERSION=X.Y.Z` and
`--build-arg APP_REVISION=<full-40-character-commit>` to `docker build` and run
`python scripts/smoke_container.py <local-image>` from the same source checkout.

Use an unused `vX.Y.Z-rc.N` tag, with a positive candidate number and no leading
zeros, for an approved candidate publication. Publish a non-draft GitHub
prerelease from main. Candidates publish only their exact `v` image tag. They do
not change `latest` or existing stable/minor aliases. Existing aliases stay
frozen; this cutover does not delete them. Record the installed image digest and
configuration before an upgrade.

#### Release tier

Each PR carries exactly one label `release-tier:n0|n1|n2`; the
`Release tier label` check fails a PR with none or several. Renovate and
Dependabot set it from configuration: `n1` for patch and minor updates, `n2` for
major updates, `n0` for own-image pin bumps. Doubt means n2. The release tier is
the highest tier merged since the last full lab proof (see AGENTS.md, "Release
tier" and "Lab gate at release").

| Tier | Content | Stable release gate |
|---|---|---|
| `n0` | Docs, CI, tests, release tooling | No RC, no lab |
| `n1` | Security or base-image patch, reads, timeouts, read retries, logging | RC, then short regression in both labs on the exact RC digest |
| `n2` | Financial rules, identity or deduplication, writes, state or journal format, authentication, major runtime or Ghostfolio version | RC, then full scenarios in both labs |

The shared release runner in Infra executes this gate. Reuse proof for an
identical digest. Promote the qualified digest without a rebuild.

#### Release procedure (shared runner)

The runner (`scripts/ghostfolio/release_run.py` in the Infra repository,
profile `degiro`; runbook `docs/runbooks/ghostfolio-release.md` there) replaces
the manual per-repository sequence: publish the RC by hand, run the labs by hand,
upload `lab-qualification.json` by hand, publish the stable release by hand. Do
not repeat that sequence by hand. This repository keeps only the workflow-side
guards (`scripts/release_image.py`, `scripts/promote_release_image.py`,
`scripts/verify_release_image.py`), which the runner relies on.

1. `plan`: `python3 scripts/ghostfolio/release_run.py plan degiro --tier auto
   --infra-commit <sha> --version vX.Y.Z --commit <reviewed sha> > plan.json`.
   Read-only. `--tier auto` takes the highest `release-tier:` label among the PRs
   merged since the last stable release. Force `--tier n0|n1|n2` only to raise it.
   Doubt means n2.
2. `start`: with the plan hash, the operation reference and the operator GO. The
   runner creates the RC, waits for this repository's `Publish release image`
   workflow, runs both labs, uploads `lab-qualification.json`, then creates the
   stable release. The same workflow copies the qualified RC index to `vX.Y.Z` and
   `latest`. It does not rebuild.
3. `status` shows the phase. `resume` observes first and never resends a write.
4. `--reuse <json>` carries lab proof for the identical candidate digest. It is
   valid only if its mode is at least as strong as the tier. A new digest needs
   new proof.

Tier choice: `n0` has no RC and no lab. The stable release builds both native
images itself, signs the index and sets `latest`. The workflow allows this only
when every commit since the previous stable release belongs to a merged PR with
the single label `release-tier:n0`. Otherwise it refuses; cut an RC. `n1` and
`n2` use an RC and the labs; the DEGIRO lab harness has no short mode, so `n1`
runs the full harness.

For an `n1` or `n2` release, qualify the exact candidate digest in both the empty
and golden-copy labs. Keep the fixed source inputs, clock, mapping, migration
and readback evidence. Incomplete or failed proof blocks promotion. Replace a
failed digest with an unused candidate version and replay the tier's scenarios.
Lab writes, candidate publication and stable promotion each need their own GO.

After both labs pass and stop, attach one `lab-qualification.json` asset to the
highest RC's published GitHub prerelease. A release maintainer attests the
retained private proof through this bounded public record. Use this shape with
the exact repository, tag, source commit, index/native digests and proof hashes:

```json
{
  "schema": 1,
  "repository": "flowcool/ghostfolio-degiro-sync",
  "rc_tag": "v1.2.3-rc.1",
  "commit": "<40 lowercase hexadecimal characters>",
  "digest": "sha256:<64 lowercase hexadecimal characters>",
  "native": {
    "amd64": "sha256:<native manifest digest>",
    "arm64": "sha256:<different native manifest digest>"
  },
  "labs": {
    "empty": {"status": "PASS", "cleanup": "stopped", "evidence_sha256": "<proof hash>"},
    "golden": {"status": "PASS", "cleanup": "stopped", "evidence_sha256": "<proof hash>"}
  }
}
```

Keep credentials, private paths and work-tracker identifiers out of the asset.
Missing fields, duplicate keys or a record larger than 16 KiB block promotion.
The workflow signs each new candidate index. Stable promotion verifies that
signature against the candidate release workflow and checks the qualification,
both architectures and embedded runtime/OCI identity before any registry write.
Older unsigned candidates or images without the new identity cannot use this
path. Publish a new qualifying RC; preserve old images and evidence.

Stable `vX.Y.Z` must use the same source commit as the highest numbered candidate
for that version. It copies that qualified index without rebuilding; stable
and RC digests must be identical. A missing candidate blocks stable publication,
except for an n0 release (see Release procedure).
The preflight names both tags if their commits differ. Only a
published non-draft stable release on main can publish its stable version tag;
only the current stable release can update `latest`. Every version is immutable.
If latest promotion fails, first verify the stable digest and that the release
is still current, then explicitly promote that digest. Do not rebuild or replace
the occupied version. Publication never deploys the connector.

Renovate excludes prereleases by default through
[`ignoreUnstable`](https://docs.renovatebot.com/configuration-options/#ignoreunstable).
The Compose and README pins keep the `v` prefix. Select security releases as a
maintainer decision; use PATCH for compatibility-neutral fixes. Digest rollback
must preserve configuration and journals. It does not reverse financial records.
After v1 imports, use the qualified candidate in simulation for safe halt as
described above; an older binary is not an assumed recovery path.
