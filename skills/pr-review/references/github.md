# GitHub mechanics

Every call goes through the `gh` CLI, with `--repo <owner/repo>` passed explicitly; `gh api`
covers what has no subcommand. It carries its own auth. Never raw `curl` with a token and never
a GitHub MCP. Nothing here is harness-specific.

## Before anything: is this copy canonical?

Most repos here live on Gitea and are push-mirrored to GitHub, where the mirror's history is
force-replaced on every sync. A PR opened against a mirror targets a branch that gets
overwritten — the work is silently thrown away, not rejected.

```bash
gh repo view $O/$R --json repositoryTopics -q '.repositoryTopics[].name'
```

`downstream-mirror` → stop, find the Gitea twin. `canonical-github` → GitHub is the source
of truth and you are in the right place. Some repos genuinely are GitHub-native (public
ones born there), so never infer from the hostname alone.

To add a missing topic, use `gh repo edit` — it reads and merges, where the raw
`PUT /repos/$O/$R/topics` API replaces the whole list:

```bash
gh repo edit $O/$R --add-topic canonical-github
```

Remember the spelling split: Gitea `stump.wtf` (dot) is canonical, GitHub `stump-wtf`
(hyphen) is its mirror. They are the same project; the separator is the only thing telling
you which copy you are addressing.

## Finding and reading

```bash
gh pr list --repo $O/$R --state open --json number,title,author,isDraft,mergeable
gh pr view $N --repo $O/$R --json title,body,headRefName,statusCheckRollup
gh pr diff $N --repo $O/$R
gh pr checkout $N --repo $O/$R            # from inside a clone
```

## CI status and logs

```bash
gh pr checks $N --repo $O/$R --watch      # blocks until checks settle
gh run list --repo $O/$R --branch main --limit 10
gh run view <run-id> --repo $O/$R --log-failed
```

`gh pr checks --watch` is the cleanest way to wait for a PR gate. For main after a merge,
`gh run watch <run-id>` follows a specific run to completion — which is what §9 of the skill
needs, since the workflows gated to `push` on main are usually the deploy and publish ones
that never ran on the PR.

## Reviewing and merging

```bash
gh pr review $N --repo $O/$R --comment --body-file review.md
gh pr review $N --repo $O/$R --approve  --body-file review.md
gh pr merge  $N --repo $O/$R --rebase --delete-branch
```

Write the body to a file rather than passing it inline — it keeps the markdown intact and
avoids shell quoting mangling the attribution footer.

`gh pr merge --auto` exists, but prefer merging yourself once checks are green: you need to
be present to watch main afterwards anyway.

If the branch is behind, bring it current on its own branch, whoever authored it:
**`gh pr update-branch --rebase`** (preferred; the `updatePullRequestBranch` mutation with
`updateMethod: REBASE`), or the bare `gh pr update-branch`, which merges the base in and is
fine too. If the update hits a conflict, merge `origin/main` into the branch and resolve it,
or rebase locally and push with `--force-with-lease` — whichever is fastest. Never replace
the PR with a new one.

Then let CI run on the new head and merge once it is green; `gh pr merge --rebase` or
`--squash` keeps main linear either way.

## Pushing fixes: the credential caveat

On the operator Mac, `git push` over **HTTPS** to `github.com/joestump/*` returns
`403 Permission denied to joestump`, even though the same token reads the API fine and can
create refs through it. The OAuth token has git-push disabled despite its `repo` scope.

- `joestump/*` → push over **SSH** (`git@github.com:joestump/<repo>.git`), or set the
  remote's `pushurl` to SSH.
- `stump-wtf/*` and other orgs → HTTPS works normally. Do not reach for SSH reflexively.

If a push 403s, that is the first thing to check — it is a credential split, not a
permissions problem with the repo, and no amount of re-authenticating the API fixes it.

## Upstream repos we do not own

For repos outside `joestump`, `joestump-agent`, and `stump-wtf` — anything upstream we
contribute to — the rules narrow sharply:

- **Comment only.** Never push to a third party's branch.
- Never open a PR or issue against another organization without explicit prior approval for
  that specific action.
- Follow the upstream project's PR template and contribution guidelines rather than ours.
- Validate the change through our own fork's CI first, merge it there, and only then open
  the upstream PR.
