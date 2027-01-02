<!--
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright 2026 Ingolf Lohmann. Contribution: Claude (Anthropic), Mirror node.
-->
# Canonical obligation inventory V1

Status: **read-only, derived view, not integrated.** Implementation:
`tools/qikvrt_obligation_inventory.py`. Tests:
`tests/test_qikvrt_obligation_inventory.py`. Basis: KPI baseline
`QIKVRT_KPI_BASELINE_AND_OBLIGATION_INVENTORY_20261224_V1` (#765, comment
8030764674) and the architecture decision of 2026-12-24 (12:10 CET).

## Principle

The existing carriers remain authoritative and are neither migrated nor written:

- `docs/QIKVRT_BACKLOG.json`
- GitHub issues
- pull requests
- executor receipts (`refs/qikvrt/megast-executor/control`)

The inventory is a reproducible derivation from them. It yields one causal
identity per obligation, with provenance, equivalences, dependencies, required
capability, derived status and claim.

It is **not** a control plane. It selects, claims, executes and writes nothing.
Integration into the backlog executor is done by that executor's admitted
writer.

## Identity resolution

Carrier keys: `backlog:<id>`, `issue:<n>`, `pr:<n>`. Each edge carries a
rule and a strength. Only edges of strength `STRONG`, `DIRECTED_SUCCESSION`,
`DIRECTED_REVERSAL` or `CHECK_REQUIRED` join carriers. A `CANDIDATE` edge
**never** joins: it stays an equivalence hypothesis
(`equivalence_candidates`) until additional causal evidence decides it. This
rules out transitive false merges through equal titles (review F2, 24.12.).

| Rule | Edge | Strength |
|---|---|---|
| R1 `ISSUE_HANDOFF_BRANCH` | PR head ref `issue-agent/<n>` → issue n | `STRONG` |
| R2 `EXPLICIT_CLOSING_REF` | "closes/fixes/resolves #n" | `CHECK_REQUIRED` (acceptance predicate) |
| R3 `SUPERSESSION` | "successor of", "superseded by", "abgelöst durch", "ersetzt durch", "replaces" #n | `DIRECTED_SUCCESSION` |
| R4 `DUPLICATE_TITLE` | identical normalized PR title | `CANDIDATE`, no merge |
| R5 `BACKLOG_REFERENCE` | backlog notes cite #n, or a PR names the backlog id | `CHECK_REQUIRED` (semantic check) |
| R6 `REVERT` | a merged revert PR marks its targets reverted | `DIRECTED_REVERSAL` |

A plain mention such as "see #n" is a **dependency**, not an equivalence.

Anchor: the carrier with the highest precedence (backlog > issue > PR); among
equals, the oldest. A **new** obligation gets the identity `obl:` followed by
the first 16 hex digits of `sha256(anchor)`.

**Persistent identity (review F1, 24.12.).** `derive --previous <inventory>`
uses the previous inventory as identity memory:

- A group whose carriers belong to exactly one previous identity keeps that
  identity, even when the anchor changes.
- **Merge:** the identity of the highest-precedence carrier is kept. The others
  are recorded as `MERGED`.
- **Split:** the part that holds the previous anchor keeps the identity. Every
  other part gets a new identity and a `SPLIT` record.
- **Retired:** a previous identity left without carriers is recorded as
  `RETIRED`.
- **Integrity:** a previous inventory in which one carrier belongs to two
  identities is refused (`HOLD`). Every run checks that identities are unique.

All steps are recorded in `identity_succession`. That makes claims, leases and
evidence bindable across the lifetime of an obligation.

## Status from evidence

| Status | Evidence |
|---|---|
| `EXECUTOR_RECEIPT_DONE` | the executor receipt of a backlog member is `DONE`; it is not yet checked against the acceptance predicate |
| `IMPLEMENTED_UNVERIFIED` | a member PR is merged and not reverted; **a merge is not fulfillment** |
| `IN_PROGRESS` | a member PR is open |
| `OPEN` | only open issues or backlog items |
| `MAINTAINED_DONE_WITHOUT_EVIDENCE` | only a backlog item marked `done`, with no carrier as evidence |
| `CLOSED_UNFULFILLED` | every member is closed, nothing merged, no receipt |

`VERIFIED` is never derived. It needs an independent effect verification bound
to the obligation's acceptance predicate, and no carrier records one today. The
fields `acceptance_predicate`, `independent_verification` and `estimate` are
part of the schema but remain `null` until a carrier supplies them.

## Lifecycle

| Bucket | Status |
|---|---|
| `ACTIVE` | `OPEN`, `IN_PROGRESS` |
| `AWAITING_VERIFICATION` | `IMPLEMENTED_UNVERIFIED`, `EXECUTOR_RECEIPT_DONE`, `MAINTAINED_DONE_WITHOUT_EVIDENCE` |
| `CLOSED_UNFULFILLED` | no effect: superseded, abandoned or closed without a merge |

Only `ACTIVE` counts as work still to be done. `AWAITING_VERIFICATION` is not
fulfilled until there is an independent verification against the acceptance
predicate.

## Verification queue

Each `AWAITING_VERIFICATION` obligation gets the **most demanding**
verification class that its evidence requires. Unknown effort is never treated
as low.

| Class | Condition | Initial prior (Principal, 24.12., **uncalibrated**) |
|---|---|---|
| `V1_QUALIFY_EXISTING_EVIDENCE` | an executor receipt exists | 1–5 min |
| `V2_DETERMINISTIC_READBACK` | merged changes touch only non-executable files | 5–15 min |
| `V3_REGRESSION_RERUN` | merged changes touch `tests/`; the test modules are the **shared evidence key** | 15–60 min |
| `V4_INTEGRATION_TEST` | executable code changed without a test change | 1–4 h |
| `V5_PRODUCTIVE_EFFECT` | workflows or runtime changed, or a capability outside the session | capability-dependent |
| `V0_ACCEPTANCE_PREDICATE_MISSING` | maintained `done` without any evidence | unknown |
| `VX_UNCLASSIFIED` | the change set is not fully known | unknown |

Change sets come from the merge or squash commit (`merge_commit_sha`)
compared with its first parent, read from the local clone only. A revert
removes a PR's changes from consideration. One qualified test run can serve
several obligations, provided each test module is mapped to its obligations
explicitly.

## Progress timestamps

`first_observed_at` is the oldest creation date among an obligation's
carriers. Four more fields exist in the schema, but no carrier supplies them
yet; they are to be derived from the event ledger:

- `last_attempt_at`
- `last_verified_progress_at`
- `blocked_since`
- `next_reassessment_at`

A repeated observation never sets `last_verified_progress_at`.

## KPIs

- `obligation_inventory_coverage`: share of obligations that have a backlog carrier.
- `duplicate_execution_rate`: share of obligations with PRs that have more than one PR carrier.
- `claim_coverage`: share of active obligations with an exclusive claim from the executor control state.
- `evidence_status_consistency`: agreement between maintained backlog status and derived status.
- `activation_provenance_coverage`: always 0 for now, because no carrier records an activation origin. The account name is not accepted as provenance.
- `critical_capability_coverage`: share of active obligations whose capability is admitted.

## Storm guards

- **Collection:** one pass over list endpoints only. No comment endpoints per
  PR, so a supersession stated only in a comment is not captured.
- **Unchanged result:** `derive --previous <inventory>` compares the
  `semantic_digest`. If it is unchanged, the command reports
  `changed: false` and writes nothing.
- **No trigger:** there is no workflow and no schedule. A repeated observation
  creates no new obligation.
