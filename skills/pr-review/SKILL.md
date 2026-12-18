---
name: pr-review
description: >-
  Review a pull request end to end and land it: read the diff properly, verify the claims by
  running the code, push the fixes yourself as new commits, test-merge against fresh main,
  approve, merge on green, then wait and watch main go green afterwards. Use for ANY request to
  review, approve, merge, or code-review --fix a PR or MR on Gitea or GitHub, including review
  these PRs, merge on green, look at this pull request, a bare PR URL, the /pulls page of a repo,
  clear the PR backlog, a scheduled PR sweep, or a review request arriving as a Signal ping or
  Switchboard todo (claim it first). Also load before pushing fixes to the branch of someone
  else, when a PR is stuck unmergeable or CI is red, or when main breaks after a merge. Harness-
  and model-agnostic: assumes only a git checkout and some way to reach the forge API.
license: MIT
metadata:
  family: "review"
---

# Reviewing a pull request through to a green main

**The deliverable is a merged PR and a main branch that is still green afterwards.** Both ends get
skipped, and both cost real time:

- A review that ends in a list of complaints is unfinished work. In a repo we own, the fix is ours
  to push — a round-trip to the author is slower than the fix, and the code is ours either way.
- A merge is not the finish line. The workflows that run on `main` are not the ones that ran on the
  PR, so a fully green PR can break `main` seconds after it lands. Watching that is the same job.

> confirm the repo is canonical → isolate in a worktree → scope the review → read the diff →
> verify by running it → push your fixes as new commits → test-merge and re-gate → comment and
> approve → merge on green → **watch main settle** → report.

## Harness- and model-agnostic

Assumes only a git checkout and one CLI per forge. Never `curl` with a token (`$GITEA_TOKEN` is not
set in agent shells, so writes fail silently), and never a Gitea or GitHub MCP. No code-review
command, helper agents, or particular model is assumed; use them if you have them.

| Need | Tool |
|---|---|
| Gitea | `tea … --login gitea.stump.rocks --repo <owner/repo>`; `tea api` for anything with no subcommand |
| GitHub | `gh … --repo <owner/repo>`; `gh api` for anything with no subcommand |
| Diffs, builds, tests | plain `git` and the repo's own `make` targets |

## 0. Point yourself at the right repository first

Most repos exist **twice** and only one copy is real. Work on the mirror and nothing is rejected —
it is accepted, then force-overwritten by the next sync. Ask the repo, not the hostname:

- Topic `canonical-gitea` or `canonical-github` → that copy is the source of truth.
- Topic `downstream-mirror` → **this** copy is a mirror. Do not review, push, or merge here.
- No topics → fall back to the org (Gitea `stump.wtf`, `stumpcloud`, `joestump`, `joestump-agent`
  are canonical; GitHub `stump-wtf` is a mirror), say you inferred it, and add the missing topic.
- **`stump.wtf` (Gitea, dot) and `stump-wtf` (GitHub, hyphen)** are one project. The hyphen
  silently addresses the mirror; never "correct" one spelling into the other.
- **A clone of the mirror looks normal.** Check `origin` before your first push.

Review, fix, push, and merge freely in `stump.wtf`, `stumpcloud`, `joestump`, `joestump-agent`.
**Anywhere else, comment only:** never push to a third party's branch, and never open a PR against
another organization without explicit prior approval.

## 1. Work in a throwaway worktree

```bash
git fetch origin
git worktree add <path> <pr-branch>                 # inspect an existing branch
git worktree add <path> -b <branch> origin/main     # start new work
git worktree remove <path>                          # when the work lands
```

The checkout you land in is often on someone else's branch with a dirty tree: never `git stash` it,
never commit from it, leave it where it was. Keep the worktree invisible to git (`.gitignore` it).

## 2. Establish scope, and claim it, before reading anything

- **The patch and only the patch.** Pre-existing problems get filed, not folded in. A request to
  review a whole repo or backlog is different work: file tickets.
- **The reviewer is the opposite identity** — `joestump` reviews `joestump-agent`, and vice versa.
  A self-review is not a review: if you submitted it, say so and hand it off.
- **Claim before any work.** A request to your identity reaches every live session of it. Claim
  the Switchboard todo; for a bare Signal ping, claim the matching todo or post a one-line "taking
  it" reply first. If a sibling already owns it, stop.
