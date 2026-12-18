# Doing the review: read, verify, fix, and say what you did

Steps §3, §4, §5 and §7 of `SKILL.md` in full: what to look for in a diff, how to prove a claim,
how to push fixes to someone else's branch, and what the summary comment and footer must carry.

## §3. Read the diff, looking for specific things

`git diff origin/main...HEAD` (three dots) shows the diff against the **merge base**, which is what
the author wrote. That is the right lens for judging intent, and the wrong lens for judging what
merging will produce — see §6 in `references/landing.md`.

Work through these; the first three are where the real defects live:

1. **Correctness.** Does it do what it claims, including the error paths and the empty, zero, and
   concurrent cases? Trace at least one path by hand rather than pattern-matching the shape of the
   change.
2. **The claim/evidence gap.** For every behavioral claim, ask what would prove it, then go do
   that in §4.
3. **Tests.** New or changed behavior needs a test, and a PR with zero test files is incomplete. A
   test that would pass before the fix is not a test for that fix — check that it actually fails
   on the parent commit. Missing coverage is something you add, not something you ask for.
4. **Scope discipline.** Changes unrelated to the stated purpose — especially reformatting of files
   the PR had no reason to touch — are a defect worth calling out, because they hide the real
   diff. If the PR needs "and" to describe it, say so.
5. **Secrets.** Never merge a credential, and never `--no-verify` past a hook that blocks one. If a
   secret has already landed in the branch history, rotating it is part of the fix, not a
   follow-up.
6. **Conventions.** Semantic commit prefixes (`feat:`, `fix:`, `chore:`, `refactor:`, `docs:`,
   `sec:`, `test:`); branch prefix (`feat/`, `bug/`, `toil/`) matching the PR label; comment blocks
   following the dated personal-log format rather than ASCII banners.
7. **Issue references.** A bare `(#191)` resolves against the *current* repo, so a number carried
   over from a fork or another tracker silently links to something unrelated. Check that
   referenced numbers belong to the repo being merged into.
8. **Docs and links.** Anything with a URL gets the URL, not just its name. If the change alters
   behavior a runbook or docs site describes, the docs move with it.

## §4. Verify by running it, not by reading it

Reading proves a change is plausible. Running proves it works. Reproduce the bug first (so you know
the reproduction is real), apply the branch, and reproduce again.

Run the same gate CI runs — not an approximation of it:

```bash
# in the review worktree
make check        # when the repo has it: lint + test, usually including race/vet
make test lint    # the fallback
```

Prefer `make check` where it exists. Running only `test` and `lint` has produced red CI on a
"green" PR because the race target lives only in `check`. If you cannot tell what CI runs, read the
workflow file — that is the authority, and it is a two-minute read.

If the repo has no `make test` / `make lint` targets, adding a thin Makefile wrapping the native
commands is a legitimate part of your change and the highest-leverage thing you can do for every
future session in that repo.

For anything user-visible — a CLI, a service, a docs site, a UI — build the artifact and exercise
the actual behavior. A change to how a daemon parses config is verified by starting the daemon with
that config, not by re-reading the parser.

**Local green does not imply CI green.** Linters drift between a developer's Homebrew build and
CI's apt build, and disagree on info- and style-level checks. When CI is red on something clean
locally, read the job log before touching the branch — the logs are readable on both hosts (see
`references/gitea.md` and `references/github.md`), and guessing from a status line wastes more time
than fetching it.

## §5. Fix what you find

In a repo we own, push the fix to the PR branch yourself rather than handing back a list. "We own"
means repos under `stump.wtf`, `stumpcloud`, `joestump`, and `joestump-agent`. **Anywhere else,
comment only — never push to a third party's branch.** Some care makes that welcome rather than
confusing:

- **Keep your commits separate from the author's**, so they can see exactly what you touched.
- **Fix, don't redesign.** Nits, bugs, failing tests, and missing coverage are fair game. If the
  change you want is architectural, or you would be rewriting the author's approach, say so in the
  comment and let them decide.
- **Say what you did.** Pushing to someone's branch silently is how a reviewer loses track of their
  own PR — the summary comment in §7 is not optional.
- **The PR branch is yours to fix.** Push new commits on top, bring it current (§6), or rebase it
  and push with `--force-with-lease` — whichever resolves it fastest. The PR itself stays put: its
  number, review thread and CI history.
- Commit messages explain the *failure mode*, not just the change, and carry a dated log line
  signed with the identity you are running as.

## §7. Leave one summary comment, then approve

One comment per review pass, not a scattering. What makes it useful:

- **What you found** — concretely, with the evidence: the command you ran and its output, the
  reproduction, the log line.
- **What you fixed**, and in which commits.
- **What you deliberately did not fix**, and why — the reader cannot tell "considered and rejected"
  from "missed it" unless you say.
- **How you verified** the result.

Post it as a review rather than a loose issue comment, with the state matching your actual
decision: `APPROVED` when you are about to merge it, `COMMENT` when you fixed things but something
still needs a human, `REQUEST_CHANGES` when it should not land as written. An approval is the
record of your judgment, so do not approve a PR you are not willing to merge.

An approval covers the head it was given on. When the head moves after it — the author's commits,
your fixes, or a branch update — read what changed since, then approve the new head once it is
current and green; never merge on the old approval.

### The attribution footer

End the body with the attribution footer, filled in from **the model and harness actually running
you** — not a copied example:

```
🤖 Posted on behalf of `@joestump` by [`<model-id>`](https://openrouter.ai/<vendor>/<model-slug>) using [<Harness>](<harness-url>).
```

Use the real model id (`claude-opus-5`, `gpt-5.6-sol`, `glm-5.2`, …), backticked and linked to its
OpenRouter page, and the harness you are running under (Claude Code, Crush, …). If you genuinely
cannot determine your own model, say so in the body rather than inventing a slug or dropping the
footer. Keep `@joestump` in backticks so it does not fire a live mention, and put no horizontal
rule before the footer.

### Labels

Label the PR to match its branch prefix — `feature`, `bug`, or `toil`. Label IDs differ per repo, so
resolve them by name rather than reusing a number from another repo (`references/gitea.md`).
