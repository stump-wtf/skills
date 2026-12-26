---
name: go-patterns
description: >-
  House style for writing Go in stump.wtf services and CLIs, taken from what the apps do rather than
  from a style guide. Use whenever writing, reviewing, refactoring, or scaffolding Go here: a new
  service or package, an HTTP route or handler, an SSE stream, a Cobra command, config and
  environment settings, pgx queries and migrations, error types, logging, goroutines, or tests.
  Load it before choosing a library or a test tool, because the choices are already made: which to
  use and which to avoid, how a repo is laid out, how tests are named and structured, and how
  database tests get a real Postgres. Also load when asked how do we do X in Go, which test
  framework, why is this test flaky, or when requests are cut off during a deploy or tests pass
  without a database. For Rust, use rust-patterns.
license: MIT
metadata:
  family: "coding"
---

# Go patterns

**The standard library first, one package per subject under `internal/`, errors that carry a code, and tests
that go through the front door against the real database.**

This is what burrow, cairn, switchboard, harness, reduit, and msgbrowse do, read from each `main` on
2026-12-25. Where they disagree, the choice is in the [last table](#where-the-apps-disagree). In an existing
repo, its own `AGENTS.md`, `Makefile`, and neighbors win.

## Use these

| Need | Use | Not |
|---|---|---|
| Routing | `http.ServeMux` with method patterns, `GET /v1/feeds/{name}` | a framework. chi stays where it is |
| Database | pgx v5 and raw SQL. SQLite through `modernc.org/sqlite` | an ORM, a query generator |
| Migrations | numbered `.sql` files, embedded, run at startup under an advisory lock | a separate tool |
| CLI | Cobra | a second flag library |
| Config | flag, then environment, then TOML file, then default, from one table of settings | Viper's `AutomaticEnv`: nothing lists what the app reads |
| Errors | a small `errs` package: stable codes and sentinels | matching on error text |
| Logs | `log/slog`, JSON to stderr for services | `fmt.Println`, a second log library |
| HTML | `html/template` + htmx from `go:embed` | a single-page app, a bundler |
| MCP | `modelcontextprotocol/go-sdk`, calling what the route calls | a second copy of the logic |
| Tests | `testing`, `httptest`, a real Postgres | testify, go-cmp, a mock library: none is in any of the six |

## Layout

```
cmd/<app>/main.go    signals, exit code, wiring. No logic
internal/<subject>/  one package per subject: store, httpapi, hours, budget
internal/db/migrations/0001_init.sql
Makefile             check, lint, test, build
```

- **No `pkg/`.** None of the six has one. Nothing here is a library until a second repo imports it, and then it
  becomes its own repo.
- **No `service`, `repository`, `handler`, `models`, or `utils`.** Name a package for its subject. Callers read
  `hours.Parse`, not `utils.ParseHours`.
- A package comment says what the package owns and what it refuses to own.
- The module path is the public one, `github.com/stump-wtf/<repo>`, or `go install` works only inside our
  network.

## The rules

1. **A handler parses, calls one function, and returns.** The API route, the MCP tool, and the page call the
   same function.
2. **Wrap with the package and the action:** `fmt.Errorf("db: apply %s: %w", name, err)`. Not
   "failed to": the reader already knows it failed. 1,215 wraps start with the package, 3 with "failed to".
3. **Errors that callers branch on have a code**, found with `errors.As`, never by reading text.
4. **Handle an error or return it, not both.** Log it once, where it stops.
5. **`context.Context` comes first, and every wait has a limit**: headers, body, outgoing request, shutdown.
6. **Whoever starts a goroutine waits for it.** It ends on the context, and the caller joins it before
   returning.
7. **Pass the clock in, or test with `testing/synctest`.** Do not sleep in tests.
8. **Accept the concrete type.** Write an interface where it is used, and only when there are two
   implementations.
9. **`// Governing: SPEC-0004, ADR-0012`** at the point that implements it. 1,469 files have one.
10. **`panic` only for what cannot happen**: no random source, or a schema that is wrong at startup. A request, a
    file, or a peer never causes one. The six apps have 16 between them.

Format with `gofmt`, imports in three groups: standard library, external, this module. JSON fields are
`snake_case`. Log messages start in lowercase, as 917 of 935 do. Not needed since Go 1.22: `item := item` in a loop.

## Which test for what

| You wrote | Test it with |
|---|---|
| A parser or formatter | a table, and a `Fuzz` target that round-trips |
| A route | the real handler with `httptest`, and one table of cases |
| A stream or shutdown | a listener on port 0 and a real client |
| SQL | the real Postgres, one schema for each test |
| SQL that depends on locks | two transactions in one test |
| Retries and timers | `synctest.Test` |
| A command | `run(args)` with its streams passed in, or the built binary for signals and pipes |
| A payload others consume | a golden file and `-update` |
| Browser JavaScript | `node --test` |

Then break the code on purpose and watch the test fail.

## Traps

| You see | Because | Do |
|---|---|---|
| Requests are cut on every deploy | `ListenAndServe` returns as soon as `Shutdown` is called, and `main` exits | wait for `Shutdown` to return: `references/http.md` |
| Shutdown always takes the full limit | `Shutdown` waits for open streams and does not cancel their contexts | `RegisterOnShutdown`: `references/sse.md` |
| Database tests are green on a machine with no database | they skip when the variable is unset | `t.Fatal`: `references/testing.md` |
| Still green after breaking the schema | Go caches test results and does not know about the database | `-count=1` |
| Postgres is ready, then refuses connections | the image starts a temporary server on the socket first | probe with `-h 127.0.0.1` |
| `export X=$TYPO` breaks startup or blanks a setting | an empty variable was treated as a value | treat empty as unset |
| `-race` does not build | it needs cgo, and release builds turn cgo off | `CGO_ENABLED=1` for that run only |
| A client hangs forever | `http.DefaultClient` has no timeout | an `http.Client` with `Timeout` |

## Before the PR

From the repo root, on the Mac or in CI:

```sh
make check    # gofmt, vet, module tidiness, tests, and the race detector
```

## Where the apps disagree

| Subject | Today | For new code |
|---|---|---|
| Router | chi in cairn and switchboard, `ServeMux` in burrow, harness, and msgbrowse | `ServeMux`. Groups with their own guard are nested muxes, as in burrow |
| Test package | burrow writes `package x_test`, the others `package x` | `package x_test`. It keeps tests on the public surface |
| No test database | switchboard and cairn skip, burrow fails | fail |
| Log stream | switchboard's and cairn's servers use stdout | stderr, so a command's stdout is only data |
| Linter | golangci-lint in switchboard, `go vet` elsewhere | golangci-lint, standard set, pinned |
| CLI library | the `flag` package in switchboard, Cobra in cairn, harness, reduit, and msgbrowse | Cobra |

Do not convert an app just to match. Follow the table when you write something new.

Counts in this skill come from `git grep` on `origin/main` of each app. For example, the wraps in rule 2:

```sh
# in a checkout of the app. -P, because git's -E does not know \s and \b on macOS and silently finds nothing
git grep -hP 'fmt\.Errorf\("[a-z0-9]+: .*%w' origin/main -- '*.go' ':!vendor' ':!*_test.go' | wc -l
```

## References

Resolve these against this skill's own directory.

- `references/http.md`: routes, errors, limits, startup, and shutdown.
- `references/sse.md`: event streams that lose nothing.
- `references/cli.md`: commands, exit codes, output, and settings.
- `references/storage.md`: queries, transactions, migrations, and work queues.
- `references/testing.md`: test shape, the database, golden files, fuzzing, time, and the Makefile.
