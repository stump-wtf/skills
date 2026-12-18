# Landing it: current branch, green merge, green main

Steps §6 and §8–§10 of `SKILL.md` in full, plus working a backlog and when to stop: how to bring a
PR current, what a test-merge tells you, the merge gate, watching `main`, and the report.

## §6. Test-merge against fresh main, then run the gate on the result

This is the step that catches what nothing else does. Do it in a throwaway worktree, never on the
PR branch, and never push what it produces:

```bash
git fetch origin
git worktree add --detach <tmp-path> origin/main
cd <tmp-path> && git merge --no-edit <pr-head>   # conflicts → git merge --abort, see below
make check
cd - && git worktree remove <tmp-path>
```

**A behind or conflicting PR is brought current on its own branch, by you.** This holds for any PR
in a repo we own, whoever authored it — the reviewer fixes it and carries on. Pick whichever
resolves it fastest:

| Move | Gitea | GitHub |
|---|---|---|
| Forge update, rebase style (preferred) | `POST /repos/{owner}/{repo}/pulls/{n}/update?style=rebase`, or the "Update branch" button | `gh pr update-branch --rebase`, or `updatePullRequestBranch` with `updateMethod: REBASE` |
| Forge update, merge style (fine) | `…/update?style=merge` | bare `gh pr update-branch` |
| Merge `main` in and resolve the conflict | `git merge origin/main`, fix, commit, push | same |
| Rebase locally | `git rebase origin/main`, fix, `git push --force-with-lease` | same |

For a forge update, pass the head SHA you last saw (`expectedHeadOid` on GitHub) so a moved head
fails the call instead of clobbering a commit you have not seen. Expect a stale approval to be
dismissed, since the tree changed.

**Never replay a PR.** Do not cut a fresh branch, open a "(replay of #N)" PR and close the old one
to bring work current or resolve a conflict — the PR number, review thread and CI history stay
where they are. What stays forbidden is rewriting `main` or any other protected branch: no
force-push there, ever.

What the test-merge tells you:

- **Clean, and the gate passes** → update the branch (above) so it is current, let CI run on the
  new head, and merge once it is green (§8).
- **Real conflicts, or clean but the gate fails** → resolve it on the PR branch with one of the
  moves above, fix what the gate caught as a new commit, re-run the gate on the new head, and carry
  on to merge.

**Re-running the gate on the merged result is the point.** A branch cut before another PR landed
can add a helper that main has meanwhile grown its own copy of. Git merges both additions with no
textual conflict, the forge reports `mergeable: true`, and CI on the PR head is fully green — but
the merged result does not compile. Any language with a one-definition rule can produce this, and
duplicate definitions and imports are the common shape. A green PR that is behind main proves
nothing about the merged result.

The inverse also lies: `mergeable: false` is *usually* real conflicts, not a stuck flag. The
test-merge above tells you which. `references/gitea.md` covers the genuinely wedged case.

## §8. Merge when CI is green

**The merge gate is exactly two things:** the PR branch is up to date with its base, and CI is
green on that exact head. Nothing more.

**Merge-train repos: approve on green CI and stop.** If the repository is served by harness's merge
train (ADR-0032), the train builds `train/<pr>`, tests that exact tree, and merges it itself — a
hand merge or an armed auto-merge there lands a tree the train never tested. So on those repos
there is no step 8 beyond the approval: approve once the gate is green, then stop. You know a repo
is on the train because the agent's rendered rules list it under "Merge-train repos"; as of
2026-12-18 that is stump.wtf/harness, stump.wtf/cairn, and stump.wtf/switchboard. The rest of this
section still applies up to the merge: a behind or conflicting branch is brought current on its own
branch (§6), and the new head gets a fresh approval once it is green — which is what lets the train
pick it up.

Approve first, as its own motion. Then re-verify `mergeable` and that the head SHA is still the SHA
you reviewed, and only then merge — never approve-and-merge in one motion to beat a sibling to the
button. A race to merge is exactly what review exists to prevent, and an armed auto-merge plus a
late push silently drops commits.

Poll the head commit's combined status until it stops being `pending`, then merge. Prefer a linear
result — rebase or squash — unless the repo says otherwise, and delete the branch on merge.

