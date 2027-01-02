**Record status: LAST VERIFIED PASS — exact branch/PR #746 head `eacc5b4a9925608faa8ac2cfc33a4073835a8c82` passed the three Mathlib-extension checks in workflow [#53141434644](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/53141434644) (2027-01-01). PR #746 was subsequently merged on 2027-01-02 (merge commit `1ba7883793837852debd3f12b2f734efff57a435`). Scope remains limited to the Mathlib extension; separate general repository CI failed and no repository-wide PASS or required merge gate is claimed.**


This record is the repository's prominent, auditable statement of what has and has not been demonstrated for the Mathlib spacetime extension. It is not a self-certification of universal scientific or ontological truth.

## Normative rule

Every claim in the formalization must be identified as one of:

1. **Kernel-checked theorem** — Lean's kernel accepts the proof relative to the imported declarations and axioms.
2. **Formalized model statement** — a theorem whose scope is the definitions and assumptions encoded in Lean.
3. **Open formal obligation** — a required step not yet proved; it must not be represented as established.
4. **Interpretive claim** — a philosophical, ontological, or empirical interpretation, not a theorem merely because related mathematics is proved.

No evidence label changes the truth status of a proposition. No Lean proof alone establishes empirical truth, model completeness, or universal ontological applicability. “Monotone expansion” remains unproved until its state space, order, transition relation, and monotonicity proposition are specified and proved.

## Machine-enforced controls

The Mathlib extension contains:

- `evidence-status.json`: machine-readable status ledger;
- `RealVolumeLaw.lean`: Lean declarations for the classifications;
- `AxiomAudit.lean`: `#print axioms` audit of the classifications and named mathematical declarations;
- `scripts/check_evidence_policy.py`: CI check cross-checking the ledger, Lean declarations, audit coverage, README boundary, and absence of `sorry`, `admit`, and project-level `axiom` declarations;
- `.github/workflows/spacetime-mathlib.yml`: runs the policy check before the pinned Lean/Mathlib build and axiom audit.

The check is scoped to `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1`; it is not a claim that every file or every workflow in the entire repository has been exhaustively proved compliant.

## Current evidence ledger

| Claim | Classification | Meaning |
|---|---|---|
| Positive-real scalar scale injectivity | `kernelChecked` | A Lean theorem exists and is included in the axiom audit. |
| Smooth geometric/measure bridge | `openFormalObligation` | Not established by the scalar result. |
| Poisson normalization and moments | `openFormalObligation` | Not established by the scalar result; separate proof work remains. |
| Universal ontological applicability | `interpretiveClaim` | Not a theorem of this formalization. |

The authoritative machine-readable classifications are in `evidence-status.json`. The Lean axiom audit, not the label alone, is the evidence about dependencies.