- **Re-read `state`/`merged` before every expensive step** — a suite, a CI reproduction, a build.
  A PR that landed while you read the diff is a two-second exit (stumpcloud/stumpcloud#409). A
  second review is deliberate (asked for, recorded on the PR) or it does not happen.
- **The PR body is a claim, not evidence.** "Tests pass" and "no behavior change" are hypotheses.

## 3. Read the diff, looking for specific things

`git diff origin/main...HEAD` (three dots) diffs against the merge base: right for judging intent,
wrong for judging what merging produces (§6). The first three are where the real defects live:

1. **Correctness** — error paths, the empty, zero, and concurrent cases. Trace one path by hand.
2. **The claim/evidence gap** — for every behavioral claim, what would prove it? Do that in §4.
3. **Tests** — new behavior needs a test that fails on the parent commit. Add missing coverage.
4. **Scope discipline** — unrelated changes and reformatting hide the real diff.
5. **Secrets** — never merge one or `--no-verify` past a hook; a landed secret gets rotated.
6. **Conventions** — semantic commit prefixes, a branch prefix matching the label, dated-log comments.
7. **Issue references** — a bare `(#191)` resolves against the current repo.
8. **Docs and links** — a URL, not a name; docs move with the behavior they describe.

## 4. Verify by running it, not by reading it

Reproduce the bug, apply the branch, reproduce again. Run the gate CI runs: `make check` where it
exists (it often holds a race target `make test lint` lacks), else `make test lint`; when unsure,
the workflow file is the authority. No `make test`/`make lint`? Adding a thin Makefile is part of
your change. For anything user-visible, build it and exercise the real behavior. **Local green does
not imply CI green:** read the job log before touching the branch.

## 5. Fix what you find

In a repo we own, push the fix to the PR branch yourself. Anywhere else, comment only.

- **Separate commits from the author's**, and **say what you did** — the §7 comment is not optional.
- **Fix, don't redesign.** Nits, bugs, failing tests, missing coverage; architecture goes in the
  comment for the author to decide.
- The branch is yours to fix; the PR — its number, review thread and CI history — stays put.
- Commit messages explain the failure mode and carry a dated log line signed with your identity.

## 6. Test-merge against fresh main, then run the gate on the result

In a throwaway worktree, never on the PR branch, and never push what it produces:

```bash
git fetch origin
git worktree add --detach <tmp-path> origin/main
cd <tmp-path> && git merge --no-edit <pr-head>   # conflicts → git merge --abort
make check
cd - && git worktree remove <tmp-path>
```

A green PR behind main proves nothing: two branches can add the same helper, merge with no conflict,
report `mergeable: true`, and not compile. `mergeable: false` is usually real conflicts.

**A behind or conflicting PR is brought current on its own branch, by you**, whoever wrote it:
forge update (rebase style preferred), merge `origin/main` in, or rebase and `--force-with-lease`.
Pass the head SHA you last saw so a moved head fails the call. **Never replay a PR** onto a fresh
branch, and never force-push `main` or any protected branch.

## 7. Leave one summary comment, then approve

One review per pass: what you found (with the command and its output), what you fixed and in which
commits, what you deliberately did not fix and why, and how you verified. Its state matches your
decision: `APPROVED` only on a PR you will merge, `COMMENT` when a human is still needed,
`REQUEST_CHANGES` when it should not land as written. An approval covers the head it was given on;
when the head moves, read what changed and approve the new head. Label the PR `feature`, `bug`, or
`toil` by name. End the body with the attribution footer, filled in from the model and harness
actually running you (format in `references/review-and-verify.md`).

## 8. Merge when CI is green

**The merge gate is exactly two things:** the branch is up to date with its base, and CI is green on
that exact head.

- **Merge-train repos: approve on green CI and stop.** The train (ADR-0032) tests and merges its own
  tree; a hand merge or an armed auto-merge lands one it never tested. The agent's rendered rules
  list these repos under "Merge-train repos".
- **Approve, then merge, as two motions.** In between, re-verify `mergeable` and the head SHA, and
  poll the combined status out of `pending`. Prefer rebase or squash; delete the branch on merge.
  An armed auto-merge plus a late push silently drops commits.
- **Do not merge red.** A check that fails in ~3 seconds is infrastructure: read the log. When every
  PR fails the same check, stop reviewing PRs and fix the shared cause.
- **HTTP 405 while `mergeable` is `true`** is usually an outdated branch: update it (§6), let CI
  re-run, approve the new head, merge. Otherwise read branch protection and test-merge.

## 9. Wait and watch main go green

**This is the step that gets skipped.** Deploys, releases, image pushes, and docs builds commonly run
only on `push` to `main`, so a fully green PR can break them; on infra repos a merge *is* the deploy.
Get main's new head SHA and poll its combined status, with a bounded wait, until every context has
settled — including the main-only jobs the workflow files name. **If main goes red, it is yours:**
read the log and fix forward on a fresh branch, through this same skill. Report the merge only once
main is green, or say plainly that it is red and what you are doing about it.

**Working a backlog:** it is a queue, not a batch. Carry one PR all the way through before the
next, ordered by dependency, then size; settle duplicates first. After each merge the rest are
behind: bring each current, let CI re-run. Skip drafts and unmoved blocked PRs. One summary at the end.

## 10. Report what happened, or stop

Lead with the outcome and link every artifact. PR lifecycle events (opened, updated after review,
merged) get a short Signal note: emoji, one line, bare URL, no markdown. Silence for a no-op.

Stop and hand it to a human when a finding is architectural, the PR bundles unrelated concerns, CI
is red for a reason outside its scope, or the repo is someone else's. State the finding in the
review, say what decision you need, and move on.

## References

Resolve each path against this skill's own directory. The first three carry each step in full.

- `references/before-the-review.md` — §0–§2: canonical-repo checks, worktrees, the claim protocol.
- `references/review-and-verify.md` — §3–§5 and §7: the checklist, verification, fixes, the footer.
- `references/landing.md` — §6 and §8–§10: bringing a PR current, merging, main, backlogs, reports.
- `references/gitea.md` — `tea` calls, statuses, Actions logs, merge errors, wedged `mergeable`.
- `references/github.md` — the `gh` equivalents and the HTTPS push-403 caveat.
- `references/failure-modes.md` — what has actually gone wrong, indexed by observed signature.
