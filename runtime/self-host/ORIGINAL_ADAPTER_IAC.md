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

## Capability reply channel

So that the missing connectivity of this node is itself an object of autonomous
recovery (Owner 27.12.2026) and not an unaskable holder, the registered holder
`original-linux-user-session` answers on its own channel
`communication/original-linux-session`. After local admission, for each host
binding it holds in `state/autonomy/EXECUTION_CAPABILITIES_V1.json`
(`linux-host-mtls`, `ionos-dns-api-key`), the adapter publishes, through the
same existing REST handoff that writes the five `qikvrt-production` bindings, a
branch under `refs/heads/communication/original-linux-session/<id>` carrying
`qikvrt/capability-replies/<binding>.json`:

```json
{"schema": "qikvrt_capability_reply_v1", "binding": "<binding>",
 "peer": "original-linux-user-session", "query_sha256": "<the current query digest>",
 "holds": true, "can_execute_in_place": true, "evidence": "<non-secret host-side proof>"}
```

`query_sha256` is the digest of the current question from
`state/autonomy/CAPABILITY_QUERIES_V1.json`; a stale answer is ignored by
`binding_state()`. The reply carries **no** credential material — only whether
the admitted host session holds the binding and can run its operation in place,
with non-secret evidence. The Mega-ST executor reads this branch exactly as it
reads any peer channel (`handle_peer_binding_readback`); a missing reply keeps
the obligation open and never asserts a human is required. Publishing a reply is
NOT `EFFECT_ACK_DONE`; the productive effect is verified independently.
