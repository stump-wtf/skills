# Gitea mechanics (gitea.stump.rocks, Gitea 1.27)

Every call goes through the `tea` CLI: a subcommand where one exists, `tea api` for the rest.
Never `curl` with `$GITEA_TOKEN` and never a Gitea MCP — the token is not set in agent shells,
so a curl write fails silently. tea keeps its own credential. Verified against Gitea 1.27.0.

```bash
tea <subcommand> --login gitea.stump.rocks --repo $O/$R …
tea api --login gitea.stump.rocks [-X METHOD] [-d @body.json] repos/$O/$R/…   # no subcommand
```

`tea api` paths are relative to `/api/v1/`. **`tea api` exits 0 even on an HTTP error** (a 404,
for one), so read the response body (`.message`), never the exit code. Never `tea --debug` or
`tea api -i`: both dump raw HTTP detail into the transcript, and debug output can carry the auth
header.

## Finding work

```bash
tea api --login gitea.stump.rocks "repos/$O/$R/pulls?state=open&limit=50" \
  | jq -r '.[] | "\(.number)\t\(.mergeable)\t\(.draft)\t\(.user.login)\t\(.title)"'
```

`tea pr ls --login gitea.stump.rocks --repo $O/$R` is the human-readable version. Skip drafts.
Skip PRs you already reviewed whose head has not moved since — re-reviewing an unchanged branch
every sweep is noise.

## Reading a PR

| What | Call (`tea api --login gitea.stump.rocks …`) |
|---|---|
| The PR | `repos/$O/$R/pulls/$N` |
| Unified diff | `repos/$O/$R/pulls/$N.diff` (also `.patch`) |
| Changed files | `repos/$O/$R/pulls/$N/files` |
| Commits | `repos/$O/$R/pulls/$N/commits` |
| Existing reviews | `repos/$O/$R/pulls/$N/reviews` |

Fetch the head locally — Gitea exposes PR heads under `refs/pull/<N>/head`:

```bash
git fetch origin "refs/pull/$N/head:refs/remotes/origin/pr-$N"
git worktree add <path> -b review-$N origin/pr-$N
```

## CI status

The combined status for a commit:

```bash
SHA=$(tea api --login gitea.stump.rocks "repos/$O/$R/pulls/$N" | jq -r .head.sha)
tea api --login gitea.stump.rocks "repos/$O/$R/commits/$SHA/status" \
  | jq '{state, contexts: [.statuses[] | {context, status, target_url}]}'
```

`state` is `success`, `pending`, `failure`, or `error`. Poll it until it leaves `pending`.

Note the combined status for a SHA merges contexts from **both** the `pull_request` and
`push` events, so on a merged commit you will see roughly twice the contexts you saw on the
PR. Read the suffix in each context name (`… (pull_request)` vs `… (push)`) when you need
to know which gate you are actually looking at — this matters for §9 of the skill, where
the push-only contexts are the whole point.

## Actions runs and logs

Job logs **do work** on this instance (a stale note claiming they 404 was corrected on
2026-08-08). Read them rather than reproducing CI locally or guessing from a status line:

```bash
tea api --login gitea.stump.rocks "repos/$O/$R/actions/runs?limit=10" | jq -r '.workflow_runs[] | "\(.id)\t\(.status)\t\(.conclusion)\t\(.display_title)"'
tea api --login gitea.stump.rocks "repos/$O/$R/actions/runs/$RUN/jobs" | jq -r '.jobs[] | "\(.id)\t\(.name)\t\(.conclusion)"'
tea actions runs logs --login gitea.stump.rocks --repo $O/$R --job $JOB $RUN
```

Filter runs for main after a merge with `?branch=main`. The runs *list* needs auth even on a
public repo — anonymously it 401s and reads as "no CI ran".

**`/actions/runs` can return 500 rather than 404.** One malformed run row panics the API
converter and takes down the listing for the whole repo; it looks intermittent because a
small `limit` skips the bad row. Bisect `limit` (1, 2, 4, 8 …) to prove it is one row, walk
`?limit=1&page=N` to find it, then delete it with
`tea api --login gitea.stump.rocks -X DELETE repos/$O/$R/actions/runs/<id>`. Deleting the run
does **not** retract its commit status — a wedged red check stays red on the PR, and posting
a fake `success` over it is not the fix.

## Posting the review

```bash
jq -n --rawfile b review.md '{event:"COMMENT", body:$b}' \
  | tea api --login gitea.stump.rocks -X POST "repos/$O/$R/pulls/$N/reviews" -d @-
```

`event` is one of `APPROVED`, `COMMENT`, `REQUEST_CHANGES`, `PENDING`, `REQUEST_REVIEW`.
Optional `comments: [{path, body, new_position}]` attaches line comments to the same review.

