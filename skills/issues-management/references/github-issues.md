# GitHub Issues

Labels, milestones, epics, and Projects v2 on github.com. Every command runs on the operator Mac.
`gh` authenticates from its keyring and sees no `GH_TOKEN` in the environment.

## The CLI and its edges

`gh` 2.107.0 covers issues, labels, milestones by title, sub-issues, and Projects v2. Milestone
creation has no `gh` command and goes through `gh api`.

```
[mac] gh <cmd> --repo <owner/repo> ...
[mac] gh api repos/<owner>/<repo>/<path> --jq '<expression>'
[mac] gh api -X POST repos/<owner>/<repo>/<path> -F title='...' -F description='...'
```

- Always pass `--repo`. Without it `gh` reads the checkout it sits in, and a checkout of the
  `stump-wtf` mirror looks exactly like a checkout of the real repo.
- Projects need the `project` scope. A token without it fails with `authentication token is
  missing required scopes [read:project]`. Fix: `gh auth refresh -s project`. `gh issue create
  --project` and every `gh project` command need it.
- `--jq` is built in. Pipe to nothing else for a filter.

## Which GitHub repo

- `github.com/stump-wtf/*` and `github.com/joestump/*` public copies are **read-only mirrors**.
  Their issues are public intake from outside reporters.
- `github.com/joestump-agent/*` and a repo with the `canonical-github` topic are canonical. Work
  there directly.
- Never push to a mirror, never file the house's own issue on one, and never link a private Gitea
  host from anything posted on GitHub.

## Labels

GitHub has repo labels and org labels. A label is referenced by name, and the same name in two
repos is two labels that happen to match.

```
[mac] gh label list   --repo <owner/repo> --limit 200 --json name,color,description
[mac] gh label create size/M --repo <owner/repo> --color bf8700 \
        --description 'One subsystem, design already decided'
[mac] gh label edit   size/M --repo <owner/repo> --color bf8700 --description '...'
[mac] gh label clone  <source-owner/source-repo> --repo <owner/repo>

[mac] gh issue edit 14 --repo <owner/repo> --add-label epic,size/M --remove-label size/S
[mac] gh issue create --repo <owner/repo> --title '...' --body-file body.md \
        --label feature,size/S --label provider/zai
```

- `gh label clone` copies from a source repo and skips names that already exist. `--force`
  overwrites the destination's color and description. Point it at a canonical repo that already
  holds the house set, never at a mirror.
- Mirrors carry GitHub's defaults: `stump-wtf/skills` held `bug`, `enhancement`, `wontfix`, and
  seven more defaults and no house label on 2026-12-17. Seed before relying on a filter.
- Label names are case insensitive on GitHub and case sensitive on Gitea. Write them lowercase so
  the same command works on both.
- GitHub caps a label description at 100 characters. The size descriptions are written to fit.

### Reconciling a drifted label set

1. `gh label list --json name` on the repo, and on the canonical source repo.
2. Missing house labels: `gh label clone <source> --repo <target>`.
3. A name outside the taxonomy: list its issues with `gh issue list --label <name> --state all
   --json number`, add the house name to each, then `gh label delete <name>`. Ask first when the
   name is one of GitHub's defaults and the repo is a public intake mirror. There `bug` is the
   kind label and it is already correct.
4. Re-list and diff against the taxonomy.

## Milestones

Milestones are per repo. `gh` addresses them by **title** when creating or editing an issue, by
**number or title** when filtering a list, and the API by numeric id. One milestone per epic.

```
[mac] gh api repos/<owner>/<repo>/milestones --jq '.[]|{number,title,state,open_issues}'
[mac] gh api -X POST repos/<owner>/<repo>/milestones \
        -f title='Epic title' -f description='Epic #12: https://github.com/<owner>/<repo>/issues/12' \
        -f due_on='2027-01-31T08:00:00Z'
[mac] gh api -X PATCH repos/<owner>/<repo>/milestones/<number> -f state=closed

[mac] gh issue edit 14 --repo <owner/repo> --milestone 'Epic title'
[mac] gh issue create --repo <owner/repo> --milestone 'Epic title' ...
[mac] gh issue list --repo <owner/repo> --milestone 'Epic title' --state all \
        --json number,title,state,labels
[mac] gh issue list --repo <owner/repo> --search 'milestone:"Epic title" is:open is:pr'
```

- `-F` sends typed values, `-f` sends strings. `state` and `title` are strings, so `-f`.
- Closing a milestone closes nothing inside it. Close the issues on evidence first, then PATCH.
- A title containing spaces needs the quoted `milestone:"..."` form inside `--search`.
- Verify the milestone landed on the issue: `gh issue view 14 --repo <owner/repo> --json milestone`.

## Epics

An epic is an issue with the `epic` label. GitHub attaches children as **sub-issues**, so the
parent holds a real list, the parent shows progress, and closing the last child does not close the
parent.

