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

Carrier keys: `backlog:<id>`, `issue:<n>`, `pr:<n>`. Each equivalence edge
carries its rule:

| Rule | Edge |
|---|---|
| R1 `ISSUE_HANDOFF_BRANCH` | PR head ref `issue-agent/<n>` → issue n |
| R2 `EXPLICIT_CLOSING_REF` | "closes/fixes/resolves #n" |
| R3 `SUPERSESSION` | "successor of", "superseded by", "abgelöst durch", "ersetzt durch", "replaces" #n |
| R4 `DUPLICATE_TITLE` | identical normalized PR title (trailing "(vN)" and "(#n…)" removed) |
| R5 `BACKLOG_REFERENCE` | backlog notes cite #n, or a PR names the backlog id as "<ID>:" or "(<ID>)" |
| R6 `REVERT` | a merged revert PR joins the obligation of its targets and marks them reverted |

A plain mention such as "see #n" is a **dependency**, not an equivalence.

Anchor: the carrier with the highest precedence (backlog > issue > PR); among
equals, the oldest. The identity is `obl:` followed by the first 16 hex digits
of `sha256(anchor)`. It changes only when a carrier of higher precedence joins.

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
