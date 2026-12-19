# Gitea Issues

Labels, milestones (which are the epics), dependencies, and projects on `gitea.stump.rocks`. Every
command runs on the operator Mac and authenticates from the `tea` config file. `GITEA_TOKEN` is
absent from the environment.

## The CLI and its edges

`tea` 0.16.0 covers issues, labels, and milestones. It has **no projects command**, and no
command that edits a milestone after creating it. Both go through `tea api`, which prefixes a path
with `/api/v1/`.

```
[mac] tea <cmd> --login gitea.stump.rocks --repo <owner/repo> ...
[mac] tea api --login gitea.stump.rocks 'repos/<owner>/<repo>/<path>?limit=50'
[mac] tea api --login gitea.stump.rocks -X POST 'repos/<owner>/<repo>/<path>' -d @body.json
```

- Always pass `--login` and `--repo`. Without them `tea` reads the checkout it sits in, and a
  checkout of a mirror looks completely normal.
- Quote any path containing `?` or `&`, or the shell eats the query string.
- Default page size is 30. Pass `--limit` or `?limit=` and read `x-total-count`, or a 31-item
  backlog reads as 30.
- Put bodies in a file. `tea issues create --description-file body.md` and `-d @body.json` avoid
  every shell quoting problem that a long title or a backtick causes.
- Never `tea --debug`, `--vvv`, or `tea api -i`. Each prints the Authorization header.

Verified 2026-12-17: the instance reports version `28.2.0`, and `/swagger.v1.json` returns 404, so
route shapes come from the upstream `routers/api/v1/api.go` and `shared/project.go` at `53b9cab`
and from live read calls, not from the instance's own swagger.

## Labels

Labels are per repo by default. An org label is attached to every repo in the org at once, which
is the only way to guarantee one name across repos.

```
[mac] tea labels list   --login gitea.stump.rocks --repo <owner/repo> --limit 200 -o json
[mac] tea labels list   --login gitea.stump.rocks --org <org> --limit 200 -o json
[mac] tea labels create --login gitea.stump.rocks --repo <owner/repo> \
        --name size/M --color bf8700 --description 'One subsystem, design already decided'
[mac] tea labels update --login gitea.stump.rocks --repo <owner/repo> --id <label-id> \
        --description '...' --color bf8700
[mac] tea api --login gitea.stump.rocks -X POST 'orgs/<org>/labels' \
        -d '{"name":"provider/zai","color":"499f68","description":"Authored by a Z.ai (GLM) model"}'

[mac] tea issues edit <index> --login gitea.stump.rocks --repo <owner/repo> \
        --add-labels feature,size/M --remove-labels size/S
```

- `--add-labels` takes precedence over `--remove-labels`. Never pass the same name to both.
- `tea labels update` keys on `--id`, not on name, so resolve the id from the list first.
- `--exclude-org` on the list hides org labels. Leave it off when reconciling.
- Gitea label names are case sensitive. `Size/M` and `size/M` are two labels.

### Reconciling a drifted label set

1. List repo labels and org labels as JSON. Group by name.
2. A name that appears twice or more: keep the lowest id, list the issues on each duplicate with
   `tea issues list -L <name>`, move them to the keeper, then delete the duplicates.
3. A name outside the taxonomy: map it to the house name (`provider/glm` to `provider/zai`), move
   every issue, then delete it. Ask before deleting anything with more than a handful of issues.
4. Seed every missing house label with the colors in the table in `SKILL.md`.
5. Re-list and compare against the taxonomy. The run is finished when the diff is empty.

## Milestones

**An epic is a milestone.** It has no ticket. The milestone title is the epic name and the
milestone description is the epic brief, so the description carries the outcome, the child list,
and the definition of done.

Milestones are per repo. `tea milestones` addresses a milestone by **title**, and the API by
numeric id. One open milestone per epic.

```
[mac] tea milestones list   --login gitea.stump.rocks --repo <owner/repo> --state all \
        --fields title,state,items_open,items_closed,duedate
[mac] tea milestones create --login gitea.stump.rocks --repo <owner/repo> \
        --title 'Epic A' --description "$(cat epic.md)" --deadline 2027-01-31
[mac] tea milestones issues 'Epic A' --login gitea.stump.rocks --repo <owner/repo> --state all
[mac] tea milestones issues add 'Epic A' 14 --login gitea.stump.rocks --repo <owner/repo>
[mac] tea milestones close 'Epic A' --login gitea.stump.rocks --repo <owner/repo>

[mac] tea issues edit 14 --login gitea.stump.rocks --repo <owner/repo> --milestone 'Epic A'
[mac] tea issues create --login gitea.stump.rocks --repo <owner/repo> --milestone 'Epic A' \
        --title 'Story: ...' --description-file story.md --labels feature,size/M,provider/zai
[mac] tea issues list --login gitea.stump.rocks --repo <owner/repo> -m 'Epic A' --state open

# edit an existing milestone: no tea command, so the API
[mac] tea api --login gitea.stump.rocks 'repos/<owner>/<repo>/milestones?state=all'   # find the id
[mac] tea api --login gitea.stump.rocks -X PATCH 'repos/<owner>/<repo>/milestones/<id>' \
        -d @milestone.json            # {"description":"...","due_on":"2027-01-31T08:00:00Z"}
```

Routes: list, create, get, edit, and delete live under `repos/{owner}/{repo}/milestones[/{id}]`
(upstream `routers/api/v1/api.go:1738-1743`).

- The milestone description is Markdown. Put the child list there as a task list so it renders
  with checkboxes that track the issues, and put the same list nowhere else.
