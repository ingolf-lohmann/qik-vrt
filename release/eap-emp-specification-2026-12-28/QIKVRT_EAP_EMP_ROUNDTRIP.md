<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT: EAP and EMP, the specifications and the round trip

**Author:** Ingolf Lohmann · **Date:** 28 December 2026 · **Status:** specifications as Internet-Drafts, one implementation, no independent second implementation.

Deutsche Kurzfassung: Dieses Dokument bündelt die Spezifikation des Effect Acknowledgement Protocol (EAP) und des Effect Management Protocol (EMP) in der Form von Internet-Drafts. Es zeigt Schritt für Schritt, wie eine vom Menschen autorisierte Verpflichtung ausgeführt, unabhängig nachgelesen, quittiert und verbucht wird, und verweist für jeden Schritt auf laufende Software in einem festen Stand des öffentlichen Repositorys.

## 1. What this record contains

| File | What it is |
|---|---|
| `draft-lohmann-qikvrt-effect-ack-03.txt`, `.xml` | EAP, revision -03: canonical text and source, byte-identical with the copies in the IETF archive |
| `draft-lohmann-qikvrt-effect-management-00.txt`, `.xml` | EMP, revision -00, in the same form; not submitted to the IETF at its date |
| `QIKVRT_EAP_EMP_ROUNDTRIP.md` | this document |
| `SPECIFICATION_MANIFEST.json` | the specification and documentation files with size and SHA-256, their sources, and the links to the software |
| `EVIDENCE_READBACK.json` | what was read and run on 28 December 2026 for the statements below |
| `CLAIM_MATRIX.json`, `MACHINE_PROOF_BUNDLE.json`, `SOURCE_EVIDENCE_BINDINGS.json`, `BOUNDARY_TESTS.json` | every statement of this record with its class, its evidence and its limit |
| `PREPUBLICATION_RETURN_RECEIPT.json`, `ZENODO_METADATA.json`, `LICENSE_NOTICE.md`, `CC-BY-NC-ND-4.0.txt` | return of the exact candidate to the author before publication, the metadata of the record, and the rights |
| `verify_package.py` | checks the files of this record against the manifest |

EAP answers one question: may this information unit take effect, and was this effect independently observed? Its record has five outcomes, and only `EFFECT_ACK_DONE` permits ordinary release.

EMP answers what a single acknowledgement cannot: is every authorized obligation still accounted for, is it pursued, and was it fulfilled at most once? An obligation is fulfilled only by a valid `EFFECT_ACK_DONE` record for exactly this obligation.

## 2. The round trip

The software state for all links is commit `1d69ebd6c4de0c2ff4d680df983c54664340d4e4` of `ingolf-lohmann/qik-vrt`.

