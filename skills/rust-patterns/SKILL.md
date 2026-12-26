---
name: rust-patterns
description: >-
  House style for writing Rust in stump.wtf services and CLIs, and the Rust twin of go-patterns.
  Use whenever writing, reviewing, or scaffolding Rust here: a new service or crate, an axum route
  or handler, an SSE stream, a clap command, config and environment settings, sqlx queries and
  migrations, an MCP endpoint, error types, logging, or a Verus proof. Load it before choosing a
  crate or a test tool, because the choices are already made: which crates to use and which to
  avoid, how a repo is laid out, how tests are structured, which kinds of test to write for what,
  and what belongs in the proved core. Also load when asked how do we do X in Rust, which test
  framework, how should this be tested, or when a Rust server hangs on shutdown, leaks an error to
  a client, or breaks a pipe. Not for deciding whether to port a Go app.
license: MIT
metadata:
  family: "coding"
---

# Rust patterns

**Decisions live in a pure crate that Verus proves. Everything else is boring axum, sqlx, and clap, and it
is tested through the front door: the router, the socket, the database, the binary.**

These patterns carry over what the Go apps already do, and each one was built and tested in a small service
on 2026-12-25. None had run in production then. In an existing repo, its own `AGENTS.md` and `Cargo.toml`
win.

## Use these

Versions are from 2026-12-25. Re-derive with `cargo info <crate>`.

| Need | Use | Not |
|---|---|---|
| HTTP | axum 0.8, tower-http 0.7 | `axum::serve` in production: it never cuts off a client that stalls in its headers |
| Database | sqlx 0.9, `query!` macros, raw SQL | an ORM. SQLite is sqlx too, and FTS5 is built in |
| Migrations | `sqlx::migrate!()` at startup | a separate tool. It already takes a Postgres advisory lock |
| CLI | clap 4 derive | clap's `env` feature: see [traps](#traps) |
| Config | serde + `toml`, and one `pick` function | `config`, figment (last release May 2024) |
| Errors | one enum per crate with thiserror 2 | anyhow: it erases the variant that picks the status and the exit code |
| Logs | tracing, JSON to stderr | the default writer, which is stdout |
| Secrets | secrecy `SecretString`, from the environment | a flag |
| HTML | Askama + htmx, server-rendered | a single-page app |
| MCP | rmcp 3 at `/mcp` | a second copy of the logic: a tool calls what its route calls |
| Metrics | `metrics` + the Prometheus exporter, on their own port | labels with raw paths |
| Tests | `cargo test`, `#[sqlx::test]`, proptest, insta | an assertion library, rstest, a mock library |
| Proofs | Verus | a second formal tool |

Not tried yet, so prove it in a branch before you rely on it: OIDC (`openidconnect` 4), terminal UIs
(ratatui), and object storage.

## Layout

```
crates/app-core/   no_std, no I/O, proved with Verus. Decides.
crates/app/        everything else. Does.
  src/main.rs      parse, set up logs, return an ExitCode. No logic
  src/lib.rs       so tests/ can reach the modules
  src/{cli,config,error,http,feed,store}.rs    one file per subject
  tests/it/main.rs one integration binary, one module per surface
  migrations/      0001_init.sql, ...
  .sqlx/           cached query checks, committed
```

- Name a module for what it does (`feed`, `store`), as the Go apps name packages. No `utils`, `models`, or
  `services`.
- Start with one crate. Add `app-core` when there is a decision worth proving, and split further only when a
  second binary needs the code.
- One integration binary: each file directly under `tests/` is linked separately, which is slow.

## The rules

1. **A handler parses, calls one function, and returns.** The API route, the MCP tool, and the page call
   the same function, so they cannot disagree.
2. **One error enum decides everything.** Variant to code, code to HTTP status and exit code, each in an
   exhaustive `match`. The client sees the code's fixed message; the log sees the cause.
3. **No panic in shell code.** The lints below make `unwrap`, indexing, and unchecked arithmetic fail the
   build. Tests may use them.
