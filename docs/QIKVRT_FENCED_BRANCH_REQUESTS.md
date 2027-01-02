# Fenced branch requests

Existing branches change only through `.github/workflows/qikvrt_fenced_branch_request.yml`. A branch ruleset rejects every other update, deletion and non-fast-forward push. Only GitHub Actions bypasses it; the Owner account may bypass only by merging a pull request. Every Claude session pushes as the Owner account, so a session cannot update an existing branch directly.

## Invariant

At most one admitted writer per point in time: every update takes the single lease of `tools/qikvrt_writer_fence.py` and publishes in one atomic `updateRefs` together with the fencing control ref. A concurrent or stale request fails closed and is not retried.

## Admission

`tools/qikvrt_fenced_branch_request.py` admits a request only if

- the target is the head branch of exactly one open same-repository pull request into `main` (never `main` itself),
- the branch head equals `expected_head` (compare-and-swap),
- `candidate_head` is a strict fast-forward of that head, so no commit is lost,
- `request_ref` points at `candidate_head`: a new branch under `qikvrt-request/` (for sessions whose proxy only allows branch pushes) or a ref under `refs/qikvrt/requests/`.
- Request and `preserve/` branches are never targets.

## Requesting an update

```sh
git push origin <candidate>:refs/heads/qikvrt-request/<branch>/<unique-id>
gh workflow run qikvrt_fenced_branch_request.yml --ref main \
  -f target_branch=<branch> -f expected_head=<current head> \
  -f candidate_head=<candidate> -f request_ref=refs/heads/qikvrt-request/<branch>/<unique-id>
```

The run summary reports `FENCED_BRANCH_PUBLISHED`, or `HOLD` with the reason; a `HOLD` fails the run.

## Limits

- New branches may still be created by a direct push; only their later updates are fenced.
- `GITHUB_TOKEN` cannot change files under `.github/workflows/`; such candidates need a pull request from a new branch.
- The lease is repository-wide; while another fenced writer holds it, a request returns `HOLD`.