| Step | What happens | Specified in | Working software |
|---|---|---|---|
| 1 Authorize | The principal puts an obligation into the catalogue. Its digest is its identity. | EMP 4 | [`docs/QIKVRT_BACKLOG.json`](https://github.com/ingolf-lohmann/qik-vrt/blob/1d69ebd6c4de0c2ff4d680df983c54664340d4e4/docs/QIKVRT_BACKLOG.json), `item_digest` in [`tools/qikvrt_backlog_executor.py`](https://github.com/ingolf-lohmann/qik-vrt/blob/1d69ebd6c4de0c2ff4d680df983c54664340d4e4/tools/qikvrt_backlog_executor.py) |
| 2 Claim | One executor is admitted by compare-and-swap. It gets an epoch and a lease. | EMP 6.1 to 6.3 | `claim` in [`tools/qikvrt_megast_executor.py`](https://github.com/ingolf-lohmann/qik-vrt/blob/1d69ebd6c4de0c2ff4d680df983c54664340d4e4/tools/qikvrt_megast_executor.py) |
| 3 Execute | The executor acts, or only prepares a change of external state. | EMP 7, 8 | `inside`, `execute`; admission decision in [`src/cloud_transputer/m68k_executor_admission.c`](https://github.com/ingolf-lohmann/qik-vrt/blob/1d69ebd6c4de0c2ff4d680df983c54664340d4e4/src/cloud_transputer/m68k_executor_admission.c) |
| 4 Verify | A second machine observes the subject again and evaluates the EAP gate. | EMP 7, EAP 4 | `verify`, `effect_protocol`; EAP state machine [`src/qikvrt_effect_ack.py`](https://github.com/ingolf-lohmann/qik-vrt/blob/1d69ebd6c4de0c2ff4d680df983c54664340d4e4/src/qikvrt_effect_ack.py), C core [`src/effect_ack_core.c`](https://github.com/ingolf-lohmann/qik-vrt/blob/1d69ebd6c4de0c2ff4d680df983c54664340d4e4/src/effect_ack_core.c) |
| 5 Apply | Only for a confirmed preparation, under the same lease, the change is made once. | EMP 8 | `apply_effect` and its adapters |
| 6 Release | Receipts are persisted, the lease returns. | EMP 6.4 | `release` |
| 7 Manage | The history is folded into the ledger. Every stored EAP record is verified again. | EMP 10 | [`tools/qikvrt_megast_effect_management.py`](https://github.com/ingolf-lohmann/qik-vrt/blob/1d69ebd6c4de0c2ff4d680df983c54664340d4e4/tools/qikvrt_megast_effect_management.py) |
| 8 Continue | A new completion triggers a new determination of what is possible. Unchanged blocked obligations are not repeated. | EMP 9 | `discover_after_release`, `due`, `ready_items` |

The steps run as jobs of one workflow: [`.github/workflows/qikvrt_backlog_executor.yml`](https://github.com/ingolf-lohmann/qik-vrt/blob/1d69ebd6c4de0c2ff4d680df983c54664340d4e4/.github/workflows/qikvrt_backlog_executor.yml).

## 3. One real round trip in the public history

Obligation `REL2`: replace the description of the release `v2026.12.26-repository-source-1.0.0` by a reference to its release notes.

| Step | Public record |
|---|---|
| Claim, epoch 85 | control commit `154305ef9da31f771149320304fa16ce054713c0`, 2026-12-28T02:41:34Z |
| Prepare, confirm, apply | run [52211280528](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52211280528); operation `PATCH releases/498167766 body` at 02:43:13Z; description before `sha256:416e6ecb…`, after `sha256:bc84050e…` |
| Release, epoch 85 | control commit `bda2326b3b0dcb29162fc8e5be45ec8fc4516a5b`; the receipt says the effect awaits its read-back |
| Claim, epoch 86 | control commit `3a0731ad5a80caeaaa7368d994f05c76f4453cbf` |
| Read back and verify | run [52211548331](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/52211548331); EAP record `EFFECT_ACK_DONE`, input `megast:ingolf-lohmann/qik-vrt:86:REL2`, protocol hash `sha256:9285327677dce534450e4326d63d6936e09484157f8663a7bd991384592cf67e` |
| Release, epoch 86 | control commit `3530774daeec0c340018e09a0cd4ca7ebea3a244`, 02:45:39Z |
| Ledger | entry `REL2@d8e3e9db…` is `FULFILLED` in epoch 86 with the same protocol hash |

The changed subject is public: <https://github.com/ingolf-lohmann/qik-vrt/releases/tag/v2026.12.26-repository-source-1.0.0>.

The owner of the repository decided this one operation on 28 December 2026. The executor made it and read it back without a person starting a step.

## 4. How to follow it yourself

```sh
git clone https://github.com/ingolf-lohmann/qik-vrt && cd qik-vrt
git checkout 1d69ebd6c4de0c2ff4d680df983c54664340d4e4
make conformance
python3 -B -m unittest tests.test_qikvrt_megast_executor tests.test_qikvrt_megast_rehearsal \
  tests.test_causal_blocker_isolation tests.test_event_driven_continuation \
  tests.test_qikvrt_release_description_effect tests.test_source_candidate
```

On 28 December 2026 this gave 73 and 185 passing tests in the environment that `EVIDENCE_READBACK.json` records.

The live records need no account:

- control record: <https://api.github.com/repos/ingolf-lohmann/qik-vrt/git/ref/qikvrt/megast-executor/control>
- ledger: <https://api.github.com/repos/ingolf-lohmann/qik-vrt/git/ref/qikvrt/megast-effect-management/ledger>
- a control commit and its `state.json`: `https://api.github.com/repos/ingolf-lohmann/qik-vrt/git/commits/<sha>`, then its tree and blob
- page for humans: <https://ingolf-lohmann.github.io/qik-vrt/live/>

Ledger on 28 December 2026 through epoch 105: 39 obligation identities, 23 fulfilled, no open violation. Five violations recorded earlier were withdrawn after re-evaluation; the ledger keeps them as withdrawn.

## 5. What this record does not claim

- EAP -03 is an individual Internet-Draft. It is not an RFC, not an IETF standard and not IETF consensus.
- The repository also holds a later candidate revision -04 of the EAP draft. It has not been submitted to the IETF and is not part of this record.
- EMP -00 has not been submitted to the IETF.
- There is one implementation. Interoperability with an independent implementation is not shown.
- The tests show the named behaviours. They do not prove that the implementation meets every requirement of the specifications.
- The implementation runs on hosted runners. Operation on the author's own production host is not verified.
- The principal is named, not cryptographically authenticated.
- No peer review, no independent reproduction.

## 6. Rights

Documentation of this record: CC BY-NC-ND 4.0, © 2026 Ingolf Lohmann. The Internet-Draft texts additionally carry the notices they contain. The linked software has its own licence in the repository (PolyForm Noncommercial 1.0.0 unless a file says otherwise); this record grants no rights to it.

The text of the EMP draft and of this document was prepared with the AI assistant Claude (Anthropic) on the author's instruction.
