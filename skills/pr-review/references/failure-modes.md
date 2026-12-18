# Failure modes seen in the wild

Each entry leads with the **signature** — what you actually observe — because the whole
value here is recognising a known shape instead of re-deriving it. Read this when a PR is
behaving strangely; skip it when things are going normally.

## Green PR, broken merge result

**Signature:** `mergeable: true`, CI fully green on the PR head, but the branch is behind
main — and merged onto current main it will not build.

A branch cut before another PR landed added a helper to the end of a file; main meanwhile
grew its own copy higher up. Git merged both additions with no textual conflict, so nothing
flagged it, and the merged result failed with a redeclaration error.

Any language with a one-definition rule can do this; duplicate definitions and duplicate
imports are the common shapes. `git diff origin/main...HEAD` (three-dot) shows the diff
against the *merge base*, so it happily displays an addition that is really a redeclaration.

**The habit that catches it:** test-merge onto fresh `origin/main` in a throwaway worktree
and re-run the full gate on that result before merging. Check whether a helper the PR "adds"
already exists on current main. If the merged result is broken, bring the PR branch current
and push the fix to it as a new commit (skill §6).

## Unmergeable PR that merges cleanly by hand

**Signature:** merge API returns HTTP 405; `mergeable: false`; but a local test merge is
conflict-free.

The instance's stored conflict-check state wedged after main moved. Close/reopen does not
clear it. `POST /pulls/$N/update?style=rebase` does, on any PR in a repo we own — it
rebuilds the branch on current main server-side. If it fails, any new push to the PR branch
re-runs the check; `references/gitea.md` has the procedure.

**But confirm it is a phantom first** — `mergeable: false` is more often genuine conflicts.
The memorable case was agent branches predating a merged PR re-delivering the same migration
from a parallel lineage, producing real add/add conflicts in four files. Do the test merge
in a throwaway worktree before concluding the flag is wedged.

When a branch carries a whole duplicate lineage of work already on main, rebase it onto
`origin/main` — git drops the already-applied commits — resolve what is left, and push with
`--force-with-lease` to the same PR.

## Replayed PRs

**Signature:** a trail of closed PRs titled "(replay of #N)", each carrying the same payload
on a fresh branch, with the review thread and CI history split across them.

Replaying a behind or conflicting PR onto a new branch threw away 26 of the 78
`stumpcloud/ansible` PRs since #600, one change taking seven PRs. Every one of them could
have been brought current in place.

**The habit:** fix the PR on its own branch — forge update (rebase or merge style), merge
`main` in and resolve, or rebase and push with `--force-with-lease`, whichever is fastest
(skill §6). The PR number, review thread and CI history stay put.

## Every PR in the repo fails the same check

**Signature:** several unrelated PRs, all with green tests, all unmergeable on one shared
check — and that check dies in about three seconds.

The chain that produced it: an action pinned `docker://…/gitea-aibot:v6`; `:v6` was never
published because its own build could not authenticate to the registry; consumers' jobs died
on `failed to resolve reference`; and branch protection required the glob `*pull_request*`,
which matched the aibot job as well as the real CI jobs. Every PR in the repo was silently
unmergeable for two weeks.

**Two habits:** a check failing in ~3 seconds is infrastructure — an image pull, an auth
failure — not the PR's code, so read the log before touching the branch. And when *every*
PR fails the *same* check, stop reviewing PRs and go find the shared cause.

Also worth knowing: an `action.yml` tag bump triggers no rebuild unless `action.yml` is in
the workflow's `paths:` filter. That is how a reference to an unbuilt image ships unnoticed.

## Lint red in CI, clean locally

**Signature:** `make lint` passes on the laptop, the same commit fails `lint` in CI, and the
reported check is an info- or style-level one.

CI runs the linter from Ubuntu apt while the laptop uses Homebrew, and the two builds
disagree about checks that are off-by-default in newer releases. Seen twice with shellcheck:
SC2002 (useless `cat`) and SC2015 (`A && B || C`).

**Fix the drift, not the line.** Pin the severity in the `make lint` target
(`shellcheck --severity=warning …`) so local green means CI green, rather than sprinkling
per-line disables that just defer the next false red. Warning-and-above is where the real
bugs live and both builds agree there.

Generalises beyond shellcheck: any linter installed from two different package sources will
eventually do this.

## "Tests pass" on a branch whose CI is red

**Signature:** the PR body asserts green; the forge disagrees.

The description is a claim. So are "no behavior change," "fixes the bug," and "verified
manually." Past sweeps found a health check reporting a listener that never bound, a config
key silently ignored so the wrong program ran, and documented examples that do not execute.
Reproduce the bug, apply the branch, reproduce again.

## `make test lint` green, CI red

**Signature:** you ran the obvious targets, CI ran something more.

`make check` often includes a race or vet target that `test` and `lint` do not. Prefer
`make check` where it exists, and when in doubt read the workflow file — it is the authority
on what CI actually runs, and it is a two-minute read.

## A 500 from the forge that still committed

**Signature:** `POST /pulls/$N/reviews` returns 500; retrying double-posts the review.

The write succeeded and the panic happened in the post-write notifier. If the stack shows
frames below `services/notify/…`, the primary write committed. Re-read state before
retrying any forge write that 500s.

Related: a single malformed Actions run row can 500 `/actions/runs` for an entire repo, and
it looks intermittent because a small `limit` skips the bad row.

## Push 403 that is not a permissions problem

**Signature:** `git push` over HTTPS to `github.com/joestump/*` returns
`403 Permission denied to joestump`, while the same token reads the API and creates refs
fine.

The OAuth token has git-push disabled despite its `repo` scope. Push over SSH for
`joestump/*`; `stump-wtf/*` over HTTPS is unaffected. Re-authenticating the API does not fix
it, so do not spend time there.

## Work pushed to the mirror

**Signature:** the push succeeds, the PR opens, everything looks normal — and the branch is
gone after the next mirror sync.

A clone made from the mirror is indistinguishable from a canonical one until you read
`git remote -v`. Check the remote before your first push, and check the owner spelling:
`stump.wtf` (Gitea, canonical) versus `stump-wtf` (GitHub, mirror).

## Green PR, red main

**Signature:** the PR gate was green, the merge succeeded, and the failure arrives minutes
later on `main`.

Deploys, releases, container publishes, docs-site builds and pages deploys are commonly
gated to `push` on `main` and never run on a pull request. A change that breaks the docs
build or a deploy therefore merges fully green. One concrete case: a Docusaurus site was
only built on main, so a broken content transform shipped unnoticed and only surfaced after
landing.

**The habit:** after merging, poll main's new head until every context settles — including
the push-only ones — and read the workflow files so you know which jobs only exist there. If
main goes red, fixing it is part of the same job. The durable fix is usually to make the
missing job run on pull requests too, which is worth proposing as its own PR.

On infra repos a merge to main *is* the deploy, so a red main can mean a service is down
rather than a build being broken — that may warrant an incident writeup alongside the fix.