## Verification record

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (draft; not merged at time of verification)
- Policy branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `065ad950c541ab8fbf862ad39601e3ddb44459e3`
- Successful workflow: [Spacetime Mathlib extension run #43013144965](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43013144965)
- The single job `mathlib-build-and-axiom-audit` completed successfully. Its individual steps show:
  1. **Evidence policy check — success.**
  2. **Pinned Lean toolchain and dependency installation — success.**
  3. **Lean/Mathlib build — success** (`Build completed successfully.`).
  4. **Axiom audit — success** (`audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound]`).
- The four evidence metadata declarations were each reported as having no axiom dependencies. The three mathematical declarations were reported with the allowlisted dependencies `propext`, `Classical.choice`, and `Quot.sound`.
- This resolves the earlier audit failure caused by generated inductive support declarations: the evidence labels now use string-backed categories, and the axiom-audit tool accepted all 33 declarations in the audited package.
- A separate general workflow, [QIKVRT CI run #43013144967](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43013144967), failed at `Enforce terminal tested-fixpoint disposition`; its preceding full compile, launcher, protocol, handler, security and TCP/IP tests passed. This separate workflow is not one of the three Mathlib-extension acceptance checks above and is not represented as passing.
- Earlier failed audit run: [#43012119174](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43012119174), on the prior commit, rejected generated `EvidenceStatus` support declarations. It is retained here as historical failure evidence, not hidden.
- **Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` covered by this workflow. This is not a repository-wide proof of compliance.

The three acceptance checks were completed successfully on the same exact commit and in the same workflow run. The PASS designation above records that bounded CI result; it does not certify empirical claims, completeness of the physical model, or universal ontological applicability.

## Governance limitation

This record and CI checks make the policy inspectable and testable. They do not, by themselves, configure GitHub branch protection, prevent an authorized administrator from bypassing checks, or compel third parties to accept the conclusions. Required status checks and bypass policy must be configured in repository settings by an authorized maintainer.

## Latest exact-head verification — 2026-11-11

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `99a293e1bce94f57eb82020009775b4137e9c3ba`
- Root tree: `f17e3256a9d660531b473c2be5bd247440bd8f53`
- Successful workflow: [Spacetime Mathlib extension run #43016983959](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43016983959)
- Job: `mathlib-build-and-axiom-audit` — success. The job and its logs were inspected.
- **Evidence policy check — success.** The log reports: “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned toolchain/dependencies — success.** Lean `v4.19.0`; Mathlib checked out at `c44e0c8ee63ca166450922a373c7409c5d26b00b`; the Lean action is pinned to commit `bd5cb0b830eda614ce3fc186d8429b9409b16c47` (v1.7.0).
- **Lean/Mathlib build — success.** The job log reports `Build completed successfully.`
- **Axiom audit — success.** The audit reports 33 declarations under `QIKVRTSpacetimeBridgeMathlib`, all within `[propext, Classical.choice, Quot.sound]`; the audit command completed successfully.
- The workflow executes the policy check, pinned Lean/Mathlib build, and axiom audit in the same job on this exact commit. All three acceptance checks therefore pass together on `99a293e1bce94f57eb82020009775b4137e9c3ba`.

### Separate repository-wide CI status (not part of the three Mathlib checks)
- [QIKVRT CI run #43016983665](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43016983665), also on `99a293e1bce94f57eb82020009775b4137e9c3ba`, failed in its general test job at `tools/qikvrt_integrity.py verify`: “BLOCK repository manifest differs from deterministic regeneration.”
- The diagnostic identifies an added `EVIDENCE_COMPLIANCE.md` entry and changed manifest records for `README.md`, `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/QIKVRTSpacetimeBridgeMathlib/RealVolumeLaw.lean`, and `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/README.md`. The terminal tested-fixpoint disposition consequently failed.
- This separate repository-integrity failure is not one of the three checks in `spacetime-mathlib.yml`; it is recorded transparently and is **not** represented as passing. No repository-wide PASS is claimed.

The PASS designation remains strictly limited to the Mathlib extension paths and declarations exercised by this workflow. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Latest exact-head verification — 2026-11-12

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `89653507bf8d6d6da28cf3a80dc6ee9cdd6b83ae`
- Root tree: `f7d84d99379b68cd8960e8994d2353b9a09e6dc8`
- Successful workflow: [Spacetime Mathlib extension run #43215557270](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43215557270)
- Job: `mathlib-build-and-axiom-audit` (job ID `131173762344`) — success. The job steps and full log were inspected; the workflow checked out the exact commit above.
- **Evidence policy check — success.** Log: “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned Lean toolchain and dependency installation — success.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** Log: `Build completed successfully.`
- **Axiom audit — success.** Log: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` The audit command completed successfully.
- The policy check, pinned build, and axiom audit all ran in the same job on this same exact commit. The three requested acceptance checks therefore pass together on `89653507bf8d6d6da28cf3a80dc6ee9cdd6b83ae`.

### Separate repository-wide CI status on this commit

- [QIKVRT CI run #43215557245](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43215557245) failed in job `test`. The full compile, launcher, protocol, handler, security, and TCP/IP tests passed, but `tools/qikvrt_integrity.py verify` reported: `BLOCK repository manifest differs from deterministic regeneration`.
- The log reports `added=["EVIDENCE_COMPLIANCE.md"]` and stale stored manifest records for `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/QIKVRTSpacetimeBridgeMathlib/RealVolumeLaw.lean` and `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/README.md`. The terminal tested-fixpoint disposition then failed. This is a separate repository-integrity issue, not one of the three Mathlib-extension checks; it is not represented as passing.
- **Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by this workflow. This does not establish repository-wide compliance.

The PASS designation is limited to the Mathlib extension. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Proof-preservation contract for autonomous execution and context transitions (2026-11-14)

**Purpose:** Preserve the exact logical obligations behind the Owner's completed
operational specification across ChatGPT context switches, repository writers,
CI runners, and native runtime restarts. This section is a proof-obligation
register, **not** a claim that the obligations below have been discharged by
the Lean kernel.

**Authority and scope:** `ingolf-lohmann/qik-vrt` only. The already established
Mathlib proof and axiom-audit evidence above remains scoped to its exact commit;
changing this document does not extend that proof to the new commit.

### Abstract transition system to formalize in Lean

Define a state `S` with a finite or otherwise well-founded set of persistent
work units, immutable evidence references, a repository exact HEAD/TREE,
exclusive writer identity and fencing epoch, admitted capabilities, durable
continuation receipts, effect receipts, and independent readback observations.
Define `Step : S → S → Prop`, `Crash : S → S → Prop`, and
`Recover : S → S → Prop` with explicitly specified atomicity and durability
assumptions. Separate **requested**, **prepared**, **executed**,
**independently acknowledged**, and **closed** states.

Required properties (formal statements must be fixed before proofs):

1. **Safety / no false completion.** For every reachable state and work unit,
   `Closed(w)` implies an admitted execution receipt, independently matched
   effect/readback evidence for the same work unit and exact version, and
   satisfied governance/CI/host gates. A stored instruction, issue, PR, or
   D1 observation alone cannot satisfy this implication.
2. **Single writer / fencing.** No two conflicting effects may be committed
   under the same admitted writer epoch; any stale or mismatched epoch is
   rejected. This requires an explicit atomic compare-and-swap or equivalent
   serialization assumption at the authoritative effect boundary.
3. **Crash-safe continuation.** For every durable active work unit, a crash
   followed by recovery reconstructs either its unique next idempotent step
   or an explicit blocked state with a recoverable dependency; a context
   switch cannot silently turn `Active` into `Closed`.
4. **Replay safety.** Re-execution of an admitted idempotency key cannot
   produce a second distinct externally visible effect. Distinguish
   at-least-once dispatch from exactly-once *effect* semantics; the latter
   requires downstream deduplication or transactional acknowledgment.
5. **Version binding.** An effect receipt for one HEAD/TREE, work-unit
   revision, or fencing epoch cannot discharge an obligation for another.
6. **Dependency and priority discipline.** A work unit is eligible only if
   its dependencies and writer gate are satisfied. P0 preempts P1–P4,
   except where a higher-priority unit is blocked; fair scheduling among
   eligible equal-priority units requires an explicit fairness assumption.7. **Conditional progress.** Under stated assumptions of recurring scheduler
   activation, durable storage, eventually available admitted capabilities,
   and eventual completion of external dependencies, every continuously
   eligible work unit eventually progresses to a verified fixed point.
   **Unconditional liveness is not derivable** when CI approval, Site editor,
   original host, Mesh endpoint, or third-party acknowledgment is unavailable.

### Required refinement / traceability

For each property, retain a stable specification identifier, exact Lean
declaration path, theorem statement, imported axiom audit, toolchain and
dependency pin, Exact-HEAD/TREE, successful CI run and job IDs, executable
negative/crash-restart/replay tests, and a mapping to the concrete repository
and original-host state transitions. Mark any missing link **OPEN**.

A successful Lean kernel check proves only the encoded proposition relative
to its axioms and imports. Proving that the concrete Python, GitHub Actions,
REST, EMP and EAP implementation refines the Lean transition system requires
a separate, reviewable refinement argument and executable evidence. Neither
kernel acceptance nor a test suite by itself proves the whole production
system correct.

**Current disposition:** The seven obligations above are specified here as
proof targets; **no new Lean theorem, kernel acceptance, refinement proof,
repository-wide CI pass, deployment, or EFFECT_ACK_DONE is asserted** by this
documentation change. Preserve all earlier exact-commit evidence unchanged.
Regenerate repository integrity artifacts only using the canonical generator
after all tracked changes and cache coverage updates, then independently
verify the resulting exact HEAD.


## Latest exact-head verification — 2026-11-14 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `29d28da357644c45d1b7224e813eed5faac7f286`
- Root tree: `eeecac5a834ea427c4e970ed7b7b30420923426b`
- Successful workflow: [Spacetime Mathlib extension run #43587000856](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43587000856)
- Job: `mathlib-build-and-axiom-audit` (job ID `132423549565`) — success. The job steps and decoded log were inspected; the run's `head_sha` equals the exact commit above.
- **Evidence policy check — success.** The job step `Enforce repository evidence policy` completed successfully. Log: “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned Lean toolchain and dependency installation — success.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`. The Lean action is pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** The build log reports `Build completed successfully.`
- **Axiom audit — success.** The log reports: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` The audit command completed successfully.
- The evidence-policy step, pinned Lean/Mathlib build, and Axiom-Audit step all completed successfully in this same job and workflow run on the same exact commit, `29d28da357644c45d1b7224e813eed5faac7f286`.
- **Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result.

### Separate repository-wide CI status on this commit

- [QIKVRT CI run #43587000803](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43587000803), also on `29d28da357644c45d1b7224e813eed5faac7f286`, failed in job `test`.
- The full compile, launcher, protocol, handler, security and TCP/IP test step succeeded. The subsequent `tools/qikvrt_integrity.py verify` step failed with `BLOCK repository manifest differs from deterministic regeneration`.
- The log reports `added=["EVIDENCE_COMPLIANCE.md"]` and stale manifest records for `README.md`, `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/QIKVRTSpacetimeBridgeMathlib/RealVolumeLaw.lean`, and `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/README.md`. The terminal tested-fixpoint disposition consequently failed.
- This repository-integrity failure is separate from the three Mathlib-extension acceptance checks above and is not represented as passing. The canonical generator requires a complete checkout and verification; no manifest values were edited manually.

The PASS designation is limited to the Mathlib extension. It does not prove empirical truth, universal ontology, complete physical-model validity, repository-wide compliance, GitHub branch protection, or acceptance by third parties.


## Latest exact-head verification — 2026-11-14 (read-back 2026-11-15)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `34d458e51bb5ed8afcb45666c37e5960cd6cf0e3`
- Root tree: `9c80444bccdf1c904387c98e9dbebbada19865ac`
- Successful workflow: [Spacetime Mathlib extension run #43597007476](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43597007476)
- Job: `mathlib-build-and-axiom-audit` (job ID `132453558282`) — success. GitHub's workflow-run `head_sha`, PR #746's current `head.sha`, and the job's checked-out branch all identify this exact branch revision.
- **Evidence policy check — success.** The job step `Enforce repository evidence policy` completed successfully. Log: “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned Lean toolchain and dependency installation — success.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** The job log reports `Build completed successfully.`
- **Axiom audit — success.** The log reports: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` The audit command completed successfully.
- The evidence-policy step, pinned Lean/Mathlib build, and Axiom-Audit step all completed successfully in the same job and workflow run on the same exact commit, `34d458e51bb5ed8afcb45666c37e5960cd6cf0e3`.

### Separate repository-wide CI status on this commit

- [QIKVRT CI run #43597007436](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43597007436), also on `34d458e51bb5ed8afcb45666c37e5960cd6cf0e3`, failed in job `test`.
- The full compile, launcher, protocol, handler, security and TCP/IP test step succeeded. The subsequent `tools/qikvrt_integrity.py verify` step failed with `BLOCK repository manifest differs from deterministic regeneration`.
- The log reports `added=["EVIDENCE_COMPLIANCE.md"]` and changed manifest records for `README.md`, `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/QIKVRTSpacetimeBridgeMathlib/RealVolumeLaw.lean`, and `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/README.md`. The terminal tested-fixpoint disposition consequently failed.
- The separate integrity-repair candidate run [#43597006182](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43597006182) failed and returned no jobs in the available job read-back; no successful repair is claimed.
- This repository-integrity failure is separate from the three Mathlib-extension acceptance checks above and is not represented as passing. The canonical generator was not run in a complete checkout during this verification; no manifest values were edited manually.
**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Latest exact-head verification — 2026-11-16 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `6183bc01bcaed807c5415327c09f2091ccf0d4cd`
- Root tree: `adb93c27c7d64fcb153337bb8c4ff52871de17be`
- Successful workflow: [Spacetime Mathlib extension run #43713646251](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43713646251)
- Job: `mathlib-build-and-axiom-audit` (job ID `132810414505`) — success. GitHub's run `head_sha`, the PR #746 `head.sha`, the checked-out branch revision in the job log, and the commit reported by `git log -1 --format=%H` all identify the exact commit above.
- **Evidence policy check — success.** Step `Enforce repository evidence policy` completed successfully. Log: “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned Lean toolchain and dependency installation — success.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** Job log: `Build completed successfully.`
- **Axiom audit — success.** Job log: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` The audit command completed successfully.
- The evidence-policy check, pinned Lean/Mathlib build, and Axiom-Audit all completed successfully in the same job and workflow run on the same exact commit, `6183bc01bcaed807c5415327c09f2091ccf0d4cd`.

### Separate repository-wide CI status on this commit

- [QIKVRT CI run #43713646221](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43713646221), also on `6183bc01bcaed807c5415327c09f2091ccf0d4cd`, failed in job `test`.
- The “Full compile, launcher, protocol, handler, security and TCP/IP tests” step succeeded. The terminal tested-fixpoint disposition failed after `tools/qikvrt_integrity.py verify` reported `BLOCK repository manifest differs from deterministic regeneration`; the log reports `added=["EVIDENCE_COMPLIANCE.md"]`.
- The separate integrity-repair candidate [run #43713644951](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43713644951) also failed and exposed no jobs in the available job read-back. No repository-wide repair or PASS is claimed.
- This repository-integrity failure is separate from the three Mathlib-extension acceptance checks above and is not represented as passing.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Latest exact-head verification — 2026-11-17 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `a25b4d916d04a33499db92093b5300c2a80b4f4b`
- Root tree: `8ab2a252dffc002831f4ad4aaebd2420e415b15f`
- Successful workflow: [Spacetime Mathlib extension run #43871501386](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43871501386)
- Job: `mathlib-build-and-axiom-audit` (job ID `133313593877`) — success. GitHub's workflow-run `head_sha`, the PR #746 head, the branch ref, and the job log's `git log -1 --format=%H` all identify the exact commit above.
- **Evidence policy check — success.** Step `Enforce repository evidence policy` completed successfully. Log: “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned Lean toolchain and dependency installation — success.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** Job log: `Build completed successfully.`
- **Axiom audit — success.** Job log: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` The audit command completed successfully.
- The policy check, pinned Lean/Mathlib build, and axiom audit all completed successfully in this same job and workflow run on the same exact commit, `a25b4d916d04a33499db92093b5300c2a80b4f4b`.

### Separate repository-wide CI status on this commit

- [QIKVRT CI run #43871501301](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/43871501301), also on `a25b4d916d04a33499db92093b5300c2a80b4f4b`, failed in job `test`.
- The 12 integrity unit tests passed. The subsequent `tools/qikvrt_integrity.py verify` failed with `BLOCK repository manifest differs from deterministic regeneration`.
- The log reports `added=["EVIDENCE_COMPLIANCE.md"]`, and changed manifest records for `README.md`, `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/QIKVRTSpacetimeBridgeMathlib/RealVolumeLaw.lean`, and `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/README.md`. The terminal fixpoint disposition consequently failed. This is a separate repository-integrity failure and is not represented as passing.
- No manifest values were edited manually; a safe repair still requires the canonical generator on a complete checkout and independent verification.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

## Latest exact-head verification — 2026-11-18 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `b6a027b48e3a323b75006fb7f6120c7f919389ba`
- Root tree: `ff0627d5a4296874fd44b95c54e61ae9c9c6b4b6`
- Successful workflow: [Spacetime Mathlib extension run #44082221909](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44082221909)
- Job: `mathlib-build-and-axiom-audit` (job ID `134035412955`) — success. The GitHub run `head_sha`, PR #746 `head.sha`, and job checkout all identify the exact commit above; the log's `git log -1 --format=%H` also reports this SHA.
- **Evidence policy check — success.** The job ran `python3 formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/scripts/check_evidence_policy.py`; log: “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned Lean toolchain and dependency installation — success.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; the `leanprover/lean-action` action is pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** Job log: `Build completed successfully.`
- **Axiom audit — success.** Job log: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` The audit command completed successfully.
- The evidence-policy check, pinned Lean/Mathlib build, and Axiom-Audit all completed successfully in the same job and workflow run on the same exact commit, `b6a027b48e3a323b75006fb7f6120c7f919389ba`.

### Separate repository-wide CI status on this commit

- [QIKVRT CI run #44082221667](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44082221667), also on `b6a027b48e3a323b75006fb7f6120c7f919389ba`, failed in job `test`.
- The full compile, launcher, protocol, handler, security and TCP/IP test step succeeded. The subsequent `tools/qikvrt_integrity.py verify` failed with `BLOCK repository manifest differs from deterministic regeneration`.
- The manifest diagnostic reports `added=["EVIDENCE_COMPLIANCE.md"]`; the terminal tested-fixpoint disposition then failed because the integrity gate did not pass.
- The separate integrity-repair candidate [run #44082217072](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44082217072) failed and exposed no jobs in the available job read-back; no successful repair is claimed.
- This repository-integrity failure is separate from the three Mathlib-extension acceptance checks above and is not represented as passing. No manifest values were edited manually; a safe regeneration still requires the canonical generator on a complete checkout and independent verification.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.



## Latest exact-head verification — 2026-11-19 (PR #746)
- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `b7b9756173a180f3341524a669b4e4305082434b`
- Successful workflow: [Spacetime Mathlib extension run #44305494924](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44305494924)
- Job: `mathlib-build-and-axiom-audit` (job ID `134805855924`) — success. The PR head SHA, run `head_sha`, checkout ref, and log `git log -1 --format=%H` identify the same commit.
- **Evidence policy check — success.** The job step `Enforce repository evidence policy` completed successfully; log: “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned Lean toolchain and dependency installation — success.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** The decoded job log reports `Build completed successfully.`.
- **Axiom audit — success.** The log reports `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].
- All three acceptance checks passed in the same job and workflow on the exact commit `b7b9756173a180f3341524a669b4e4305082434b`.

### Separate repository-wide CI status on this commit


- [QIKVRT CI run #44305494966](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44305494966) on the same commit failed in job `test` at the terminal tested-fixpoint disposition.
- The full compile, launcher, protocol, handler, security, and TCP/IP test step succeeded; all 12 integrity unit tests also passed.
- `tools/qikvrt_integrity.py verify` then failed with `BLOCK repository manifest differs from deterministic regeneration`. The diagnostic reports `added=["EVIDENCE_COMPLIANCE.md"]` and stale manifest entries for `README.md`, `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/QIKVRTSpacetimeBridgeMathlib/RealVolumeLaw.lean`, and `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/README.md`. The terminal disposition failed because the integrity gate failed.
- The repair-candidate workflow [#44305492093](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44305492093) failed and returned no jobs in the available read-back; no successful repair is claimed. Manifest values were not manually edited.
- This failure is separate from the three Mathlib-extension acceptance checks above and is not represented as passing.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Latest exact-head verification — 2026-11-20 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `0346a621a87a07c97f19cb52955270b83b6b691c`
- Successful workflow: [Spacetime Mathlib extension run #44526748393](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44526748393)
- Job: `mathlib-build-and-axiom-audit` (job ID `135569223210`) — success. PR #746 `head.sha`, run `head_sha`, and job checkout identify the same commit.
- **Evidence policy check — success.** The job ran `python3 formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/scripts/check_evidence_policy.py`; the log reports “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned Lean toolchain and dependency installation — success.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** The decoded job log reports `Build completed successfully.`
- **Axiom audit — success.** Log: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit completed successfully in the same workflow job on the exact commit `0346a621a87a07c97f19cb52955270b83b6b691c`.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Latest exact-head verification — 2026-11-21 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `33bb8d405edecc99b811d73b8acef0afc471ad99`
- Successful workflow: [Spacetime Mathlib extension run #44734567364](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44734567364)
- Job: `mathlib-build-and-axiom-audit` (job ID `136282584586`) — success. The PR head SHA, run head SHA, branch checkout, and `git log -1 --format=%H` all identify the same commit. The decoded job log was inspected.
- **Evidence policy check — success.** The log reports: “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned toolchain and dependency resolution — success.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47` (v1.7.0).
- **Lean/Mathlib build — success.** The log reports `Build completed successfully.` and the build action concludes successfully.
- **Axiom audit — success.** The log reports 33 declarations under `QIKVRTSpacetimeBridgeMathlib`, all within the allowlist `propext`, `Classical.choice`, and `Quot.sound`; it ends with `axiom-audit completed successfully`.
- The policy check, pinned build, and axiom audit all passed in the same job and workflow run on exact commit `33bb8d405edecc99b811d73b8acef0afc471ad99`.

### Separate repository-wide CI status on this commit


- [QIKVRT CI run #44734567360](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44734567360) failed in job `test` at `Enforce terminal tested-fixpoint disposition`. The full compile, launcher, protocol, handler, security, and TCP/IP tests passed; the integrity verifier failed.
- `tools/qikvrt_integrity.py verify` reported `BLOCK repository manifest differs from deterministic regeneration`, with `added=["EVIDENCE_COMPLIANCE.md"]` and changed manifest records for `README.md`, `RealVolumeLaw.lean`, and the Mathlib README. The terminal disposition then failed because `FULL_TEST_OUTCOME=failure`.
- No manifest values were edited manually. Safe regeneration remains blocked until the canonical integrity generator can be run on a complete checkout and independently verified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Latest exact-head verification — 2026-11-21 (PR #746; read-back 2026-11-22)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `5cab850078ea67de33443f8457df5077e32b5eb6`
- Successful workflow: [Spacetime Mathlib extension run #44902592175](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44902592175)
- Job: `mathlib-build-and-axiom-audit` (job ID `136841421436`) — success; all seven job steps completed successfully. The PR head, run checkout ref, and `git log -1 --format=%H` identify the same exact commit.
- **Evidence policy check — success.** The log reports “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned toolchain and dependency resolution — success.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** The job log reports `Build completed successfully.` and the build action concluded successfully.
- **Axiom audit — success.** The log reports 33 declarations under `QIKVRTSpacetimeBridgeMathlib`, all within the allowlist `propext`, `Classical.choice`, `Quot.sound`; it ends with `axiom-audit completed successfully`.
- The policy check, pinned build, and axiom audit all passed in the same workflow job on the exact commit `5cab850078ea67de33443f8457df5077e32b5eb6`.
### Separate repository-wide CI status on this commit

- [QIKVRT CI run #44902592192](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44902592192) failed in job `test` at `Enforce terminal tested-fixpoint disposition`.
- Compile, launcher, protocol, handler, security, and TCP/IP tests passed; all 12 integrity unit tests passed.
- `tools/qikvrt_integrity.py verify` failed with `BLOCK repository manifest differs from deterministic regeneration`: `added=["EVIDENCE_COMPLIANCE.md"]`, with stale manifest records for `README.md`, `RealVolumeLaw.lean`, and the Mathlib README. The terminal disposition then failed with `FULL_TEST_OUTCOME=failure`.
- Repair-candidate workflow [#44902590956](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/44902590956) failed and yielded no jobs in the available read-back; no successful repair is claimed. Manifest values were not manually edited.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Latest exact-head verification — 2026-11-23 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `ab2e08f302d26230b87bc56d31bf138bea876726`
- Successful workflow: [Spacetime Mathlib extension run #45023968110](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45023968110)
- Job: `mathlib-build-and-axiom-audit` (job ID `137212795460`) — success. PR head SHA, workflow run head SHA, and checkout `git rev-parse`/`git log -1` all identify this exact commit.
- **Evidence policy check — success.** The log reports: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependency resolution — success.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** Log: `Build completed successfully.`
- **Axiom audit — success.** The audit inspected 33 declarations under `QIKVRTSpacetimeBridgeMathlib`; dependencies are within `propext`, `Classical.choice`, `Quot.sound`. Log ends with `axiom-audit completed successfully`.
- The three requested checks all passed in the same job/run on this exact commit.

### Separate general repository CI on this commit (not part of the three checks)


- [QIKVRT CI run #45023968113](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45023968113) failed in job `test` at `Enforce terminal tested-fixpoint disposition`.
- The full compile/launcher/protocol/handler/security/TCP/IP step and 12 integrity unit tests passed; `tools/qikvrt_integrity.py verify` failed with `BLOCK repository manifest differs from deterministic regeneration`.
- The diagnostics: `added=["EVIDENCE_COMPLIANCE.md"]`; changed records include `README.md`, `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/QIKVRTSpacetimeBridgeMathlib/RealVolumeLaw.lean`, and the Mathlib README. The final disposition failed because `FULL_TEST_OUTCOME=failure`.
- This is separate from the three Mathlib checks; no repository-wide PASS is claimed. Manifest values were not edited manually.

**Scope:** PASS is limited to the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. It does not establish empirical truth, universal ontology, complete physical-model validity, repository-wide compliance, branch protection, or third-party acceptance.

**Follow-up:** this record update itself creates a new PR head; its exact-head CI must be checked separately. This section does not claim that the documentation commit has already passed CI.


## Latest exact-head verification — 2026-11-24 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `dbde9c9e5a9982a3743197876a6db476ec594d24`
- Successful workflow: [Spacetime Mathlib extension run #45177156662](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45177156662)
- Job: `mathlib-build-and-axiom-audit` (job ID `137701271814`) — success. The workflow run's `head_sha`, PR #746 head, branch ref, and the job log's `git log -1 --format=%H` all identify the same exact commit.
- **Evidence policy check — success.** The job step `Enforce repository evidence policy` completed successfully. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependency installation — success.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** The decoded job log reports `Build completed successfully.`
- **Axiom audit — success.** The log reports: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The evidence-policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same job and workflow run on exact commit `dbde9c9e5a9982a3743197876a6db476ec594d24`.

### Separate repository-wide CI status on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #45177156605](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45177156605) failed in job `test` (job ID `137701271812`) at `Enforce terminal tested-fixpoint disposition`.
- The full compile, launcher, protocol, handler, security, and TCP/IP test step succeeded; all 12 integrity unit tests passed.
- `tools/qikvrt_integrity.py verify` failed with `BLOCK repository manifest differs from deterministic regeneration`. The diagnostic reports `added=["EVIDENCE_COMPLIANCE.md"]`, `removed=[]`, and changed records for `README.md`, `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/QIKVRTSpacetimeBridgeMathlib/RealVolumeLaw.lean`, and `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/README.md`. The terminal disposition failed with `FULL_TEST_OUTCOME=failure`; the downstream publication/deployment jobs were skipped.
- Repair-candidate workflow [#45177153330](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45177153330) failed and returned no jobs in the available read-back; no successful repair is claimed.
- This separate repository-integrity failure is not one of the three Mathlib-extension acceptance checks and is not represented as passing. No manifest values were edited manually; safe regeneration still requires the canonical generator on a complete checkout and independent verification.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Latest exact-head verification — 2026-11-24 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `078d4f9f0bafcde638888a3d3a1f57c61860b3c2`
- Successful workflow: [Spacetime Mathlib extension run #45398901090](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45398901090)
- Job: `mathlib-build-and-axiom-audit` (job ID `138462001686`) — success. The workflow run `head_sha`, PR #746 head, branch ref, and the job log's `git log -1 --format=%H` all identify this exact commit.
- **Evidence policy check — success.** The job step `Enforce repository evidence policy` completed successfully; log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependency resolution — success.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** The decoded job log reports `Build completed successfully.`
- **Axiom audit — success.** The log reports: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The evidence-policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same job and workflow run on exact commit `078d4f9f0bafcde638888a3d3a1f57c61860b3c2`.

### Separate repository-wide CI status on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #45398901129](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45398901129) failed in job `test` (job ID `138462001764`) at `Enforce terminal tested-fixpoint disposition`.
- The full compile, launcher, protocol, handler, security, and TCP/IP test step succeeded; all 12 integrity unit tests passed.- `tools/qikvrt_integrity.py verify` failed with `BLOCK repository manifest differs from deterministic regeneration`. The diagnostic reports `added=["EVIDENCE_COMPLIANCE.md"]`, `removed=[]`, and changed records for `.github/workflows/qikvrt_devops_ring_integrity_repair_candidate.yml`, `README.md`, `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/QIKVRTSpacetimeBridgeMathlib/RealVolumeLaw.lean`, and `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/README.md`. The terminal disposition failed with `FULL_TEST_OUTCOME=failure`; downstream release/deployment jobs were skipped.
- Repair-candidate run [#45398409239](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45398409239), on the parent commit, failed without exposing jobs. Inspection found literal backslash-`n` sequences embedded in the repair workflow's YAML path list and shell lease block. Those line breaks were corrected in commit `078d4f9f0bafcde638888a3d3a1f57c61860b3c2`; no successful manifest regeneration is claimed yet.
- This separate repository-integrity failure is not one of the three Mathlib-extension acceptance checks and is not represented as passing. No manifest values were edited manually; regeneration must use the canonical generator on a complete checkout and pass its verification.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Deterministic repository manifest regeneration — 2026-11-24

- Repair workflow: [QIKVRT DevOps ring integrity repair candidate run #45399706326](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45399706326)
- Job: `regenerate-candidate` (job ID `138464761841`) — success; all job steps completed successfully.
- The job checked out exact parent head `f6cf45d3b94de0ada4d8434fb60d39870065ced4`, ran `tests.test_qikvrt_devops_ring` (9 tests, all passed), then ran the canonical `tools/qikvrt_integrity.py generate` and `tools/qikvrt_integrity.py verify` commands successfully.
- The workflow verified the remote branch still matched the exact expected parent head, then performed a non-forced push. GitHub accepted generated commit `6873ce92413b9a9e17a6a81f0ee15330364f0734` on this same PR branch.
- The generated commit changes only the integrity trio: `REPOSITORY_FILE_MANIFEST.json`, `SHA256SUMS.txt`, and `REPOSITORY_FILE_MANIFEST.json.sha256`. The regenerated index now covers `EVIDENCE_COMPLIANCE.md` and the updated README, Mathlib source/README, and repair-workflow file digests.
- No manifest values were edited manually. This is a deterministic integrity-metadata regeneration, not a repository-wide proof of semantic correctness.
- The generated commit `6873ce9...` is a new PR head. The three Mathlib acceptance checks have **not yet** been verified on that exact SHA; no PASS is claimed for it in this section.
- PR #740 remains unchanged; its changed-file list does not include `.github/workflows/qikvrt_devops_ring_integrity_repair_candidate.yml`.



## Latest exact-head verification — 2026-11-24 (PR #746; manifest-repaired head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `68be6a66fa483b649e796a4befe54f2af77db8bf`
- Successful workflow: [Spacetime Mathlib extension run #45400589411](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45400589411)
- Job: `mathlib-build-and-axiom-audit` (job ID `138467841267`) — success. The workflow run `head_sha`, PR #746 head, branch ref, and job log's `git log -1 --format=%H` all identify the exact commit above.
- **Evidence policy check — success.** Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — success.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** Log: `Build completed successfully.`
- **Axiom audit — success.** Log: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The policy check, pinned build, and axiom audit all passed in the same job and workflow on exact commit `68be6a66fa483b649e796a4befe54f2af77db8bf`.

### Integrity regeneration and separate repository CI

- [Integrity repair workflow #45400538462](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45400538462), job `regenerate-candidate` (ID `138467649096`), completed successfully on parent `21dd222088649581c53b722caab830905eb2c9b7`. It ran the 9 DevOps-ring tests, the canonical `tools/qikvrt_integrity.py generate`, and `tools/qikvrt_integrity.py verify`; all succeeded.
- The workflow committed only the integrity trio to the same PR branch via a non-forced exact-head lease, creating `68be6a66fa483b649e796a4befe54f2af77db8bf`. The generated `SHA256SUMS.txt` now includes the evidence report and updated README, Mathlib source/README, and repair-workflow digests.
- [QIKVRT CI run #45400593697](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45400593697), job `test` (ID `138467854198`), was still **in progress** at read-back: checkout succeeded; the full compile/launcher/protocol/handler/security/TCP-IP test step was running. No final repository-wide CI result is claimed here.
- The integrity repair workflow dispatched the Mathlib and QIKVRT CI workflows against the generated exact head. This Mathlib workflow completed successfully as recorded above.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.


## Latest exact-head verification — 2026-11-24 (PR #746; deterministic manifest-repaired head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `ddf41ff1cfc3de08143790e1a143f6afa0bcca74`
- Successful workflow: [Spacetime Mathlib extension run #45401555126](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45401555126)
- Job: `mathlib-build-and-axiom-audit` (job ID `138471179746`) — completed successfully. The workflow run `head_sha`, PR #746 head, and the job log's `git log -1 --format=%H` all identify the exact commit above.
- **Evidence policy check — success.** The step `Enforce repository evidence policy` completed successfully. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependency resolution — success.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — success.** The decoded job log reports `Build completed successfully.`
- **Axiom audit — success.** The log reports: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The evidence-policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same job and workflow run on exact commit `ddf41ff1cfc3de08143790e1a143f6afa0bcca74`.

### Separate general repository CI status on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #45401560059](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45401560059) was still in progress at the time of this record: checkout succeeded and the full compile/launcher/protocol/handler/security/TCP/IP test step was running. No final repository-wide CI result is claimed here.
- The deterministic manifest trio for this head was generated by [integrity repair workflow #45401471205](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45401471205), job `regenerate-candidate` (ID `138470887834`). The job ran 9 DevOps-ring tests (all passed), then `tools/qikvrt_integrity.py generate` and `tools/qikvrt_integrity.py verify`; the logs report 5,917 classified entries and 5,906 immutable digests generated and verified. It confirmed the expected parent head `3b78cd3ad2589fd0108c8e73ba0bcdcb9587f6ec` before a non-forced push, creating `ddf41ff1cfc3de08143790e1a143f6afa0bcca74`. Only `REPOSITORY_FILE_MANIFEST.json`, `SHA256SUMS.txt`, and `REPOSITORY_FILE_MANIFEST.json.sha256` were changed by that generated commit; no manifest values were edited manually.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this record update itself creates a new PR head; its exact-head CI and deterministic repository-manifest regeneration must be checked separately. This section does not claim that the documentation commit has already passed CI.


## Latest exact-head verification — 2026-11-25 (PR #746; deterministic manifest-repaired head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `a1edcf57d96c72c52ed0172ec33194c8d3835535`
- Successful workflow: [Spacetime Mathlib extension run #45403083230](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45403083230)
- Job: `mathlib-build-and-axiom-audit` (job ID `138476488063`) — completed successfully. The PR head, branch ref, workflow run `head_sha`, and job log's `git log -1 --format=%H` all identify the exact commit above.
- **Evidence policy check — PASS.** The step `Enforce repository evidence policy` completed successfully. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; the workflow uses `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** Job log: `Build completed successfully.`
- **Axiom audit — PASS.** Job log: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.- The evidence-policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same job and workflow run on exact commit `a1edcf57d96c72c52ed0172ec33194c8d3835535`.

### Separate general repository CI status on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #45403088828](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45403088828) completed with overall conclusion **failure**.
- The `test` job and offline Chromium/WebKit browser jobs succeeded. The separate `Linux S1 native terminal production and smoke` job failed at `Verify and reuse original PR494 Docker carrier`.
- Its log reports `{"cause": "HTTP Error 404: Not Found", "effect_ack_done": false, "state": "HOLD"}`, followed by exit code 2. This is a separate PR494 carrier/evidence dependency; it is not a failure of the three Mathlib checks. No correction was attempted because the missing carrier is outside the requested Mathlib scope and the available log does not establish a safe repository-code fix.
- The branch API currently reports `protected: false` and required-status-check enforcement `off`. Therefore this CI evidence is not a GitHub-enforced merge gate.

**Scope of PASS:** only the evidence-policy controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this record update creates a new PR head. The three Mathlib checks must be verified again on that new exact SHA; this entry does not claim that the documentation commit itself has already passed.


## Latest exact-head verification — 2026-11-26 (PR #746; manifest-repaired head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `a2416623e858165fcb2a7cbf80f5347330728015`
- Successful workflow: [Spacetime Mathlib extension run #45611514199](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45611514199)
- Job: `mathlib-build-and-axiom-audit` (job ID `139195973484`) — completed successfully. The PR head, branch ref, workflow run `head_sha`, and job log's `git log -1 --format=%H` all identify the exact commit above.
- **Evidence policy check — PASS.** The step `Enforce repository evidence policy` completed successfully. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The decoded job log reports `Build completed successfully.`
- **Axiom audit — PASS.** The log reports: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The evidence-policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same job and workflow run on exact commit `a2416623e858165fcb2a7cbf80f5347330728015`.

### Separate general repository CI status on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #45611518635](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45611518635) completed with overall conclusion **failure**.
- The general `test` job completed successfully, including full compile, launcher, protocol, handler, security and TCP/IP tests; both offline browser jobs and the Mozilla signing-admission job also succeeded.
- The separate job `Linux S1 native terminal production and smoke` (job ID `139201044017`) failed at `Verify and reuse original PR494 Docker carrier`. The job log reports an HTTP 404 for the original carrier, `effect_ack_done: false`, and state `HOLD`; dependent native build/smoke steps were skipped. This is a separate PR494 carrier/evidence dependency, not one of the three Mathlib-extension acceptance checks. No code change was made because the available evidence does not establish a safe fix within PR #746's requested scope.
- The branch API reports `protected: false`; required-status-check enforcement is `off`. These successful Mathlib checks therefore are not shown to be enforced as a GitHub merge gate.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this record update creates a new PR head. Its exact-head Mathlib workflow must be checked separately; this section does not claim that the documentation commit itself has already passed.

## Latest exact-head verification — 2026-11-27 (PR #746; exact current head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `66f4ebe998ba1ce424e2fdbcfadcf132b589599f`
- Successful workflow: [Spacetime Mathlib extension run #45818553040](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45818553040)
- Trigger: `workflow_dispatch` (the run's `head_sha`, branch ref, PR head, and checkout all identify the exact same SHA; this was not a `pull_request` event).
- Job: `mathlib-build-and-axiom-audit` (job ID `139904520957`) — completed successfully. The full decoded job log and individual steps were inspected. The log fetches the exact branch SHA, reports `git rev-parse` and `git log -1 --format=%H` as `66f4ebe998ba1ce424e2fdbcfadcf132b589599f`, and all required steps completed successfully.
- **Evidence policy check — PASS.** The log reports: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; the Lean action is pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The decoded log reports `Build completed successfully.`
- **Axiom audit — PASS.** The log reports `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same job and workflow run on the same exact commit, `66f4ebe998ba1ce424e2fdbcfadcf132b589599f`.

### Separate general repository CI status on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #45818556312](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/45818556312) completed with overall conclusion **failure**.
- The general `test` job (including full compile, launcher, protocol, handler, security and TCP/IP tests), both offline browser jobs, and Mozilla signing-admission job succeeded.
- The separate job `Linux S1 native terminal production and smoke` (job ID `139911521447`) failed at `Verify and reuse original PR494 Docker carrier`. Its log reports `{"cause": "HTTP Error 404: Not Found", "effect_ack_done": false, "state": "HOLD"}`; dependent native build and smoke steps were skipped. This is a separate PR494 carrier/evidence dependency, not one of the three Mathlib-extension acceptance checks. No code change was made because the available evidence does not establish a safe fix within PR #746's scope.
- The branch API reports `protected: false`, with required-status-check enforcement `off`. These successful Mathlib checks are therefore not shown to be an enforced GitHub merge gate.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this record update creates a new PR head. Its exact-head Mathlib workflow must be checked separately; this section does not claim that the documentation commit itself has already passed.



## Latest exact-head verification — 2026-11-28 (PR #746; exact current head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `813a4a87433e86a5a2c5941f21f68493aac9ae59`
- Successful workflow: [Spacetime Mathlib extension run #46002765987](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46002765987)
- Trigger: `workflow_dispatch`. GitHub's run metadata records `head_branch=policy/enforce-evidence-boundary-2026-11-11`, `head_sha=813a4a87433e86a5a2c5941f21f68493aac9ae59`, and associates the run with PR #746; this is not represented as a `pull_request` event.
- Job: `mathlib-build-and-axiom-audit` (job ID `140518336579`) — completed successfully. The individual job steps and full decoded log were inspected. The log fetches the exact branch SHA, reports `git rev-parse refs/remotes/origin/policy/enforce-evidence-boundary-2026-11-11` and `git log -1 --format=%H` as `813a4a87433e86a5a2c5941f21f68493aac9ae59`.
- **Evidence policy check — PASS.** The log reports: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The full job log reports `Build completed successfully.`
- **Axiom audit — PASS.** The audit reports: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same job and workflow run on the same exact commit, `813a4a87433e86a5a2c5941f21f68493aac9ae59`.

### Separate general repository CI status on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #46002770062](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46002770062) completed with overall conclusion **failure**.
- The general `test` job completed successfully, including the full compile, launcher, protocol, handler, security and TCP/IP tests, and its terminal tested-fixpoint disposition. Both offline browser jobs and Mozilla signing-admission also succeeded.
- The separate job `Linux S1 native terminal production and smoke` (job ID `140522689647`) failed at `Verify and reuse original PR494 Docker carrier`. Its decoded log reports `{"cause": "HTTP Error 404: Not Found", "effect_ack_done": false, "state": "HOLD"}`; dependent native build and smoke steps were skipped. This is a separate PR494 carrier/evidence dependency, not one of the three Mathlib-extension acceptance checks. No code change was made because the available evidence does not establish a safe fix within PR #746's requested scope.
- PR #740's changed-file list was inspected; it does not include `EVIDENCE_COMPLIANCE.md`. No PR #740 branch or PR #740-specific file was modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this record update creates a new PR head. Its exact-head Mathlib workflow must be checked separately; this section does not claim that the documentation commit itself has already passed.



## Latest exact-head verification — 2026-11-28 (PR #746; manifest-repaired exact head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `bdaf3d71f8a9b9082721fcf8973e5281e53d5ea7`
- Successful workflow: [Spacetime Mathlib extension run #46149071437](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46149071437)
- Trigger: `workflow_dispatch`. GitHub's run metadata records the exact branch, exact `head_sha`, and association with PR #746. This is not represented as a `pull_request` event.
- Job: `mathlib-build-and-axiom-audit` (job ID `140991428465`) — completed successfully. The individual job steps and full decoded log were inspected. The log's `git log -1 --format=%H` reports `bdaf3d71f8a9b9082721fcf8973e5281e53d5ea7`, matching the PR head and branch head.
- **Evidence policy check — PASS.** The log reports: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The log reports `Build completed successfully.`
- **Axiom audit — PASS.** The log reports `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same job and workflow run on the same exact commit, `bdaf3d71f8a9b9082721fcf8973e5281e53d5ea7`.

### Separate general repository CI status on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #46149073471](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46149073471) was still **in progress** when this entry was written. Job `test` (ID `140991434508`) had completed checkout and was running the full compile, launcher, protocol, handler, security and TCP/IP test step; later fixpoint and native packaging steps had not yet run. No repository-wide CI conclusion is claimed here.
- The separate manifest-repair commit `bdaf3d7` changes only `REPOSITORY_FILE_MANIFEST.json`, `REPOSITORY_FILE_MANIFEST.json.sha256`, and `SHA256SUMS.txt` relative to the preceding documentation commit `700ca230548ac30d3c4a97c2e71b1f37bd8fd365`. The comparison reports one commit ahead and exactly these three files; the canonical integrity workflow generated and verified this trio.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this record update creates a new PR head. Its exact-head Mathlib workflow must be checked separately; this section does not claim that the documentation commit itself has already passed.


## Latest exact-head verification — 2026-11-29 (PR #746; exact current head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `e628eb3be22517867e8fa93bbbb993bfc38f4eb7`
- Successful workflow: [Spacetime Mathlib extension run #46149598132](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46149598132)
- Trigger: `workflow_dispatch`. GitHub run metadata records `head_branch=policy/enforce-evidence-boundary-2026-11-11`, `head_sha=e628eb3be22517867e8fa93bbbb993bfc38f4eb7`, and an association with PR #746. This is not a `pull_request` event.
- Job: `mathlib-build-and-axiom-audit` (job ID `140993123385`) — completed successfully. The individual job steps and decoded log were inspected. The log's `git log -1 --format=%H` output is exactly `e628eb3be22517867e8fa93bbbb993bfc38f4eb7`, matching the PR head and workflow `head_sha`.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `leanprover/lean4:v4.19.0`; Mathlib checked out at revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The decoded log reports `Build completed successfully.`
- **Axiom audit — PASS.** The log reports `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same job and workflow run on the same exact commit, `e628eb3be22517867e8fa93bbbb993bfc38f4eb7`.
- **Separate optional lint note:** the Lean action logged `lake check-lint failed -> will not run lake lint`; the optional `lake lint` step was therefore not run. This does not change the successful outcomes of the three requested checks, and no lint pass is claimed.

### Separate general repository CI status on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #46149599722](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46149599722) completed with overall conclusion **failure**.
- The general `test` job (including full compile, launcher, protocol, handler, security and TCP/IP tests), both offline browser jobs, and Mozilla signing-admission job succeeded.
- The separate job `Linux S1 native terminal production and smoke` (job ID `140995999869`) failed at `Verify and reuse original PR494 Docker carrier`. Its decoded log reports `{"cause": "HTTP Error 404: Not Found", "effect_ack_done": false, "state": "HOLD"}`; dependent native build and smoke steps were skipped. This is a separate PR494 carrier/evidence dependency, not one of the three Mathlib-extension checks. No code change was made because the available evidence does not establish a safe fix within PR #746's requested scope.

- PR #740's changed-file list was inspected; it does not include `EVIDENCE_COMPLIANCE.md`. This record update does not modify PR #740 or any of its changed files.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this record update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-manifest regeneration must be checked separately; this section does not claim that the documentation commit itself has already passed.


## Latest exact-head verification — 2026-12-01 (PR #746; manifest-repaired exact head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `a0bd66beb011df26a078c3be647c099cd231cdda`
- Successful workflow: [Spacetime Mathlib extension run #46262065851](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46262065851)
- Trigger: `workflow_dispatch`. Run metadata records the exact branch, exact `head_sha`, and association with PR #746; this is not represented as a `pull_request` event.
- Job: `mathlib-build-and-axiom-audit` (job ID `141343781490`) — completed successfully. The job's steps and decoded log were inspected. The log's `git rev-parse refs/remotes/origin/policy/enforce-evidence-boundary-2026-11-11` and `git log -1 --format=%H` identify `a0bd66beb011df26a078c3be647c099cd231cdda`, matching the PR head and workflow `head_sha`.
- **Evidence policy check — PASS.** The step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib dependency resolved from the committed lake manifest; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.- **Lean/Mathlib build — PASS.** The log reports `Build completed successfully.`
- **Axiom audit — PASS.** The audit reports `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same job and workflow run on the same exact commit, `a0bd66beb011df26a078c3be647c099cd231cdda`.

### Separate general repository CI status on this commit (not part of the three Mathlib checks)

- The associated general repository CI run [#46262067866](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46262067866) was previously reported in progress. This Mathlib PASS does not assert that the separate general CI completed successfully; its final job results must be checked independently.
- The canonical manifest repair that produced this exact head changed only `REPOSITORY_FILE_MANIFEST.json`, `REPOSITORY_FILE_MANIFEST.json.sha256`, and `SHA256SUMS.txt` relative to the preceding documentation commit. No PR #740 files were changed.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this record update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-manifest regeneration must be checked separately; this section does not claim that the documentation commit itself has already passed.

## Latest exact-head verification — 2026-12-02 (PR #746; exact current head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and verified commit: `4f2162ff5f58c70c54d494e65caaa05964a372e0`
- Successful workflow: [Spacetime Mathlib extension run #46648864015](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46648864015)
- Trigger: `workflow_dispatch`; GitHub run metadata associates this run with PR #746 and records this exact branch and SHA. It is not a `pull_request` event.
- Job: `mathlib-build-and-axiom-audit` (job ID `142647304629`) — completed successfully. The job log's branch fetch and `git log -1 --format=%H` both identify `4f2162ff5f58c70c54d494e65caaa05964a372e0`.
- **Evidence policy check — PASS.** Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** Log: `Build completed successfully.`
- **Axiom audit — PASS.** Log: `axiom-audit: audited 33 declaration(s) under 'QIKVRTSpacetimeBridgeMathlib'; all within the allowlist [propext, Classical.choice, Quot.sound].` It ends with `axiom-audit completed successfully`.
- The policy check, pinned build, and axiom audit all passed in the same job/run on the same exact commit, `4f2162ff5f58c70c54d494e65caaa05964a372e0`.

### Separate general repository CI on this commit (not part of the three Mathlib checks)
- [QIKVRT CI run #46648867530](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46648867530) completed with overall conclusion **failure**.
- The general test job and browser jobs passed. The separate `Linux S1 native terminal production and smoke` job (ID `142654738214`) failed at `Verify and reuse original PR494 Docker carrier`: `HTTP Error 404: Not Found`, with `effect_ack_done: false` and state `HOLD`; dependent native build/smoke steps were skipped. This is a separate PR494 carrier/evidence dependency, not one of the three Mathlib checks. No change was made because the logs do not establish a safe fix within PR #746's scope.
- PR #740 and its files were not changed.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-record update creates a new PR head. That new head requires its own exact-head workflow verification; this section does not claim that the documentation commit itself has already passed.

## Latest exact-head verification — 2026-12-03 (PR #746; manifest-repaired exact head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `ecea13110b7830abb78e275bf5daac18018ea546`
- Successful workflow: [Spacetime Mathlib extension run #46879378445](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46879378445)
- Trigger: `workflow_dispatch`; the run is returned by GitHub's exact-commit workflow-run query. The job log's `git log -1 --format=%H` reports `ecea13110b7830abb78e275bf5daac18018ea546`.
- Job: `mathlib-build-and-axiom-audit` (job ID `143454050269`) — completed successfully; individual steps and decoded log inspected.
- **Evidence policy check — PASS.** Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib dependency resolved from the committed manifest; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** Log: `Build completed successfully.`
- **Axiom audit — PASS.** 33 declarations under `QIKVRTSpacetimeBridgeMathlib`; all within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The three requested checks passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #46879382775](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/46879382775) completed with overall **failure**.
- The general test job and browser/signing jobs succeeded. The separate `Linux S1 native terminal production and smoke` job (ID `143459506340`) failed at `Verify and reuse original PR494 Docker carrier` with `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`; dependent native build and smoke steps were skipped. This is a separate PR494 carrier/evidence dependency, not one of the three Mathlib checks. No safe code correction is established by this log.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this record update creates a new PR head. Its exact-head Mathlib workflow and deterministic manifest regeneration must be checked separately; no PASS is claimed for the documentation commit itself.


## Latest exact-head verification — 2026-12-04 (PR #746; manifest-repaired exact head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `73e6b05e64ec6ba712c26de91b810e59e0e6c59b`
- Successful workflow: [Spacetime Mathlib extension run #47107361277](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47107361277)
- Trigger: `workflow_dispatch`; GitHub run metadata associates this run with PR #746. The job fetched the exact branch SHA and `git log -1 --format=%H` returned `73e6b05e64ec6ba712c26de91b810e59e0e6c59b`.
- Job: `mathlib-build-and-axiom-audit` (job ID `144256613637`) — completed successfully; individual steps and decoded log inspected.
- **Evidence policy check — PASS.** Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** Log: `Build completed successfully.`
- **Axiom audit — PASS.** 33 declarations under `QIKVRTSpacetimeBridgeMathlib`; all within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- All three requested checks passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #47107364738](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47107364738) completed with overall **failure**.- The general test job, browser jobs, and Mozilla signing-admission job succeeded. The separate `Linux S1 native terminal production and smoke` job (ID `144261995392`) failed at `Verify and reuse original PR494 Docker carrier`: log receipt reports `{"cause":"HTTP Error 404: Not Found","effect_ack_done":false,"state":"HOLD"}`; dependent native OCI build and runtime-smoke steps were skipped. This is a separate PR494 carrier/evidence dependency, not one of the three Mathlib checks. No safe correction within PR #746 is established by this failure.
- The preceding manifest-repair run [#47107303363](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47107303363) successfully regenerated and independently verified 5,917 classified entries and 5,906 immutable digests, then committed only `REPOSITORY_FILE_MANIFEST.json`, `REPOSITORY_FILE_MANIFEST.json.sha256`, and `SHA256SUMS.txt` using an exact-head lease, producing this verified head. PR #740 files were not changed.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-record update creates a new PR head. Its exact-head Mathlib workflow and deterministic manifest regeneration must be checked separately; this entry does not claim that the documentation commit itself has already passed.


## Latest exact-head verification — 2026-12-05 (PR #746; manifest-repaired head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `03abeb60cb0226dad4998a7e3cc408416c6f53f2`
- Successful workflow: [Spacetime Mathlib extension run #47331455652](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47331455652)
- Trigger: `workflow_dispatch`; GitHub run metadata associates this run with PR #746 and the exact branch SHA. The job checked out `03abeb60cb0226dad4998a7e3cc408416c6f53f2`.
- Job: `mathlib-build-and-axiom-audit` (job ID `145035854040`) — completed successfully; all job steps and decoded logs inspected.
- **Evidence policy check — PASS.** Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** Log: `Build completed successfully.`
- **Axiom audit — PASS.** 33 declarations under `QIKVRTSpacetimeBridgeMathlib`; all within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- All three requested checks passed in the same workflow job on this exact commit.
- **Non-gating lint note:** `lake check-lint` failed and the optional `lake lint` step was skipped. This is not one of the three requested checks and is not represented as a PASS.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #47331459113](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47331459113) completed with overall **failure**. This separate general CI result must not be conflated with the successful Mathlib workflow.
- No safe PR #746 code correction is inferred from that overall result without a concrete failing-step diagnosis.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-record update creates a new PR head. Its exact-head Mathlib workflow and deterministic manifest regeneration must be checked separately; this entry does not claim that the documentation commit itself has already passed.


## Exact-head verification — 2026-12-06 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `cb42fa7ee35f13ab43342186cc85ec1516baf7d8`
- Successful workflow: [Spacetime Mathlib extension run #47522160294](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47522160294)
- Trigger: `workflow_dispatch`; job checkout and `git log -1 --format=%H` both returned the exact SHA above.
- Job: `mathlib-build-and-axiom-audit` (job ID `145680699817`) — completed successfully; individual steps and decoded job log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded; log: `Evidence policy check passed`.
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; pinned Mathlib dependency resolved from the committed `lake-manifest.json`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** Log: `Build completed successfully.`
- **Axiom audit — PASS.** 33 declarations under `QIKVRTSpacetimeBridgeMathlib`; all within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- All three requested checks passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #47522161799](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47522161799) completed with overall **failure**.
- The general `test` job, WebKit and Chromium browser jobs, and Mozilla signing-admission job succeeded. The separate `Linux S1 native terminal production and smoke` job (ID `145683340934`) failed at `Verify and reuse original PR494 Docker carrier`. Its log reports `{"cause":"HTTP Error 404: Not Found","effect_ack_done":false,"state":"HOLD"}`; dependent native OCI build and runtime-smoke steps were skipped. This is a separate PR494 carrier/evidence dependency, not one of the three Mathlib checks. No safe correction within PR #746 is established by this failure.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-record update creates a new PR head. Its exact-head Mathlib workflow and deterministic manifest regeneration must be checked separately; this entry does not claim that the documentation commit itself has already passed.


## Exact-head verification — 2026-12-07 (PR #746)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `8ba3dcf8fcf4eacf776d9da44f7ec2f5db4d235a`
- Successful workflow: [Spacetime Mathlib extension run #47651735966](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47651735966)
- Trigger: `workflow_dispatch`; GitHub run metadata associates the run with PR #746 and the exact branch SHA. The job checked out this SHA.
- Job: `mathlib-build-and-axiom-audit` (job ID `146089106383`) — completed successfully; individual job steps and decoded log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded; log: `Evidence policy check passed`.
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; pinned Mathlib dependency resolved from the committed manifest; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** Log: `Build completed successfully.` The axiom-audit tool itself was built at pinned revision `46024e005996495c65ef609368e11ab39c4222e3`.
- **Axiom audit — PASS.** 33 declarations under `QIKVRTSpacetimeBridgeMathlib`; all within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- All three requested checks passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #47651737903](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47651737903) completed with overall **failure**.
- Job `test` passed. Chromium and WebKit offline-browser jobs and the Mozilla AMO unlisted-access/admission job also completed successfully. The separate `Linux S1 native terminal production and smoke` job (ID `146091814304`) failed at the original PR494 Docker carrier verification with `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`; dependent native build/runtime acceptance steps were skipped. This is a separate repository workflow dependency, not one of the three Mathlib checks. No safe correction within PR #746 is established by this external 404.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.
**Follow-up:** this evidence-record update creates a new PR head. Its exact-head Mathlib workflow and deterministic manifest regeneration must be checked separately; this entry does not claim that the documentation commit itself has already passed.


## Exact-head verification — 2026-12-07 (PR #746; manifest-repaired exact head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `ccc068dc54b86b0a1aed2490e6cf8c1d68e6d706`
- Successful workflow: [Spacetime Mathlib extension run #47820295266](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47820295266)
- Trigger: `workflow_dispatch`; GitHub run metadata associates this run with PR #746 and records the exact branch SHA. The checkout log's `git rev-parse` and `git log -1 --format=%H` both report `ccc068dc54b86b0a1aed2490e6cf8c1d68e6d706`.
- Job: `mathlib-build-and-axiom-audit` (job ID `146632774617`) — completed successfully; all individual job steps and decoded log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain and dependencies — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The log reports `Build completed successfully.`
- **Axiom audit — PASS.** Tool revision `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib`; all within the allowlist `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.
- Trigger note: this successful run was `workflow_dispatch`, not a `push` or `pull_request` event. It proves the exact SHA was tested, but does not itself establish that the check is a required merge gate.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- Associated QIKVRT CI run [#47820299351](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/47820299351) contains the `test` job (ID `146632788591`) with conclusion `success`; browser jobs also include successful runs. Some deployment/terminal acceptance jobs were skipped. This separate CI result is not part of the three Mathlib checks and is not represented as a repository-wide PASS.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-record update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-manifest regeneration must be checked separately; this entry does not claim that the documentation commit itself has already passed.


## Exact-head verification — 2026-12-10 (PR #746; manifest-repaired head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `50f3b60fa3bb957f1b51c1bd81893ff8534ce73f`
- Successful Mathlib workflow: [Spacetime Mathlib extension run #48304713377](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/48304713377)
- Trigger: `workflow_dispatch`; GitHub run metadata associates the run with PR #746 and records the exact branch SHA. The run's `head_sha` and `head_commit.id` both equal the exact commit above.
- Job: `mathlib-build-and-axiom-audit` — completed with conclusion `success`; job metadata and individual step conclusions inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` concluded `success`.
- **Pinned Lean toolchain and dependencies — PASS.** Step `Install pinned Lean toolchain and resolve dependencies` concluded `success`; the workflow uses the repository-pinned Lean/Mathlib setup and pinned Lean action.
- **Lean/Mathlib build and axiom audit — PASS.** Step `Run leanprover/lean-action@bd5cb0b830eda614ce3fc186d8429b9409b16c47` concluded `success`. The workflow job is the combined build-and-audit acceptance job.
- The policy check, pinned toolchain/dependency setup, Lean build, and axiom audit passed in the same workflow job on this exact commit.
- Trigger limitation: this was a `workflow_dispatch` run, not a `push` or `pull_request` event. It proves this exact SHA was tested; it does not prove a required merge gate.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #48304717696](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/48304717696) completed with overall conclusion **failure**.
- Job `test`, Chromium, WebKit, and Mozilla signing-admission jobs concluded successfully.
- Job `Linux S1 native terminal production and smoke` failed at `Verify and reuse original PR494 Docker carrier`. The dependent native terminal OCI builds and smoke steps were skipped. This is a separate repository workflow failure, not one of the three Mathlib checks. It is not represented as passing; no safe PR #746 code correction is established by the available job evidence.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-record update creates a new PR head. That new head requires its own exact-head workflow verification and deterministic repository-manifest validation; this entry does not claim that the documentation commit itself has already passed.


## Exact-head verification — 2026-12-11 (PR #746; manifest-repaired exact head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `4bb6e7c6b94b2b5fda152c80b0081b3df4b5a72c`
- Successful Mathlib workflow: [Spacetime Mathlib extension run #48548590564](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/48548590564)
- Trigger: `workflow_dispatch`; GitHub associates the run with the branch/PR. The decoded job log's `git log -1 --format=%H` reports exactly `4bb6e7c6b94b2b5fda152c80b0081b3df4b5a72c`.
- Job: `mathlib-build-and-axiom-audit` (job ID `149159216982`) — completed successfully; job steps and decoded log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain/dependencies — PASS.** Dependency resolution completed; Lean action is pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`; the package's pinned Lean toolchain was installed.
- **Lean/Mathlib build — PASS.** The log reports `Build completed successfully.`
- **Axiom audit — PASS.** The pinned axiom-audit action completed; log ends `axiom-audit completed successfully`. The audited declarations report no axioms for the four evidence-status metadata declarations; theorem declarations report only the allowlisted `propext`, `Classical.choice`, and `Quot.sound`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.
- Optional lint note: `lake check-lint` failed and the subsequent optional `lake lint` step was not run. This is not represented as a passing lint check and is separate from the three requested gates.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #48548593825](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/48548593825) completed with overall conclusion **failure**.
- The general test job, Chromium and WebKit browser jobs, and Mozilla signing-admission job succeeded.
- Job `Linux S1 native terminal production and smoke` failed at `Verify and reuse original PR494 Docker carrier` with `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`. Dependent native OCI builds and runtime smoke steps were skipped. This is a separate repository workflow dependency, not one of the three Mathlib checks; no safe PR #746 code correction is established by this external carrier 404.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-record update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-manifest validation must be checked separately; this entry does not claim that the documentation commit itself has already passed.


## Exact-head verification — 2026-12-12 (PR #746; manifest-repaired exact head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746); branch: `policy/enforce-evidence-boundary-2026-11-11`.
- Exact verified commit: `a8cb55bb1e4fd804199b5cf388eca933b98e8028`.
- Successful Mathlib workflow: [Spacetime Mathlib extension run #48787223476](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/48787223476).
- Trigger: `workflow_dispatch`; the run is associated with this exact branch commit. The separate integrity-repair workflow #48787178810 checked out predecessor `636444b861e46847ff7753b6bd2ad4f80b39d7ce` and committed the deterministic integrity trio as `a8cb55bb1e4fd804199b5cf388eca933b98e8028` using an exact-head lease and non-forced push.
- Job: `mathlib-build-and-axiom-audit` (job ID `149990619814`) — completed successfully; all steps and decoded log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded; log confirms: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib setup — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The log reports `Build completed successfully.` The action's build step concluded successfully.
- **Axiom audit — PASS.** 33 declarations under `QIKVRTSpacetimeBridgeMathlib`; all within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned build, and axiom audit all passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #48787227259](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/48787227259) completed with overall **failure**.
- General test job `test` (ID `149990630423`) succeeded, including full compile/launcher/protocol/handler/security/TCP-IP tests and the terminal tested-fixpoint disposition. Chromium, WebKit and Mozilla admission jobs succeeded.
- Separate job `Linux S1 native terminal production and smoke` (ID `149997214227`) failed at `Verify and reuse original PR494 Docker carrier`. The dependent native OCI builds and runtime smoke steps were skipped. This is a separate PR494 carrier dependency, not one of the three Mathlib checks; no safe PR #746 code correction is established by this failure.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-documentation update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-integrity validation must be checked separately; this entry does not claim that the documentation commit itself has already passed.



## Exact-head verification — 2026-12-13 (PR #746; integrity-repaired head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `4a73689a851da10a4d81d70be88bdeba745bf7d9`
- Successful Mathlib workflow: [Spacetime Mathlib extension run #48976934127](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/48976934127)
- Trigger: `workflow_dispatch`; GitHub run metadata identifies this exact head SHA and PR #746. The job checkout's `git log -1 --format=%H` returned the same SHA.
- Job: `mathlib-build-and-axiom-audit` (job ID `150640466690`) — completed successfully; individual job steps and decoded log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain/dependencies — PASS.** Lean `v4.19.0`; Mathlib checked out at `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The log reports `Build completed successfully.`
- **Axiom audit — PASS.** The audit tool is pinned to `46024e005996495c65ef609368e11ab39c4222e3`; it audited 33 declarations under `QIKVRTSpacetimeBridgeMathlib`, all within `[propext, Classical.choice, Quot.sound]`, and ended `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.
- Trigger limitation: this was a `workflow_dispatch` run, not a `push` or `pull_request` event. It proves the exact SHA was tested; it does not establish a required merge gate.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #48976935965](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/48976935965) completed with overall conclusion **failure**.
- The general `test` job succeeded, as did Chromium, WebKit and Mozilla admission jobs.
- Job `Linux S1 native terminal production and smoke` (job ID `150643336524`) failed at `Verify and reuse original PR494 Docker carrier`. Its log reports `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`; dependent native OCI build/runtime-smoke steps were not executed. This is a separate PR494 carrier dependency, not one of the three Mathlib checks. No safe PR #746 correction is inferred from this external 404; PR #740/PR494-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-documentation update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-manifest validation must be checked separately; this entry does not claim that the documentation commit itself has already passed.



## Exact-head verification — 2026-12-14 (PR #746; current head at verification)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `b1c8c74499c5a47b6be6a1317c305b861ea2aba8`
- Successful Mathlib workflow: [Spacetime Mathlib extension run #49107844901](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/49107844901)
- Trigger: `workflow_dispatch`. The job log's checkout fetch, `git rev-parse`, and `git log -1 --format=%H` identify the exact SHA above. This is an exact-commit verification, not evidence that the check is a required pull-request merge gate.
- Job: `mathlib-build-and-axiom-audit` (job ID `151060502366`) — completed successfully; job steps and decoded log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain/dependencies — PASS.** Lean `v4.19.0`; Mathlib checked out at `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The log reports `Build completed successfully.`
- **Axiom audit — PASS.** Audit tool pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` were audited and all were within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in this same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #49107846998](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/49107846998) completed with overall **failure**.
- General `test`, Chromium, WebKit, and Mozilla signing-admission jobs succeeded.
- Job `Linux S1 native terminal production and smoke` (job ID `151063225296`) failed at `Verify and reuse original PR494 Docker carrier`. The log reports `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`; dependent native OCI build and runtime-smoke steps were skipped. This is a separate repository workflow dependency, not one of the three Mathlib checks. No safe PR #746 code correction is established by this external carrier 404; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** updating this record creates a new PR head. That new documentation head requires its own exact-head Mathlib workflow and deterministic repository-manifest validation; this entry does not claim the resulting documentation commit itself has passed.


## Exact-head verification — 2026-12-16 (PR #746; current head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `efa32398a508919739ad1e7b7d519f71d9ed2850`
- Successful Mathlib workflow: [Spacetime Mathlib extension run #49289940271](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/49289940271)
- Trigger: `workflow_dispatch`. GitHub PR metadata at verification identifies the same current head SHA; the workflow checkout fetch, `git rev-parse`, and `git log -1 --format=%H` all report the exact SHA above. No `push` or `pull_request` event run was returned for this SHA; this manual run proves the exact commit was tested but does not establish a required merge gate.
- Job: `mathlib-build-and-axiom-audit` (job ID `151654456510`) — completed successfully; individual step conclusions and decoded job log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib setup — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The log reports `Build completed successfully.`
- **Axiom audit — PASS.** Audit tool pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` were audited and all were within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #49289944930](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/49289944930) completed with overall **failure**.
- Job `test`, Chromium, WebKit, and Mozilla signing-admission jobs succeeded.
- Job `Linux S1 native terminal production and smoke` (job ID `151660227471`) failed at `Verify and reuse original PR494 Docker carrier`. Its dependent native OCI builds and runtime-smoke steps were skipped. This is a separate repository workflow failure, not one of the three Mathlib checks; no safe PR #746 code correction is established by this failure.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-documentation update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-manifest validation must be checked separately; this entry does not claim that the resulting documentation commit itself has passed.



## Exact-head verification — 2026-12-17 (PR #746; manifest-repaired current head)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746) (open, draft, not merged at verification time)
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact verified commit: `081a86dcf355cbe78e5b755a2c8e3f01240dbf1a`
- Successful Mathlib workflow: [Spacetime Mathlib extension run #49794560234](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/49794560234)
- Trigger: `workflow_dispatch`; GitHub run metadata identifies this exact `head_sha`, branch and PR #746. The job checkout's `git log -1 --format=%H` also returned exactly `081a86dcf355cbe78e5b755a2c8e3f01240dbf1a`. No `push` or `pull_request` event run was returned for this SHA; this manual run proves that this exact commit was tested, not that the workflow is a required merge gate.
- Job: `mathlib-build-and-axiom-audit` (job ID `153410518148`) — completed successfully; individual step conclusions and decoded job log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib setup — PASS.** Lean `v4.19.0`; Mathlib dependency resolved from the package manifest; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The log reports `Build completed successfully.`; the Lake build step concluded successfully.
- **Axiom audit — PASS.** Audit tool checked out at `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` were audited and all were within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in this same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #49794564340](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/49794564340) completed with overall **failure**.
- Job `test`, Chromium, WebKit and Mozilla signing-admission jobs succeeded. The general test job also successfully completed full compile/launcher/protocol/handler/security/TCP-IP tests, terminal tested-fixpoint disposition, exact accepted-subject binding, and native Debian module/package builds.
- Job `Linux S1 native terminal production and smoke` (job ID `153417244712`) failed at `Verify and reuse original PR494 Docker carrier`. The decoded log reports `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`; dependent native terminal OCI builds and runtime smoke were skipped. This is a separate PR494 carrier dependency, not one of the three Mathlib checks. No safe PR #746 code correction is established by this external carrier 404; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties.

**Follow-up:** this evidence-documentation update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-manifest validation must be checked separately; this entry does not claim that the resulting documentation commit itself has passed.


## Exact-head verification — 2026-12-18 (PR #746; current head verified)

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open, draft, not merged.
- Branch: `policy/enforce-evidence-boundary-2026-11-11`.
- Exact verified commit: `ba441374e5541511283b6016235e0f4b93e5bbc9`.
- Successful Mathlib workflow: [Spacetime Mathlib extension run #50048756749](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/50048756749).
- Trigger: `workflow_dispatch`; GitHub run metadata identifies this exact head SHA and branch. The job checkout's `git log -1 --format=%H` returned the same SHA.
- Job: `mathlib-build-and-axiom-audit` (job ID `154289453824`) — completed successfully; all job steps and decoded log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean toolchain/dependencies — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`.
- **Lean/Mathlib build — PASS.** The log reports `Build completed successfully.`
- **Axiom audit — PASS.** The pinned audit tool (`46024e005996495c65ef609368e11ab39c4222e3`) audited 33 declarations under `QIKVRTSpacetimeBridgeMathlib`; all dependencies were within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned build, and axiom audit passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #50048761111](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/50048761111) completed with overall **failure** on the same commit. This does not negate the three successful Mathlib-extension checks and is not represented as a Mathlib failure. It also means no repository-wide PASS is claimed; the separate general CI failure remains a distinct unresolved result.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The workflow run was manually dispatched; it does not establish that the check is configured as a required PR merge gate.

**Follow-up:** this evidence-record update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-integrity validation must be checked separately; this entry does not claim the resulting documentation commit itself has passed.


## Exact-head verification — 2026-12-19 review (PR #746; exact head 6abf9691)

- Repository: `ingolf-lohmann/qik-vrt`; PR [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open, draft, not merged; branch `policy/enforce-evidence-boundary-2026-11-11`.
- Exact tested commit: `6abf9691a69455ca34e32d48f2ae3be246520c7d`.
- Mathlib workflow: [Spacetime Mathlib extension run #50297558536](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/50297558536), triggered by `workflow_dispatch`, completed successfully.
- Job `mathlib-build-and-axiom-audit` (ID `155143060208`) completed successfully. GitHub run metadata, checkout fetch, and `git log -1 --format=%H` all identify `6abf9691a69455ca34e32d48f2ae3be246520c7d`.
- **Evidence policy — PASS.** Step `Enforce repository evidence policy` succeeded; log states: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib build — PASS.** Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`; Mathlib dependency resolved from the committed `lake-manifest.json`; build log reports `Build completed successfully.`
- **Axiom audit — PASS.** Audit tool pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` audited; all dependencies within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- All three required checks passed in the same successful job and exact commit.

### Separate general repository CI

- [QIKVRT CI run #50297561871](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/50297561871) on the same SHA completed with overall **failure**. Its general `test` job and browser admission jobs passed. The separate `Linux S1 native terminal production and smoke` job (ID `155149665142`) failed at `Verify and reuse original PR494 Docker carrier`: log returned `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`; dependent native OCI build and runtime-smoke steps were skipped. This is a separate repository CI/carrier failure, not a failure of the three Mathlib checks. No safe PR #746 code correction is established by this external 404; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The run was manually dispatched and does not establish a required PR merge gate.

**Follow-up:** this evidence-record update creates a new PR head. That new documentation head requires its own exact-head Mathlib workflow and deterministic repository-integrity validation; this entry does not claim the resulting documentation commit itself has passed.



## Exact-head verification — 2026-12-20 review (PR #746; manifest-repaired head)

- Repository: `ingolf-lohmann/qik-vrt`; PR [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open, draft, not merged; branch `policy/enforce-evidence-boundary-2026-11-11`.
- Exact tested commit: `cbc52b5cff3217e6e3c47a6f2f8fe6ddc7328ffa`.
- Mathlib workflow: [Spacetime Mathlib extension run #50486177143](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/50486177143), triggered by `workflow_dispatch`, completed successfully.
- Job `mathlib-build-and-axiom-audit` (ID `155778605833`) completed successfully. GitHub run metadata and checkout logs identify the exact tested SHA as `cbc52b5cff3217e6e3c47a6f2f8fe6ddc7328ffa`.
- **Evidence policy — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib build — PASS.** Lean `v4.19.0`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`; the build log reports `Build completed successfully.`
- **Axiom audit — PASS.** Audit tool pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` were audited and all dependencies were within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #50486178914](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/50486178914) completed with overall **failure**.
- Job `test` and Chromium, WebKit, and Mozilla signing-admission jobs succeeded. Job `Linux S1 native terminal production and smoke` (ID `155781651200`) failed at `Verify and reuse original PR494 Docker carrier`. The decoded log reports `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`; dependent native OCI build and runtime-smoke steps were skipped. This is a separate repository workflow failure, not a failure of the three Mathlib checks. No safe PR #746 code correction is established by this external carrier 404; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not repository-wide compliance. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The branch API currently reports protection disabled; this workflow was manually dispatched and is not established as a required PR merge gate.

**Follow-up:** this evidence-record update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-integrity validation must be checked separately; this entry does not claim the resulting documentation commit itself has passed.


## Exact-head verification — 2026-12-21 (PR #746; current head)

- Repository: `ingolf-lohmann/qik-vrt`; PR [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open, draft, not merged; branch `policy/enforce-evidence-boundary-2026-11-11`.
- Exact tested commit: `8209c69cfa922299f274f01601ab49813ba74bf9`.
- Successful Mathlib workflow: [Spacetime Mathlib extension run #50623051609](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/50623051609), triggered by `workflow_dispatch`, completed successfully.
- GitHub PR metadata and workflow run metadata both identify `8209c69cfa922299f274f01601ab49813ba74bf9` as the PR head and run `head_sha`. The job checkout log fetches and checks out that exact SHA.
- Job: `mathlib-build-and-axiom-audit` (job ID `156204810897`) — completed successfully; individual step conclusions and decoded job log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib build — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`. Build log reports `Build completed successfully.`
- **Axiom audit — PASS.** Audit step completed successfully; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` were audited and dependencies were within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #50623053151](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/50623053151), also on `8209c69cfa922299f274f01601ab49813ba74bf9`, completed with overall **failure**.
- The general `test` job succeeded, as did Chromium, WebKit, and Mozilla jobs. Job `Linux S1 native terminal production and smoke` (ID `156207983241`) failed at `Verify and reuse original PR494 Docker carrier`. The decoded log reports `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`; dependent native OCI builds and runtime smoke were skipped.
- This is a separate PR494 carrier/repository workflow failure, not a failure of the three Mathlib-extension checks. The available evidence does not establish a safe correction in PR #746; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The successful workflow was manually dispatched; it does not establish that the check is configured as a required PR merge gate.

**Follow-up:** this evidence-record update creates a new PR head. That new documentation head requires its own exact-head Mathlib workflow and deterministic repository-integrity validation; this entry does not claim the resulting documentation commit itself has passed.

## Exact-head verification — 2026-12-21 (PR #746; exact head 8a98df36)

- Repository: `ingolf-lohmann/qik-vrt`; PR [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open, draft, not merged at verification time.
- Branch: `policy/enforce-evidence-boundary-2026-11-11`.
- Exact tested commit: `8a98df369bc7bffd11789cb4d245c353e0679407`.
- Successful Mathlib workflow: [Spacetime Mathlib extension run #50797272086](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/50797272086), trigger `workflow_dispatch`, completed successfully.
- GitHub PR metadata, workflow dispatch run, checkout fetch, `git rev-parse`, and `git log -1 --format=%H` all identify the exact tested SHA above.
- Job: `mathlib-build-and-axiom-audit` (job ID `156762222856`) — completed successfully; all individual step conclusions and decoded job log inspected.
- **Evidence policy check — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib build — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`. The build log reports `Build completed successfully.`
- **Axiom audit — PASS.** Audit tool pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` were audited and all dependencies were within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #50797275849](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/50797275849) completed with overall **failure** on the same head SHA.
- Job `test`, Chromium, WebKit, and Mozilla jobs succeeded. Job `Linux S1 native terminal production and smoke` (ID `156769652699`) failed at `Verify and reuse original PR494 Docker carrier`; dependent native OCI build and runtime-smoke steps were skipped. This separate carrier failure does not negate the three successful Mathlib checks. No safe correction to PR #746 is established by this failure; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The Mathlib workflow was manually dispatched; it does not establish a required PR merge gate.

**Follow-up:** this evidence-documentation update creates a new PR head. That new documentation head requires its own exact-head Mathlib workflow and deterministic repository-integrity validation; this entry does not claim the resulting documentation commit itself has passed.

## Exact-head verification — 2026-12-26 (PR #746; current head 37076d80)

- Repository: `ingolf-lohmann/qik-vrt`; PR [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open, draft, not merged at verification time.
- Branch: `policy/enforce-evidence-boundary-2026-11-11`.
- Exact tested commit: `37076d80c96409e554a877697201e9101c318fb0`.
- Successful Mathlib workflow: [Spacetime Mathlib extension run #51949690613](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/51949690613), triggered by `workflow_dispatch`, completed successfully.
- Job: `mathlib-build-and-axiom-audit` (job ID `160618599103`) — completed successfully. The job steps and decoded log were inspected. Checkout fetch, `git rev-parse`, and `git log -1 --format=%H` all identify `37076d80c96409e554a877697201e9101c318fb0`.
- **Evidence policy — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib build — PASS.** Lean `v4.19.0`; Mathlib checked out at `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`. The build log reports `Build completed successfully.`
- **Axiom audit — PASS.** Audit tool `axiom-audit` v0.1.2 pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` were audited and all dependencies were within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #51949692591](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/51949692591), also on `37076d80c96409e554a877697201e9101c318fb0`, completed with overall **failure**.
- The general `test` job and Chromium, WebKit, and Mozilla jobs succeeded. Job `Linux S1 native terminal production and smoke` (ID `160621784527`) failed at `Verify and reuse original PR494 Docker carrier`. The decoded log reports `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`; dependent native OCI builds and runtime-smoke steps were skipped.
- This is a separate PR494 carrier/repository workflow failure, not a failure of the three Mathlib checks. The available log does not establish a safe correction in PR #746; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The workflow was manually dispatched; it does not establish a required PR merge gate.

**Follow-up:** this evidence-record update creates a new PR head. That new documentation head requires its own exact-head Mathlib workflow and deterministic repository-integrity validation; this entry does not claim the resulting documentation commit itself has passed.


## Exact-head verification — 2026-12-27 (PR #746; exact head 2279083e)

- Repository: `ingolf-lohmann/qik-vrt`; PR [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open, draft, not merged at verification time.
- Branch: `policy/enforce-evidence-boundary-2026-11-11`.
- Exact tested commit: `2279083eeaf732c67cad0aa04558a6be6c8d5a81`.
- Successful Mathlib workflow: [Spacetime Mathlib extension run #52110797395](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52110797395), triggered by `workflow_dispatch`, completed successfully.
- The workflow's checkout log fetches the branch ref at `2279083eeaf732c67cad0aa04558a6be6c8d5a81`; `git rev-parse` and `git log -1 --format=%H` both return that exact SHA.
- Job: `mathlib-build-and-axiom-audit` (job ID `161133099628`) — completed successfully; job steps and decoded log inspected.
- **Evidence policy — PASS.** The log shows execution of `python3 formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/scripts/check_evidence_policy.py` and reports: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib build — PASS.** Lean `v4.19.0`; Mathlib checked out at `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`. The build log reports `Build completed successfully.`
- **Axiom audit — PASS.** The action enables `axiom-audit: true`, with root `QIKVRTSpacetimeBridgeMathlib` and allowlist `propext,Classical.choice,Quot.sound`. The pinned audit tool `axiom-audit` v0.1.2 at `46024e005996495c65ef609368e11ab39c4222e3` reports 33 declarations audited, all within `[propext, Classical.choice, Quot.sound]`, followed by `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #52110799366](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52110799366) completed with overall **failure** on the same checkout SHA `2279083eeaf732c67cad0aa04558a6be6c8d5a81`.
- The `test` job succeeded, as did Chromium, WebKit, and Mozilla jobs. Job `Linux S1 native terminal production and smoke` (ID `161137604015`) failed at `Verify and reuse original PR494 Docker carrier`. The decoded log reports `HTTP Error 404: Not Found`, `effect_ack_done: false`, and state `HOLD`; dependent native OCI builds and runtime-smoke steps were skipped.
- This is a separate PR494 carrier/repository CI failure, not a failure of the three Mathlib-extension checks. The available log does not establish a safe code correction in PR #746; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The workflow was manually dispatched; it does not establish a required PR merge gate.

**Follow-up:** this evidence-documentation update creates a new PR head. Its exact-head Mathlib workflow and deterministic repository-integrity validation must be checked separately; this entry does not claim the resulting documentation commit itself has passed.


## Exact-head verification — 2026-12-28 (PR #746; exact head 1db80872)

- Repository: `ingolf-lohmann/qik-vrt`; PR [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open and draft at verification time.
- Branch: `policy/enforce-evidence-boundary-2026-11-11`.
- Exact tested commit: `1db8087240b0aed618827177fee0bc766f7edc04`.
- Successful Mathlib workflow: [Spacetime Mathlib extension run #52292599391](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52292599391), triggered by `workflow_dispatch`, completed successfully.
- Job: `mathlib-build-and-axiom-audit` (job ID `161719573926`) — completed successfully; the job steps and decoded log were inspected. The workflow fetched the branch at `1db8087240b0aed618827177fee0bc766f7edc04`; `git rev-parse` and `git log -1 --format=%H` both returned this exact SHA.
- **Evidence policy — PASS.** The log shows execution of `python3 formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/scripts/check_evidence_policy.py` and reports: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib build — PASS.** Lean `v4.19.0`; Mathlib checked out at `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`. The build log reports `Build completed successfully.`
- **Axiom audit — PASS.** Audit tool `axiom-audit` v0.1.2 pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` were audited and all dependencies were within `[propext, Classical.choice, Quot.sound]`; the log ends `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #52292602656](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52292602656) completed with overall **failure** on the same checkout SHA `1db8087240b0aed618827177fee0bc766f7edc04`.
- The general `test` job succeeded, including full compile, launcher, protocol, handler, security and TCP/IP tests; Chromium, WebKit and Mozilla jobs also succeeded.
- Job `Linux S1 native terminal production and smoke` (job ID `161725774994`) failed at `Verify and reuse original PR494 Docker carrier`. The decoded log reports `HTTP Error 404: Not Found`, `effect_ack_done: false`, and state `HOLD`; dependent native OCI builds and runtime-smoke steps were skipped.
- This is a separate PR494 carrier/repository CI failure, not a failure of the three Mathlib-extension checks. The available log does not establish a safe correction in PR #746; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The workflow was manually dispatched; it does not establish a required PR merge gate.

**Follow-up:** this evidence-record update creates a new PR head. That new documentation head requires its own exact-head Mathlib workflow; this entry does not claim the resulting documentation commit itself has passed.


## Exact-head verification — 2026-12-29 (PR #746; exact head 60f7bc6f)

- Repository: `ingolf-lohmann/qik-vrt`; PR [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open and draft at verification time.
- Branch: `policy/enforce-evidence-boundary-2026-11-11`.
- Exact tested commit: `60f7bc6f0c20a89f3a75655b0aa5c6383fa6b3c5`.
- Successful Mathlib workflow: [Spacetime Mathlib extension run #52525018103](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52525018103), triggered by `workflow_dispatch`, completed successfully.
- Job: `mathlib-build-and-axiom-audit` (job ID `162503793724`) — completed successfully; all job steps and the decoded log were inspected. The checkout log's `git log -1 --format=%H` returned exactly `60f7bc6f0c20a89f3a75655b0aa5c6383fa6b3c5`, matching the PR head and workflow run `head_sha`.
- **Evidence policy — PASS.** Step `Enforce repository evidence policy` succeeded. Log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib build — PASS.** Lean `v4.19.0`; Mathlib checked out at `c44e0c8ee63ca166450922a373c7409c5d26b00b`; `leanprover/lean-action` pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`. The build log reports `Build completed successfully.`
- **Axiom audit — PASS.** Audit tool `axiom-audit` v0.1.2 pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` were audited and all dependencies were within `[propext, Classical.choice, Quot.sound]`; log ends `axiom-audit completed successfully`.
- The policy check, pinned Lean/Mathlib build, and axiom audit all passed in the same workflow job on this exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #52525021103](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52525021103) completed with overall **cancelled** on the same head SHA `60f7bc6f0c20a89f3a75655b0aa5c6383fa6b3c5`.
- The `test` job (ID `162503806850`) was cancelled during checkout; full compile/protocol/security tests and downstream native/browser jobs were skipped. The log reports `The operation was canceled.` and the terminal disposition step exited 1. This is not a failure of the three Mathlib-extension checks.
- No safe code correction is established by this cancellation; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The workflow was manually dispatched; it does not establish a required PR merge gate.

**Follow-up:** this evidence-documentation update creates a new PR head. Its exact-head Mathlib workflow must be checked separately; this entry does not claim the resulting documentation commit itself has passed.


## Exact-head verification — 2026-12-30 (PR #746; exact head c84a52d8)

- Repository: `ingolf-lohmann/qik-vrt`; PR [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open and draft at verification time.
- Branch: `policy/enforce-evidence-boundary-2026-11-11`.
- Exact tested commit: `c84a52d8157fb6da11ebc269c85233008f297fc7`.
- Successful Mathlib workflow: [Spacetime Mathlib extension run #52754638351](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52754638351), event `workflow_dispatch`, completed successfully.
- Job: `mathlib-build-and-axiom-audit` (job ID `163279985372`) — completed successfully. Checkout fetch, `git rev-parse`, and `git log -1 --format=%H` all identify the exact SHA above.
- **Evidence policy — PASS.** Executed `python3 formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/scripts/check_evidence_policy.py`; log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib build — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`. Log: `Build completed successfully.`
- **Axiom audit — PASS.** Audit tool pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` audited, all within `[propext, Classical.choice, Quot.sound]`; log: `axiom-audit completed successfully`.
- All three acceptance checks passed in the same job on the same exact checkout SHA.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #52754642152](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52754642152) completed with overall **failure** on `c84a52d8157fb6da11ebc269c85233008f297fc7`.
- The general `test` job succeeded, as did Chromium, WebKit, and Mozilla jobs. Job `Linux S1 native terminal production and smoke` (ID `163287324195`) failed at `Verify and reuse original PR494 Docker carrier`. The decoded log reports `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`; dependent native OCI builds and runtime smoke were skipped.
- This separate PR494 carrier failure is not a failure of the three Mathlib-extension checks. The available log does not establish a safe correction in PR #746; PR #740-related content was not modified.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result. It does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The Mathlib workflow was manually dispatched; it does not establish a required PR merge gate.


## Latest exact-head verification — 2026-12-31

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), open, draft, not merged at verification time.
- Branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact PR head and checkout SHA: `3e623848675d66a2dd6d6c4dabe3a0499b35bc35`.
- Successful Mathlib workflow: [run #52962665996](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52962665996); job `mathlib-build-and-axiom-audit`, ID `163979088295`, completed successfully.
- **Evidence policy check — PASS.** The job ran `python3 formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/scripts/check_evidence_policy.py`; log: `Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.`
- **Pinned Lean/Mathlib build — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`; log: `Build completed successfully.`
- **Axiom audit — PASS.** Tool pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations under `QIKVRTSpacetimeBridgeMathlib` audited; all within `[propext, Classical.choice, Quot.sound]`; log: `axiom-audit completed successfully`.
- The workflow run's `head_sha`, branch ref, `git rev-parse`, and `git log -1` all identify `3e623848675d66a2dd6d6c4dabe3a0499b35bc35`. All three acceptance checks passed in the same job on that exact commit.

### Separate general repository CI on this commit (not part of the three Mathlib checks)

- [QIKVRT CI run #52962668688](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52962668688) completed with overall **failure** on `3e623848675d66a2dd6d6c4dabe3a0499b35bc35`.
- The main `test` job and Chromium job passed. The native production job (ID `163983577267`) failed at `Verify and reuse original PR494 Docker carrier`; decoded log: `HTTP Error 404: Not Found`, `effect_ack_done: false`, state `HOLD`. Dependent OCI builds and runtime smoke steps were skipped. This is separate from the Mathlib acceptance checks; no safe PR #746 code correction is established by this error.

**Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` exercised by `.github/workflows/spacetime-mathlib.yml`. This is not a repository-wide compliance result and does not prove empirical truth, universal ontology, complete physical-model validity, GitHub branch protection, or acceptance by third parties. The Mathlib run was manually dispatched; it does not establish a required PR merge gate.


## Latest exact-head verification — 2027-01-02

- Repository: `ingolf-lohmann/qik-vrt`
- Pull request: [#746](https://github.com/ingolf-lohmann/qik-vrt/pull/746), closed and merged on 2027-01-02 at 04:07:13 UTC.
- Policy branch: `policy/enforce-evidence-boundary-2026-11-11`
- Exact branch head checked out by the workflow: `eacc5b4a9925608faa8ac2cfc33a4073835a8c82`
- Successful workflow: [Spacetime Mathlib extension run #53141434644](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/53141434644)
- Job: `mathlib-build-and-axiom-audit` (job ID `164559859926`) — completed successfully. The workflow run head SHA, checkout fetch target, `git rev-parse`, and `git log -1` all identify the exact SHA above.
- **Evidence policy check — PASS.** The job ran `python3 formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/scripts/check_evidence_policy.py`; log: “Evidence policy check passed: ledger, Lean metadata, axiom audit, normative README boundary, and no placeholders/project axioms.”
- **Pinned Lean/Mathlib build — PASS.** Lean `v4.19.0`; Mathlib revision `c44e0c8ee63ca166450922a373c7409c5d26b00b`; Lean action pinned to `bd5cb0b830eda614ce3fc186d8429b9409b16c47`; log: `Build completed successfully.`
- **Axiom audit — PASS.** Audit tool pinned to `46024e005996495c65ef609368e11ab39c4222e3`; 33 declarations audited under `QIKVRTSpacetimeBridgeMathlib`; all within `[propext, Classical.choice, Quot.sound]`; log: `axiom-audit completed successfully`.
- All three acceptance checks ran in the same job on the same exact checkout SHA.
- Separate general workflow [QIKVRT CI run #53141437531](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/53141437531) failed in `Linux S1 native terminal production and smoke` (job ID `164563169419`) at “Verify and reuse original PR494 Docker carrier”: `HTTP Error 404: Not Found`; receipt reported `effect_ack_done: false` and `state: HOLD`. The general test job and browser jobs passed; dependent native OCI build/runtime steps were skipped. This is not one of the three Mathlib-extension checks and is not represented as passing.
- **Scope of PASS:** only the controls and declarations under `formalization/QIKVRT_SpacetimeBridge_Mathlib_v1` covered by this workflow. This is not a repository-wide proof of compliance and does not establish empirical truth, universal ontology, branch protection, or third-party acceptance.