**A 500 from a write may still have committed.** The panic is sometimes in the post-write
notifier, below `services/notify/…` in the stack — the review itself landed. Re-read the
reviews list before retrying, or you double-post.

**Requesting a reviewer** has no tea subcommand:

```bash
tea api --login gitea.stump.rocks -X POST "repos/$O/$R/pulls/$N/requested_reviewers" \
  -d '{"reviewers":["joestump-agent"]}'
tea api --login gitea.stump.rocks "repos/$O/$R/pulls/$N" | jq -r '[.requested_reviewers[].login]'
```

Read the PR back: `tea api` exits 0 on a failed request, so the read-back is the proof.

## Labels

```bash
tea labels ls --login gitea.stump.rocks --repo $O/$R
tea api --login gitea.stump.rocks -X POST "repos/$O/$R/issues/$N/labels" -d '{"labels":[<id>]}'
```

Label IDs are per-repo — resolve `feature`/`bug`/`toil` by name every time. A number copied
from another repo silently applies the wrong label.

## Branch protection

```bash
tea api --login gitea.stump.rocks "repos/$O/$R/branch_protections" \
  | jq '[.[] | {branch_name, enable_status_check, status_check_contexts, required_approvals, merge_whitelist_usernames}]'
```

Read this before concluding a red check is optional. `status_check_contexts` accepts globs,
and a pattern like `*pull_request*` makes every advisory-looking job load-bearing for every
PR in the repo.

## Merging

**Merge-train repos are the exception: approve on green CI and stop** — no merge, no
`merge_when_checks_succeed`. Which repos, and why, is §8 in `references/landing.md`. To cancel an
auto-merge armed by mistake on any repo:

```bash
tea api --login gitea.stump.rocks -X DELETE repos/$O/$R/pulls/$N/merge
```

```bash
tea api --login gitea.stump.rocks -X POST "repos/$O/$R/pulls/$N/merge" \
  -d '{"do":"rebase","delete_branch_after_merge":true}'
```

`do` is one of `merge`, `rebase`, `rebase-merge`, `squash`, `fast-forward-only`,
`manually-merged`. Prefer `rebase` or `squash` for a linear history. `head_commit_id` guards
against merging a head that moved under you. There is also `merge_when_checks_succeed`, but
prefer polling and merging yourself — you need to be present afterwards to watch main
anyway, and an auto-merge that fires while you are gone leaves nobody watching.

Confirm it landed by reading the PR back (`.merged`), not by the command's exit code.
**HTTP 405 means Gitea is refusing the merge** — a missing approval, a required check that is
not green, a protection rule blocking an outdated branch, real conflicts, or the wedged flag
below. Read `branch_protections` and do the skill §6 test-merge to tell which.

**405 with `mergeable: true` is the outdated-branch case**, and it is the common one. The
answer is to update the PR branch, whoever authored it — rebase style preferred, merge style
fine:

```bash
tea api --login gitea.stump.rocks -X POST "repos/$O/$R/pulls/$N/update?style=rebase"
```

Then let CI re-run on the new head and re-approve it (`dismiss_stale_approvals` drops the
old approval, by design). If the forge update hits a conflict, resolve it on the PR branch
itself — merge `origin/main` in, or rebase and push with `--force-with-lease` (skill §6).

### When `mergeable: false` is a lie

This flag lies in both directions.

`mergeable: false` is *usually genuine conflicts*. Confirm before concluding anything else:

```bash
git merge-tree --write-tree origin/main <head>    # exits clean → phantom
```

If it really is a phantom (the stored conflict-check state wedged after main moved),
close/reopen does **not** help. Update the branch instead, on any PR in a repo we own:
`tea api -X POST …/pulls/$N/update?style=rebase` (or `style=merge`) rebuilds the branch on
current `main`, which re-runs the conflict check as a side effect. If that fails, push any
new commit to the PR branch — a local rebase pushed with `--force-with-lease` works too.
Never replace the PR with a new one.

`mergeable: true` is the more dangerous direction — it says nothing about whether the
*merged* result compiles when the branch is behind main. Test-merge and re-gate in a
throwaway worktree regardless (§6 of the skill).

## Repo topics

Topics are per-host metadata and are **not** replicated by the push mirror, so they must be
set on each side. Adding one does not disturb the others:

```bash
tea api --login gitea.stump.rocks -X PUT "repos/$O/$R/topics/canonical-gitea"
```

Tag the canonical copy `canonical-gitea` or `canonical-github`; tag a mirror with
`downstream-mirror` *plus* the same `canonical-*` topic pointing at its twin.
