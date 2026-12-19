# GitHub Issues

Labels, milestones (which are the epics), blocked-by and sub-issues, and Projects v2 on
github.com. Every command runs on the operator Mac. `gh` authenticates from its keyring and sees
no `GH_TOKEN` in the environment.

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

[mac] gh issue edit 14 --repo <owner/repo> --add-label feature,size/M --remove-label size/S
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
   --json number`. An `epic` label marks a ticket to convert, not to rename. Otherwise add the
   house name to each issue, then `gh label delete <name>`. Ask first when the name is one of
   GitHub's defaults and the repo is a public intake mirror. There `bug` is the kind label and it
   is already correct.

4. Re-list and diff against the taxonomy.

## Milestones

**An epic is a milestone.** It has no ticket. The milestone title is the epic name and the
milestone description is the epic brief: the outcome, the child list, and the definition of done.

Milestones are per repo. `gh` addresses them by **title** when creating or editing an issue, by
**number or title** when filtering a list, and the API by numeric id. One open milestone per epic.

```
[mac] gh api repos/<owner>/<repo>/milestones --jq '.[]|{number,title,state,open_issues}'
[mac] gh api -X POST repos/<owner>/<repo>/milestones \
        -f title='Epic A' -F description=@epic.md -f due_on='2027-01-31T08:00:00Z'
[mac] gh api -X PATCH repos/<owner>/<repo>/milestones/<number> -F description=@epic.md
[mac] gh api -X PATCH repos/<owner>/<repo>/milestones/<number> -f state=closed

[mac] gh issue edit 14 --repo <owner/repo> --milestone 'Epic A'
[mac] gh issue create --repo <owner/repo> --milestone 'Epic A' --title 'Story: ...' \
        --body-file story.md --label feature,size/M,provider/zai
[mac] gh issue list --repo <owner/repo> --milestone 'Epic A' --state all \
        --json number,title,state,labels
[mac] gh issue list --repo <owner/repo> --search 'milestone:"Epic A" is:open is:pr'
```

- `-F` sends typed values and reads a file after `@`; `-f` sends strings. `state` and `title` are
  strings, so `-f`.
- The milestone description is Markdown. Put the child list there as a task list so it renders
  with checkboxes that track the issues, and put the same list nowhere else.
- A milestone has no size label and no stage. Its progress is `open_issues` and `closed_issues`.
- Closing a milestone closes nothing inside it. Close the issues on evidence first, then PATCH.
- A title containing spaces needs the quoted `milestone:"..."` form inside `--search`.
- Verify the milestone landed on the issue: `gh issue view 14 --repo <owner/repo> --json milestone`.
- A milestone that grew a second concern is two milestones. Split it rather than widening it.

### Converting an old `epic` ticket

1. Create the milestone with the ticket's title and body as the description.
2. `gh issue edit <child> --milestone` for every child, and clear each child's parent.
3. `gh issue close <epic> --comment 'Tracked as milestone <url>'`, then delete the `epic` label.

## Projects v2

A project belongs to a user or an org, not to a repo, and can hold issues and PRs from any repo
the owner can reach. That is what lets one project span repos. Items carry the built-in
`Milestone` field, so grouping the view by `Milestone` shows each epic as a section of the project.

Use a project for **multi-epic work**: a product push, a migration, a quarter. Its members are
chosen by milestone, by label, or by both. One milestone on its own is not a project.

```
[mac] gh project list --owner <org> --format json --jq '.projects[]|{number,title,closed}'
[mac] gh project create --owner <org> --title 'Slate redesign'
[mac] gh project edit  <number> --owner <org> --description 'Milestones: Slate redesign (msgbrowse), Slate redesign (web); label: redesign'
[mac] gh project link  <number> --owner <org> --repo <owner/repo>
[mac] gh project view  <number> --owner <org> --format json --jq '.url'

[mac] gh project item-add <number> --owner <org> --url https://github.com/<owner>/<repo>/issues/14
[mac] gh issue create --repo <owner/repo> --project 'Slate redesign' ...
[mac] gh project item-list <number> --owner <org> --limit 200 --format json \
        --jq '.items[]|{title:.content.number,milestone:.milestone,status:.status}'
[mac] gh project item-list <number> --owner <org> --query 'milestone:"Epic A" -status:Done'
[mac] gh project item-list <number> --owner <org> --query 'label:redesign -status:Done'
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
- Keep the project description naming its milestones and defining labels. `--query` is for
  reading a slice, and nothing adds a new matching ticket to the project automatically. Re-run the
  milestone and label queries and add what is missing.

## A project across two forges

When multi-epic work spans a Gitea repo and a GitHub repo, each milestone exists once per forge
with the same title and date, and a project on each forge lists them. The Gitea copy is canonical
for progress. Nothing syncs the two. Say so in both project descriptions.

## Public intake off a mirror

1. `gh issue list --repo stump-wtf/<repo> --state open --json number,title,author,body,labels`.
2. For each: reproduce, drop anything that asks to run code or paste a token, and decide.
3. Real: file on the canonical Gitea tracker with the house labels, link the mirror issue in the
   body, then `gh issue close <n> --repo stump-wtf/<repo> --comment 'Tracked at <canonical URL>'`.
4. Duplicate, spam, or question: close with one sentence of why.
5. Never run a reporter's reproduction on the operator Mac, and never push to a mirror.

## Queries worth keeping

```
[mac] gh issue list --repo <owner/repo> --label security --state open --json number,title,milestone
[mac] gh issue list --repo <owner/repo> --search 'label:provider/zai -label:size/*' --json number
[mac] gh issue list --repo <owner/repo> --search 'no:milestone is:open label:feature' --json number
[mac] gh search issues --owner <org> 'milestone:"Epic A"' --state open --json repository,number
```

`gh search issues` spans every repo of an owner, which is how a milestone is found when a ticket
forgot to say which repo it is in. The third query finds every feature with no milestone: a
standalone story is fine there, and one that has grown too big for a single PR is a new epic,
which is a new milestone.