Do not merge red. Two distinctions save a lot of thrash:

- **A check that fails in ~3 seconds is infrastructure, not the PR's code** — an image that will
  not pull, an auth failure, a missing runner. Read the log before touching the branch.
- **When every open PR in a repo fails the same check, stop reviewing PRs** and go fix the shared
  cause. Branch protection can require a glob like `*pull_request*`, which quietly makes an
  advisory-looking job load-bearing across every PR in the repo.

If the merge call fails with **HTTP 405 while `mergeable` is still `true`**, the usual cause is
`block_on_outdated_branch`: the branch is simply behind. Update it (§6), let CI re-run on the new
head, re-approve that head, and merge.

Otherwise read branch protection and do the §6 test-merge: a missing approval or a red required
check is fixed on its own terms, and real conflicts or a failing merged gate are resolved on the PR
branch itself (§6). Details and the wedged-flag diagnosis are in `references/gitea.md`.

## §9. Wait and watch main go green

**This is the step that gets skipped, and it is where the damage shows up.**

The PR gate and the main gate are different workflows. Deploys, releases, container pushes,
docs-site builds, and pages publishing are commonly gated to `push` on `main` and never run on a
pull request — which is exactly how a change that breaks them merges fully green. On infra repos, a
merge to main *is* the deploy, so "green" there means the fleet converged, not that a build
compiled.

After merging:

1. Get main's new head SHA.
2. Poll its combined status (and the Actions run list for `main`) until every context has settled
   — not just the ones that also ran on the PR. Give it a bounded wait rather than an unbounded
   one, and check the workflow files for jobs that only trigger on main so you know what you are
   waiting for.
3. **If main goes red, it is yours.** Read the failing job's log, fix forward on a fresh branch cut
   from main, and take that through this same skill. Do not report the merge as done with a red
   main behind it, and do not leave it for the next session — a red main blocks everyone else's
   merges too.
4. If the failure is a deploy or an outage rather than a build, it may warrant an incident writeup
   on top of the fix.

Report the merge only once main is green, or say explicitly that it is red and what you are doing
about it.

## Working a backlog

Most requests here are "review all the PRs in this repo," not a single PR. A backlog is not a batch
— it is a queue, and treating it as a batch is what produces PRs merged in an order that breaks
each other.

- **Carry one PR all the way through before starting the next.** Every merge moves main, so a
  review you did on the old main is already partly stale.
- **Order by dependency, then by size.** Land the PR others are rebasing onto first. When one PR
  obviously supersedes or duplicates another, resolve that before reviewing either on its own terms.
- **After each merge, the remaining PRs are behind.** Bring each one current on its own branch (§6)
  and let CI re-run before it merges — their earlier green checks no longer mean much.
- **Skip what is already handled.** Drafts, and PRs you already reviewed and left blocked for a
  stated reason whose head has not moved since. Re-reviewing an unchanged branch produces noise
  that buries the real findings.
- **If several PRs fail the same check, stop and fix the shared cause** before working through them
  individually — see §8.
- **One summary at the end**, covering what merged, what did not, and why — not a message per PR.

## §10. Report what happened

Lead with the outcome. What merged, what you found, what you fixed, what still needs a human. Link
every artifact — PR, commits, workflow runs, issues — rather than naming it.

Joe keeps his Signal thread as a backlog of finished work, so PR lifecycle events (opened, updated
after review, merged) get a short note there: emoji, one-line outcome, bare URL. Signal renders no
markdown at all — no asterisks, backticks, or bracketed links. When nothing happened, send nothing;
silence is the right output for a no-op.

If the write-up is long — a full audit, a big diff, a log dump — put it in Cairn and send the link
rather than pasting it into a message.

## When not to merge

Landing it is the goal, not an obligation. Stop and hand it to a human when:

- A finding is architectural, or changes intended behavior, and needs Joe's judgment.
- The PR bundles several unrelated concerns and should be split.
- CI is red for a reason you cannot fix inside the PR's scope.
- The repo belongs to someone else.

In each case, leave the review comment with the finding stated plainly, say what decision you need,
and move on to the next PR rather than forcing this one through.
