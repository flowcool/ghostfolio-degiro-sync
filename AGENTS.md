# Repository working agreement

The supported user deployment is Docker Compose. README.md owns the complete setup and configuration guide. Keep public artifacts provider-portable and free of personal hosts, paths, operator identities and private work-tracker records.

## Architecture and invariants

- `ghostfolio_degiro_sync` owns the connector. `app.py` orchestrates commands; accounting, identity, transport, vault, journal and selection logic stay in their defining modules.
- `ghostfolio_core.py` is the immutable byte projection defined in CORE_PROVENANCE.md. Change the adapter, never hand-edit the projection or modify the canonical sibling from this project.
- Functional Python: business operations are module-level functions over typed records. Package modules use strict typing. Classes are limited to frozen dataclasses and TypedDict data records. Validate external data before constructing records. Exclude credentials from record representations. Keep generated core bytes unchanged. Every logic change has an offline regression.
- Runtime dependencies and downloaded binaries are pinned. Pytest and developer tools stay outside the runtime image.
- Credentials enter through environment variables; the configured vault item supplies broker credentials per execution. Use isolated temporary CLI state, bounded subprocesses and secret-free diagnostics. Broker credentials must come from the vault; direct DEGIRO credential variables are rejected.
- Read docs/ghostfolio-auth.md before changing authentication or transport. Keep exact credential exclusivity, one token exchange per execution, strict origins, no redirects and no raw response logging.
- DRY_RUN permits authentication and reads while blocking financial writes. Unknown or ambiguous relevant account data blocks dispatch. Preserve all accounting, identity, coverage and uncertain-result recovery guards.

## Project boundaries (Florent 2026-10-30)

Each scope has one owner agent. Work only in the repositories and runtime of
your own project. This project: `ghostfolio-degiro-sync`.

| Beads `project` | Agent | Owns |
| --- | --- | --- |
| `infra` | Claude, `~/claude_project/infra` | Production deployment (Komodo, GitOps `flowcool/mylittlemess`), image and catalog pins, schedules, collector task configuration, hosts and NAS outside the labs, Paperless configuration and permissions, SOPS secrets, backup, monitoring. |
| `BillCollector` | Codex | The engine only (`flowcool/BillCollector`): generic actions, scheduler, vault and TOTP, throttles, delivery, recipe schema, engine contract, upstream engine contributions. |
| `billcollector-recipes` | Codex | Every provider recipe end to end (`flowcool/billcollector-recipes`): portal exploration, selectors, history window, qualification on the exact engine revision, catalog release, upstream recipe contributions. |
| `ghostfolio-ibkr-sync`, `ghostfolio-degiro-sync`, `ghostfolio-boursedirect-sync` | Codex | Connector code, spec, lab tests, PRs and releases. The Ghostfolio financial operation, under Florent's GO. |

- **Routing.** For a need in another scope, search the open issues of the owner
  first. If no issue covers it, create one with
  `--metadata '{"project":"<owner>"}'`, the evidence, the exact need and its
  acceptance. Link it `related` to your issue. Never edit, deploy or test the
  code or runtime of another project.
- **Usual routes.** Portal, selector or history window: `billcollector-recipes`.
  Missing engine action, throttle, vault or delivery defect: `BillCollector`.
  Deployment, pin, schedule, task configuration, Komodo stack, NAS file,
  Paperless workflow or permission: `infra`. Importer behavior: the connector.
- **Release boundary.** A development project stops at a qualified release: an
  immutable image digest or catalog tag, with its proof. Infra deploys it.
- **Labs: free use on agentvm.** Create, configure, reset, restart, redeploy and
  scratch lab stacks under `stacks/a/` (Komodo server `a`). To add your own
  lab, open a `flowcool/mylittlemess` PR limited to `stacks/a/<lab>/` and its
  `komodo/sync.toml` entry; merge it on green CI. Separate authority remains for
  production, a login to a real broker or portal (Florent GO per provider),
  production secrets in a lab, and removal of proof. Reserve a shared lab and
  stop it after use (Infra runbook `docs/runbooks/ghostfolio-lab.md`).
- **Lab gate before merge.** No lab run blocks a merge (Florent 2026-12-17). A PR
  needs CI, the offline suite and Pullfrog. When it changes financial logic,
  deduplication or activity identity, Ghostfolio authentication, transport or
  writes, or the state or journal format, also replay the latest retained
  production report offline with the PR code (private copy, off git) and compare
  the decisions with the expected result. A pre-merge lab run is optional feedback.
- **Release tier (same rule in the three Ghostfolio connectors, Florent
  2026-12-17).** Each PR carries exactly one label. `release-tier:n0`: docs, CI,
  tests or release tooling. `release-tier:n1`: security or base-image patch,
  reads, timeouts, read retries, logging. `release-tier:n2`: financial rules,
  identity or deduplication, writes, state or journal format, authentication,
  major runtime or Ghostfolio version. Doubt means n2. Pullfrog checks the label.
- **Lab gate at release.** The release tier is the highest tier merged since the
  last stable release. n0: stable release without RC or lab. n1: RC, then the
  common smoke on the empty lab only, on the exact RC digest: the candidate
  against Ghostfolio `latest`, a self-seeded synthetic fixture with one row per
  activity type, exact readback, second pass with zero writes. n2: RC, the smoke,
  plus only the scenarios of the changed area, named in the PR (Florent
  2026-12-17). The Golden lab runs only for a major Ghostfolio upgrade, a data
  migration or a state or journal format change. Reuse proof for an identical
  digest. Promote the qualified digest without a rebuild. A new Ghostfolio
  release triggers an n1 compatibility smoke, independent of connector releases;
  labs follow Ghostfolio `latest`. The shared release runner in Infra executes
  this gate.

