# WS1 – Workspace intake and GitHub quota

Source basis: [receiver snapshot](../20261101-quota-repair/README.md), SOURCE.zip Git blob c149d696480b48ae3832b17448a8c8c89b24aa55. This directory contains proposed source and tests only. It does not update the running site.

## Authority checks

The receiver reads the tree from the fresh workflow run's head_commit.tree_id and checks head_commit.id and head_sha against the signed SHA. Missing or malformed subjects fail closed. The separate immutable Git commit GET is removed. Tree provenance changes from a separate commit lookup (up to 600 seconds in cache) to the current run read. The run is still fetched on every admission. Both live main fences, contract blob and size checks, 600-second contract cache and 60-second issuer-key cache are unchanged. The existing D1 quota stop still applies.

In the isolated provider fixture the cold path issues four GitHub requests instead of five, plus the issuer request. Warm admissions still need two main fences and one run read. The shared production budget and competing dashboard traffic have not been measured. No credential was added.

From this directory with Node 24, run `node --experimental-transform-types tests/ws1.mjs` for the isolated signed admission tests. The updated Workerd suite in tests/authority-identity.mjs belongs in the complete receiver checkout with its original dependencies. It was not run here.

## Executor behavior

Under the existing job lock a validated 403 with zero remaining or a 429 with a numeric reset creates a HOLD retaining the server epoch. The job saves a sanitized checkpoint separately from the acceptance artifact. The next eligible main push, executor dispatch or already subscribed same-repository main workflow completion checks this state. A completion alone cannot start intake without a due HOLD. No additional timer or dispatch is installed. There is no guaranteed wake time in the absence of an event.

After the reset plus five seconds, the first admitted run reserves the reset in an immutable claim artifact before obtaining the workspace identity. It checks the reservation against its own run and HEAD. A new reset can be claimed separately. Success clears the stop only after acceptance readback. A crash after reservation with no successor checkpoint leaves that reset consumed and the result unresolved. This conservative policy requires reconciliation rather than silently sending a duplicate. The job depends on Actions artifact availability, ordering and retention (90 days requested). It does not assert an atomic transaction between GitHub and the external workspace.

The pinned task stays on version 2. Run `python3 -B -m unittest tests.test_qikvrt_workflow_executor_mesh_contract.WorkspaceTaskIntakeTests` in the repository. Production recovery, independent acceptance and EAP/EMP remain open.