- A milestone description has no size label and no stage. Its progress is `items_open` and
  `items_closed`. State its risk in the description if it has any.
- Closing a milestone closes nothing inside it. Close the issues first, on evidence.
- Reopening an issue after its milestone closed leaves the issue outside any closed window. Reopen
  the milestone too, or say in the issue why it stays open.
- A milestone that grew a second concern is two milestones. Split it rather than widening it.

## Ordering issues inside a milestone

Issues carry the breakdown. A large issue may hold a task list of its own, or be split into
several issues ordered by dependencies. Gitea has no sub-issue object.

```
- [ ] #14 Story: one line
- [ ] #15 Bug: one line
```

```
[mac] tea api --login gitea.stump.rocks 'repos/<owner>/<repo>/issues/14/dependencies'
[mac] tea api --login gitea.stump.rocks -X POST 'repos/<owner>/<repo>/issues/14/dependencies' \
        -d '{"index":15}'
[mac] tea api --login gitea.stump.rocks -X DELETE 'repos/<owner>/<repo>/issues/14/dependencies' \
        -d '{"index":15}'
[mac] tea api --login gitea.stump.rocks 'repos/<owner>/<repo>/issues/15/blocks'
```

- `POST .../issues/A/dependencies` makes **A depend on** the issue in the body. `A/blocks` lists
  what A blocks. Upstream `routers/api/v1/repo/issue_dependency.go:24-402`, `api.go:1710-1716`.
- The body is `IssueMeta`, which names an issue by its repo-local number. Check one call by
  reading back before repeating it across a milestone.
- A dependency that forms a cycle is rejected with an error, and so is a cross-repo dependency
  unless the body names the other repo.
- Also set the `blocked` label on the dependent issue. The UI shows dependencies, the triage
  queues read labels.

### Converting an old `epic` ticket

1. Create the milestone with the ticket's title and body as the description.
2. Move every child linked from the ticket body into the milestone.
3. Close the ticket with a comment linking the milestone, and remove the `epic` label.

## Projects

A project is a group of tickets, on a column board. It can be owned by a repo or by an org. An
org-level project is the one that can hold issues from several repos, so that is where a project
that spans repos goes. `repo_id: 0` in the JSON marks an org-level project.

Use a project for **multi-epic work**: a product push, a migration, a quarter. Its members are
chosen by milestone, by label, or by both. One milestone on its own is not a project.

```
[mac] tea api --login gitea.stump.rocks 'orgs/<org>/projects?limit=50'
[mac] tea api --login gitea.stump.rocks 'repos/<owner>/<repo>/projects?limit=50'
[mac] tea api --login gitea.stump.rocks -X POST 'orgs/<org>/projects' \
        -d '{"title":"Slate redesign","description":"Milestones: Slate redesign (msgbrowse), Slate redesign (web); label: redesign"}'
[mac] tea api --login gitea.stump.rocks 'orgs/<org>/projects/<id>/columns'
[mac] tea api --login gitea.stump.rocks -X POST 'orgs/<org>/projects/<id>/columns' \
        -d '{"title":"In progress"}'
```

A project cannot contain a milestone, and a milestone cannot link to a project. So the membership
rule is recorded twice: the project description names the milestones and labels that define it,
and every matching ticket is added as an item. Keep the description current when a milestone is
added or closed, and re-run the label query when new tickets pick up the label.

### Adding an issue: the id trap

The route takes the **global issue id, not the repo-local number**
(`shared/project.go:1672-1674`). Passing the number succeeds on small repos where the two coincide
and then adds the wrong issue, or a 404, once they diverge. Resolve the id every time.

```
[mac] tea api --login gitea.stump.rocks 'repos/<owner>/<repo>/issues/<number>' \
        | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])'
[mac] tea api --login gitea.stump.rocks -X POST \
        'orgs/<org>/projects/<id>/columns/<column_id>/issues/<GLOBAL_ID>'
[mac] tea api --login gitea.stump.rocks 'orgs/<org>/projects/<id>/columns/<column_id>/issues'
[mac] tea api --login gitea.stump.rocks -X POST 'orgs/<org>/projects/<id>/issues/<GLOBAL_ID>/move' \
        -d '{"columnID":<column_id>}'
[mac] tea api --login gitea.stump.rocks -X DELETE \
        'orgs/<org>/projects/<id>/columns/<column_id>/issues/<GLOBAL_ID>'
```

- Adding to a column adds the issue to the project first if it is not a member, then places it.
- Every project gets a default column, named `Backlog`, at creation. Add `To Do`, `In progress`,
  and `Done` beside it if the board is wanted. The stage labels remain the source of truth for
  stage; the column is a view.
- `POST .../columns/<column_id>/default` changes the default column. `POST .../columns/move`
  reorders columns.
- Repo-level projects need the repo's Projects unit enabled. `has_projects` on the repo JSON
  says whether it is.
- **`/workflows` under a project is in upstream (`api.go:808-809`) and returned 404 on the live
  instance on 2026-12-17.** Do not script against it there.

## Queries worth keeping

```
[mac] tea issues list --login gitea.stump.rocks --repo <owner/repo> --state open \
        --fields index,title,labels,milestone -o json --limit 200
[mac] tea issues list --login gitea.stump.rocks --repo <owner/repo> -L size/XL --state open
[mac] tea issues list --login gitea.stump.rocks --repo <owner/repo> -K all -m 'Epic A'
```

`-K pulls` applies the same filters to pull requests, which is how a milestone is checked for
open PRs before it is closed. The second query is how a label-defined project finds its members.
