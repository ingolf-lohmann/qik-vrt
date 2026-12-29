<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
# Original-host REST adapter: systemd user-service IaC candidate

This is an **opt-in, original-user-host** unit template for the existing
`production-environment` REST implementation. It neither creates credentials,
registers an IdP, changes DNS, deploys containers nor establishes runtime admission.
It is not a substitute for the native Terminal/Transputer or EAP.

**Identity binding:** use only the admitted original Linux user whose SSO profile,
OS Secret Service session and private material are already registered. It must
run through that user's `systemd --user` manager (not a new system user).
Confirm that this manager actually has access to the original D-Bus/Secret
Service session and registered OIDC origin. User lingering alone is not evidence
of an accessible Secret Service or of admission.

Render `qikvrt-original-adapter.service.in` using independently verified
**non-secret host facts**: exact sealed package root, Python executable with
original pinned SSO dependencies, and absolute path to the original protected
environment file. Do not derive these from untrusted PR inputs. Never put the
private environment file, credentials or browser state into Git.

The protected environment must retain the existing expiring API credential,
repository and principal, `QIKVRT_SSO_STATE_DIR`,
`QIKVRT_SSO_AUTH_CONFIG`, optional SSO profile and optionally BOTH
`QIKVRT_PRODUCTION_MATERIAL_SOURCE` and
`QIKVRT_PRODUCTION_MATERIAL_SOURCE_SHA256`. Original OS Secret Service,
profile writer lock, and independently approved host-material files must
remain available to that user. The adapter validates authorization/material
before provider writes. Binding is fixed to the registered original listener `127.0.0.1:8766`; the private environment cannot override that socket. NEVER expose port 8766.

After independent original-host identity/admission and unit render review,
execute **as that original user, with the original session**:

```sh
mkdir -p "$HOME/.config/systemd/user"
install -m 0644 rendered-qikvrt-original-adapter.service \
  "$HOME/.config/systemd/user/qikvrt-original-adapter.service"
systemctl --user daemon-reload
systemctl --user enable --now qikvrt-original-adapter.service
systemctl --user is-active qikvrt-original-adapter.service
```

Use the existing authenticated local `/personal/` SSO login and original
`productionEnvironmentReadback` GET at the same registered loopback origin.
Only after exact Main/source/material admission may the existing REST handoff
write the five scoped protected GitHub `qikvrt-production` bindings. Proceed
with the existing mTLS `container-host-identity` GET `/v1.45/info`, protected
container deploy, HTTPS/runtime and native EAP readbacks. All remain
independent acceptance gates.

**Fail closed:** absent host identity, inaccessible original SSO/Secret Service,
unavailable private material, unclean source, wrong loopback origin or failed
startup leaves production unchanged. Unit activation is NOT `EFFECT_ACK_DONE`.

## How this node answers

Corrected 27 December 2026 (issue #765, comment 8123721072). The earlier text said
that the adapter publishes a reply branch. It does not: no code for it exists, and
its fixed REST allowlist (`tools/qikvrt_authority_credentials.py`,
`ProductionEnvironmentAPI.call`) refuses to create refs or contents. That list
stays as narrow as it is.

**`linux-host-mtls` is answered by effect.** After admission the adapter hands the
five scoped bindings to the protected `qikvrt-production` environment. The job
"Original Linux host identity and admitted deployment via mutual TLS REST" of
`qikvrt_ci.yml` authenticates with exactly these bindings. The job is also green
on `HOLD_PROTECTED_INPUT_DELIVERY`, without any host contact, so only its step
"Authenticated original host identity receipt verified" proves the handover.
The Mega-ST executor reads that step (`delivery` in
`state/autonomy/EXECUTION_CAPABILITIES_V1.json`) and takes it as the holder's
answer. No second message and no wider permission is needed.

**`ionos-dns-api-key` has no such handover** and stays open.

A holder that can write its own branch below
`refs/heads/communication/original-linux-session/` may still answer there, in
`capability-replies/<binding>.json`:

```json
{"schema": "qikvrt_capability_reply_v1", "binding": "<binding>",
 "peer": "original-linux-user-session", "query_sha256": "<the current query digest>",
 "holds": true, "can_execute_in_place": true, "evidence": "<non-secret host-side proof>"}
```

`query_sha256` is the digest of the current question from
`state/autonomy/CAPABILITY_QUERIES_V1.json`; a stale answer is ignored. No answer
carries credential material. A missing one keeps the obligation open and never
asserts that a human is required. An answer is NOT `EFFECT_ACK_DONE`; the
productive effect is verified independently.