4. **Every wait has a limit**: headers, body, handler, drain, outgoing request, retry count.
5. **Shutdown is a signal, a cancelled token, and a deadline.** Every stream watches the token.
6. **Assume a handler can stop at any `.await`.** When the client hangs up, axum drops it. Work that must
   finish goes in `tokio::spawn`.
7. **Take the clock, the environment, and the random source as arguments** in anything you want to test.
8. **`// Governing: SPEC-0004, ADR-0012`** comments carry over from Go unchanged.
9. **No trait until there are two implementations.** Tests use the real thing, not a mock.

```toml
[lints.rust]
unsafe_code = "forbid"

[lints.clippy]
arithmetic_side_effects = "deny"
indexing_slicing = "deny"
panic = "deny"
todo = "deny"
unwrap_used = "deny"
expect_used = "deny"
```

`clippy.toml` lets tests off:

```toml
allow-expect-in-tests = true
allow-indexing-slicing-in-tests = true
allow-panic-in-tests = true
allow-unwrap-in-tests = true
```

## Which test for what

| You wrote | Test it with |
|---|---|
| A decision: state machine, routing, budget, resume | a Verus lemma, and a mutant that breaks it |
| A parser or formatter | proptest: what we print we can read, and no input panics |
| A route | `#[sqlx::test]` + `oneshot` on the router, one table of cases |
| A stream, a timeout, shutdown | a real listener on port 0 and a real client |
| SQL that depends on locks or order | two transactions in one test |
| Retries, backoff, timers | `#[tokio::test(start_paused = true)]`, no database |
| A command | the built binary: exit code, stdout, stderr |
| Help text, generated files | insta snapshot |
| Browser JavaScript | `node --test` |

Then break the code on purpose and watch the test fail. A test that has never failed is not evidence.

## Traps

All measured on 2026-12-25 with the versions above.

| You see | Because | Do |
|---|---|---|
| A misspelled variable stops the server | clap's `env` parses an empty value and fails. In Go we treat it as unset | `pick` in `references/cli.md` |
| `--help` prints a token | clap shows the current value of an `env` flag | secrets are never flags |
| JSON output will not parse | tracing writes to stdout by default | `.with_writer(io::stderr)` |
| `notes list \| head` panics | `println!` panics on a closed pipe | `writeln!`, and treat `BrokenPipe` as success |
| Shutdown never finishes | an SSE stream has no end, and axum waits for it | end streams on the token, then a drain deadline |
| A connection stays open for good | `axum::serve` has no header timeout. Half a request was still open after 45 s | the `serve` loop in `references/serving.md` |
| Clients get a plain-text error | axum's `Json` answers its own refusals | the `Json` wrapper in `references/http.md` |
| A panic drops the connection | nothing catches it | `CatchPanicLayer` |
| MCP answers 403 behind the proxy | rmcp allows only loopback host names by default | `with_allowed_hosts` |
| A client skips an event | an identity column can commit 6 before 5 | number rows under a lock: `references/storage.md` |
| A renamed column still builds | `.sqlx` is a cache | `make queries-check` in CI |
| `pool timed out` at once in a test | a paused clock and a real database do not mix | pause the clock only in tests without I/O |
| A proof run is green and proves nothing | `cargo verus` skips a crate without its metadata table | the gates in `references/verus.md` |

## Before the PR

From the repo root, on the Mac or in CI:

```sh
make check           # fmt, clippy with warnings as errors, tests. Starts its own Postgres
make queries-check   # .sqlx matches the migrations
make verify mutants  # when app-core changed
```

## References

Resolve these against this skill's own directory.

- `references/http.md`: router, limits, the error type, the `Json` wrapper, pages, CSRF, MCP.
- `references/serving.md`: the accept loop, shutdown, and both kinds of SSE stream.
- `references/cli.md`: commands, exit codes, output, the settings ladder, secrets, logs.
- `references/storage.md`: queries, transactions, ordering, migrations, SQLite.
- `references/testing.md`: how each kind of test is written, and the Makefile targets.
- `references/verus.md`: what to prove, how the core is shaped, and the gates that make green mean proved.
