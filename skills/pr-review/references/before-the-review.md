# Before the review: the right repo, a clean worktree, and a claim

Steps §0–§2 of `SKILL.md` in full. Read this when the repo's canonical copy is unclear, when you
need to know where a worktree may live, or when a review request might be reaching more than one
session at once.

## §0. Point yourself at the right repository first

Most repos here exist **twice**, and only one copy is real. Work on the wrong one and nothing is
rejected — it is accepted, then silently force-overwritten by the next mirror sync. That is the
single most expensive mistake available in this workflow.

Ask the repo which copy is canonical rather than guessing from the hostname:

- Topic `canonical-gitea` → the Gitea copy is the source of truth.
- Topic `canonical-github` → the GitHub copy is.
- Topic `downstream-mirror` → **this** copy is a mirror. Do not review, push, or merge here. Find
  its twin.

If the repo carries no topics, fall back to the org: Gitea `stump.wtf`, `stumpcloud`, `joestump`
and `joestump-agent` are canonical; GitHub `stump-wtf` is a mirror. Say in your summary that you
inferred it, and add the missing topic while you are there — the next agent will otherwise
re-derive it (`references/gitea.md` has the call; `references/github.md` has the `gh` one).

Two traps worth slowing down for:

- **`stump.wtf` (Gitea, dot) vs `stump-wtf` (GitHub, hyphen)** are the same project spelled two
  ways, because GitHub org names cannot contain dots. A hyphen where a dot belongs silently
  addresses the throwaway copy. Read the separator before acting on an owner string, and never
  "correct" one spelling into the other when copying a URL between hosts.
- **A clone made from the mirror looks completely normal.** Before your first push, confirm
  `origin` points at the canonical host. If it does not, re-point it rather than pushing. A remote
  URL can carry an embedded credential, so redact it as you read it:

```bash
# wherever the checkout is
git remote -v | sed -E 's#://([^:/@]+):[^@]*@#://\1:***@#'
```

You may review, fix, push, and merge freely in `stump.wtf`, `stumpcloud`, `joestump`, and
`joestump-agent`. **Anywhere else — including upstream repos we contribute to — comment only.**
Never push to a third party's branch, and never open a PR against another organization without
explicit prior approval.

## §1. Work in a throwaway worktree

The checkout you land in is routinely parked mid-work on someone else's branch with a dirty tree.
Reviewing from it mixes your commits into theirs or destroys their context.

```bash
git fetch origin
git worktree add <path> <pr-branch>               # inspect an existing branch
git worktree add <path> -b <branch> origin/main   # start new work
git worktree remove <path>                        # when the work lands
```

`git stash` to free up a checkout is exactly the move a worktree replaces — someone else's stash
entry is invisible to them and gets lost. Never commit from the primary checkout, and leave it on
the branch you found it on.

Put the worktree somewhere git cannot see it: a gitignored path inside the repo (many repos here
ignore `.claude/`), or a sibling directory outside it. Never at an unignored in-repo path, where it
pollutes `git status`, linters, and `git ls-files` globs. If the natural location is not ignored
yet, adding it to `.gitignore` is a fair part of your change.

Fetching a PR head that has no local branch:

```bash
git fetch origin 'refs/pull/<N>/head:refs/remotes/origin/pr-<N>'   # Gitea
gh pr checkout <N>                                                  # GitHub
```

## §2. Establish scope before reading anything

Two questions, answered up front, prevent most wasted review effort.

**What am I reviewing?** Default to the patch and only the patch. Pre-existing problems in files
the PR happens to touch are a separate concern — file them, do not grow this PR into them. When the
request is explicitly "review this whole repo/backlog," that is different work: file tickets rather
than trying to fix everything in one branch.

**Who is reviewing?** The reviewer should be the opposite identity from the submitter — `joestump`
reviews `joestump-agent`'s work and vice versa. A self-review is not a review. If you *are* the
submitting identity, say so and hand the review off rather than rubber-stamping your own branch.

**Are you the only reviewer on it?** A review request addressed to your identity reaches every live
session running as that identity. If it arrived as a Switchboard todo, claim it first — the claim
is the ownership, and a conflict means a sibling already owns it. If it arrived as a bare Signal
ping, convert it to a claim (or state visibly that you are taking it) before anything expensive.
And regardless of how you got here: **re-read the PR's `state`/`merged` immediately before any test
run or long analysis.** A PR that landed while you were reading the diff is a two-second exit, not
a fourteen-minute suite run on a corpse (stumpcloud/stumpcloud#409). If a sibling already reviewed
or merged it, post only genuinely new findings and move on. Never compress approve and merge
because a sibling might race you.

### The claim protocol

A duplicate should exit in seconds, not minutes.

1. **Claim before any work.** A Switchboard todo → `claim` it (on a shared queue, `claim_next`
   hands it to exactly one worker by construction). A bare Signal ping → look for the matching
   todo (`list_todos` for the repo/PR) and claim that; if another session of your identity already
   holds it, stop immediately and reply on the thread that a sibling owns it. No todo at all →
   post a one-line Signal reply saying you are taking it **before** starting. Signal carries no
   lease, so keep the state checks below regardless.
2. **Cheap state before expensive verification** — re-read `state`/`merged` when you pick it up
   and again immediately before every long step (a suite, a CI reproduction, a build in the runner
   image).
3. **Approve and merge are separate motions** — see §8 in `references/landing.md`.
4. **A second independent review is deliberate or it does not happen.** When wanted, it is asked
   for (by the first reviewer or by Joe) and recorded as a formal review on the PR, never an
   accident of fan-out that lands in Signal.

The durable fix is routing every review request through Switchboard so `claim_next` gives it to one
worker; until then this protocol runs whatever channel the request arrived on.

### The PR body is a claim

Then read the PR body — and treat it as a **claim, not evidence**. "Tests pass," "fixes the bug,"
"no behavior change" are hypotheses you are here to test. Past sweeps found a health check
reporting a listener that never bound, a config key silently ignored so the wrong program ran,
documented examples that do not execute, and a "tests pass" claim on a branch whose CI was red.
None of those were caught by reading the description. `references/failure-modes.md` has the
signatures.