## Working mode: fast-track

This mode replaces the global per-step ceremony. The invariants above still apply.

- **Spec first.** `openspec/specs/` describes current behavior. No behavior change
  without an OpenSpec change approved by the operator. When reality contradicts
  the spec, stop and report; never amend the spec silently.
- **OpenSpec to work items.** After approval, use one parent item and one
  implementation item that lists all tasks. Each task names its spec path,
  requirement, scenario, acceptance command and files. Tick tasks in
  `tasks.md` as their proof passes. Archive the change in the final
  implementation commit. Keep a separate item for an operation or decision.
- **Release.** A change that touches shipped code has a release item after
  implementation. Replay acceptance on `main`. Publish a semver tag only
  under the operator's GO. The image must be pullable and qualified before
  the parent closes. Repository Compose and README pins stay equal through
  `tests/test_image_pins.py`. Infra owns the production image channel.
- **Continue authorized work.** Continue through approved implementation,
  review and release preparation in the same session. Reuse the owning item
  and valid evidence. Split work for an independent deliverable, repository
  boundary or new authorization. Stable publication, production, financial
  writes and historical conversion retain their recorded GO.
- **Generated OpenSpec skills.** These rules override them.
  `openspec-apply-change` implements approved tasks in order. Continue while
  evidence and context remain sufficient. Hand off with a concrete reason.
  Change names use lowercase kebab-case. Validate a selected name before a
  shell command. Pass values from OpenSpec output as quoted arguments.
  Never read or write an `openspec/` symlink or a path outside that root.
- **Done.** Prove the owning item's outcome with its acceptance command.
  Reuse runtime evidence for the same artifact, inputs and environment.
  Offline work closes with offline proof. A live outcome requires observed
  live proof under its GO. No mandatory soak or daily-cycle count gates a release.
- **Tests:** offline pytest for adapter logic on synthetic or anonymized fixtures.
  No tests for contributor tooling, docs or CI. No full-suite rerun for prose edits.
- **Notes:** one closing note with evidence per item; no per-step findings.
- **Git:** one branch and one PR per change. Sub-items, steps and review fixes
  are commits in that PR; never open separate or stacked PRs for them.
- **Docs:** README and user docs required by the spec only. No new plan, review
  or contract files.
- **Subagents:** only on the operator's explicit request. The PR lifecycle uses
  no subagent: the implementing agent opens the PR, runs the shared merge gate
  `~/.agents/bin/pr-ship <n> --repo flowcool/ghostfolio-degiro-sync` (one call,
  never a `sleep` loop) and answers each comment.
  `pr-ship` applies the docs-only rule: a PR changing only `openspec/`, `docs/`
  or `*.md` files needs no reviewer evidence. A PR opened by Renovate also
  qualifies when GitHub confirms that Renovate authored every commit. Require
  Pullfrog review of the exact final head for every other PR. Keep the lab gate
  for major dependency or base-image changes. CodeRabbit is not used.
- **Ask the operator only for:** a DEGIRO fact missing from the spec, a real broker
  login, a Ghostfolio write, a scope change. One question at a time, in plain
  French, with your recommended answer.
- **Operation items.** An item labelled `operation` acts on real state (host, container,
  Ghostfolio, DEGIRO, journal, shared volume).
  Execute it only from the `Operation plan:` in its design, validated once by
  the operator: numbered phases, each with exact command, target, expected proof,
  authorization envelope, stop conditions and rollback. No plan: stop; an
  offline item labelled `operation-plan` writes it. Live steps run repository
  code only, versioned and tested, never a `tmp/` script; a missing tool is a
  code item first. A failed or uncertain step is `HORS CHEMIN`: record the
  evidence in the item and stop.

## Validation and delivery

See CONTRIBUTING.md for developer commands. Before committing code, run the full offline suite and core integrity; for every commit, check semantic diff, numstat and whitespace. Synthetic tests use disposable state without real vault, broker or production credentials.

Public bug reports and compatibility notices use GitHub Issues. Existing local work-tracker policy is supplied by the execution environment; do not publish private tracker IDs or paths.

For PR descriptions and merge execution, read `.github/pull_request_template.md`; merge with the shared `pr-ship` gate. Required CI and a completed Pullfrog review must cover the exact final head (see the review exemptions above). Review triggering is managed externally by maintainers; pending, skipped or rate-limited review is not evidence. Ignore CodeRabbit and the known sticky `pullfrog-approval` status; every other CI check must pass. Record the completed review URL and SHA before guarded merge. Source approval never authorizes production deployment or financial mutations.

Rollback source changes with an atomic Git revert. Preserve local journals and private captures. Runtime deployment, financial writes, cleanup and destructive recovery require the operator's explicit authorization.

## Shared Ghostfolio labs

Use the permanent lab authority in the global working agreement and the
canonical Infra lab runbook. It covers both labs, including test writes,
configuration and resets. Keep reservations, separate credentials, retained
proof, stop on uncertainty without automatic resend, and final stop verification.
Broker access, production, publication and removal of stack containers,
volumes, recovery copies or proof retain separate authority. One-shot test
containers are not proof: the agentvm daily `docker-oneshot-gc` removes them
after 24 h and keeps the newest per name family (Florent 2026-11-06). This scope overrides generic write-approval rules
for these two labs only.