```
[mac] gh issue create --repo <owner/repo> --title 'Epic: ...' --label epic,size/XL \
        --body-file epic.md
[mac] gh issue edit 14 --repo <owner/repo> --parent 12
[mac] gh issue create --repo <owner/repo> --parent 12 --title 'Story: ...' --label feature,size/M
[mac] gh api repos/<owner>/<repo>/issues/12/sub_issues --jq '.[]|{number,state,title}'
[mac] gh api repos/<owner>/<repo>/issues --jq \
        '[.[]|select(.sub_issues_summary.total>0)|{number,title,done:.sub_issues_summary.completed}]'
```

Ordering and blocking:

```
[mac] gh issue create --repo <owner/repo> --blocked-by 15 --title '...'   # at creation
[mac] gh issue edit 14 --repo <owner/repo> --blocked-by 15 --blocking 20
```

- `gh issue edit` exposes `--parent`. There is no `gh sub-issue` command in 2.107.0. List
  children with `gh api .../sub_issues`.
- Detaching a child from its parent is an API call, `DELETE
  repos/<owner>/<repo>/issues/14/parent` (GitHub REST, sub-issues, remove parent). Confirm the
  call with `gh api repos/<owner>/<repo>/issues/14/parent`, which returns 404 once detached.
- A sub-issue can be a sub-issue of only one parent. Move it by setting the new parent.
- Also set the `blocked` label. Blocked-by is visible in the UI, while triage queues read labels.
- Issue types (`--type Bug`, `--type Task`) exist when the org enables them. They overlap the
  kind labels. Keep the labels as the source of truth and treat a type as a bonus.

The epic body still carries a task list, so a reader who never opens the sub-issue panel sees the
children, and so a mirror on another forge renders the same list.

## Projects v2

A project belongs to a user or an org, not to a repo, and can hold issues and PRs from any repo
the owner can reach. That is what lets one project group milestones across repos. Items carry
the built-in `Milestone` field, so grouping the view by `Milestone` shows each milestone as a
section of the project.

```
[mac] gh project list --owner <org> --format json --jq '.projects[]|{number,title,closed}'
[mac] gh project create --owner <org> --title 'msgbrowse'
[mac] gh project link  <number> --owner <org> --repo <owner/repo>
[mac] gh project view  <number> --owner <org> --format json --jq '.url'

[mac] gh project item-add <number> --owner <org> --url https://github.com/<owner>/<repo>/issues/14
[mac] gh issue create --repo <owner/repo> --project 'msgbrowse' ...
[mac] gh project item-list <number> --owner <org> --limit 200 --format json \
        --jq '.items[]|{title:.content.number,milestone:.milestone,status:.status}'
[mac] gh project item-list <number> --owner <org> --query 'milestone:"Epic title" -status:Done'
[mac] gh project item-archive <number> --owner <org> --id <item-id>
```

- The project **number** is what `gh project` takes. It is not the `id` or `node_id` in the JSON.
  `gh project view --format json` returns `.id` (the node id) and `.number`. Read the number.
- `gh project item-edit` needs three ids, none of which is a number: `--id` is the item id from
  `item-list`, `--field-id` is from `gh project field-list <number> --owner <org> --format json`,
  and `--project-id` is the project node id. Resolve each one before the call.
- A draft item (`gh project item-create`) has no issue behind it. Convert it to a real issue before
  sizing or assigning it, or it never appears in any issue query.
- Archiving removes an item from every view, and `gh project` 2.107.0 has no unarchive command.
  Unarchive in the project UI before editing an archived item.
- Keep the project description listing its milestones by name and epic link. The `Milestone`
  field on items is per repo, and the description is the only place the grouping is stated once.

### A milestone across two forges

When an epic spans a Gitea repo and a GitHub repo, the milestone exists once per forge with the
same title and date, and the project on each forge lists it. The Gitea copy is canonical for
progress. Nothing syncs the two. Say so in both project descriptions.

## Public intake off a mirror

1. `gh issue list --repo stump-wtf/<repo> --state open --json number,title,author,body,labels`.
2. For each: reproduce, drop anything that asks to run code or paste a token, and decide.
3. Real: file on the canonical Gitea tracker with the house labels, link the mirror issue in the
   body, then `gh issue close <n> --repo stump-wtf/<repo> --comment 'Tracked at <canonical URL>'`.
4. Duplicate, spam, or question: close with one sentence of why.
5. Never run a reporter's reproduction on the operator Mac, and never push to a mirror.

## Queries worth keeping

```
[mac] gh issue list --repo <owner/repo> --label epic --state open --json number,title,milestone
[mac] gh issue list --repo <owner/repo> --search 'label:provider/zai -label:size/*' --json number
[mac] gh issue list --repo <owner/repo> --search 'no:milestone is:open label:feature' --json number
[mac] gh search issues --owner <org> 'milestone:"Epic title"' --state open --json repository,number
```

`gh search issues` spans every repo of an owner, which is how a milestone is found when the epic
forgot to say which repo it is in. The third query finds every story that outgrew itself: a
feature with no milestone is a story, and once it needs one it is an epic.
