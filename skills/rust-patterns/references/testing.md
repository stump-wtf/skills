# Testing in Rust

`cargo test`, the real database, and as few test crates as possible: insta, proptest, `http-body-util`, and
`tower` for `oneshot`. This matches the Go apps, which use no assertion or mock library (0 of 1,383 test files
in six apps on 2026-12-25).

## Shape

- **Unit tests** sit in the file they test, in `mod tests`, and cover pure logic: parsing, the settings ladder,
  backoff.
- **Integration tests** are one binary, `tests/it/main.rs`, with a module per surface: `http`, `feed`, `store`,
  `cli`, `mcp`. They use only the public API of the crate.
- **A test's name is a sentence that is true when it passes**: `an_open_stream_does_not_hold_up_shutdown`,
  not `test_shutdown`.
- Got comes first: `assert_eq!(got, want, "{name}")`. Put the response body in the message.
- Return early with `unwrap` in tests. The lints allow it there.

Tables are arrays of tuples with a comment that names the columns. Switch to a struct past five:

```rust
        // name, flag, variable, file, want
        let tests = [
            ("nothing set", None, None, None, 10),
            ("file", None, None, Some(1), 1),
            ("variable beats file", None, Some("2"), Some(1), 2),
            ("flag beats both", Some(3), Some("2"), Some(1), 3),
            ("an empty variable is not set", None, Some(""), Some(1), 1),
        ];
        for (name, flag, variable, file, want) in tests {
            let env = |_: &str| variable.map(str::to_owned);
            let got = pick(flag, env, "NOTES_MAX_CONNECTIONS", file).unwrap();
            assert_eq!(got.unwrap_or(MAX_CONNECTIONS), want, "{name}");
        }
```

## Database

`#[sqlx::test]` creates a database for each test, runs the migrations, and passes the pool in. Tests run in
parallel and cannot see each other's rows.

```rust
#[sqlx::test]
async fn a_database_error_never_reaches_the_client(pool: PgPool) {
    let app = App::new(pool.clone(), "notes.example");
    pool.close().await;
    let (status, answer) = send(&app, post("home", r#"{"body":"milk"}"#)).await;
    assert_eq!(status, 500);
    assert_eq!(
        answer,
        json!({"error": {"code": "internal", "message": "internal error"}})
    );
}
```

Without `DATABASE_URL` these tests fail. They do not skip, which is right: a suite that skips its database
tests reports green and has checked nothing.

## Routes

Call the router directly. There is no port and no client:

```rust
async fn send(app: &App, request: Request<Body>) -> (StatusCode, Value) {
    let response = router(app.clone()).oneshot(request).await.unwrap();
    let status = response.status();
    let bytes = response.into_body().collect().await.unwrap().to_bytes();
    (
        status,
        serde_json::from_slice(&bytes).unwrap_or(Value::Null),
    )
}
```

One table per route: the good case, each validation failure, a missing parent, and a body that is not JSON.
Assert the status and `error.code`.

## Streams and shutdown

These need a socket. `start` binds port 0, spawns the production `serve`, and returns the URL. Always read with
a deadline, so a bug fails the test instead of hanging the suite:

```rust
    timeout(Duration::from_secs(5), read)
        .await
        .expect("events in time");
```

Three tests cover a stream: a reconnect with `Last-Event-ID` gets what it missed and then live events; an open
stream does not delay shutdown; and a client that falls behind is ended, not skipped, if there is a buffer.

## Commands

Run the binary that cargo built, with none of the developer's own settings:

```rust
fn notes(args: &[&str]) -> Command {
    let mut command = Command::new(env!("CARGO_BIN_EXE_notes"));
    command.args(args);
    for (name, _) in std::env::vars().filter(|(name, _)| name.starts_with("NOTES_")) {
        command.env_remove(name);
    }
    command
}
```

- One table for exit codes and stderr. One test that `--json` prints only JSON with `RUST_LOG=trace`. One that
  closes the pipe after the first line, with more output than a pipe holds.
- `Command::output()` blocks. If the test also runs the server, wrap it in `spawn_blocking`.
- `insta::assert_snapshot!` for `--help`. Accept a change with `INSTA_UPDATE=always cargo test`, then read the
  diff. In CI (`CI=true`) insta never writes a snapshot.

## Time

```rust
    #[tokio::test(start_paused = true)]
    async fn waits_double_and_the_last_error_comes_back() {
```

The clock jumps to the next timer whenever every task is idle, so a test of an hour of retries takes no time and
can assert the exact total. Do not combine it with a database or a socket: the clock jumps while the reply is on
its way, and the pool reports a timeout (3 of 3 runs).

## Properties

proptest wherever there is a parser or a round trip. It replaces Go's fuzz targets, runs in the normal suite,
and saves failing inputs in `proptest-regressions/`, which is committed:

```rust
    proptest! {
        #[test]
        fn what_we_print_we_can_read(seconds: u64) {
            let ttl = Ttl { seconds };
            prop_assert_eq!(ttl.to_string().parse(), Ok(ttl));
        }

        #[test]
        fn no_input_panics(text: String) {
            let _ = text.parse::<Ttl>();
        }
    }
```

For a state machine that several tasks drive, generate a random list of steps and check the rule after each
one. Verus proves a rule for one transition function. It does not search orderings.

## Concurrency

Safe Rust has no data races, so there is no `-race` run. Races in logic remain. Force the order instead of
hoping for it: hold one transaction open, or make tasks meet at a `tokio::sync::Barrier`. Never `sleep` to wait
for a result; wait on the result, with a deadline.

## Other services

Fake them with an axum `Router` on port 0 that returns what the real one returned, including a hang and a
broken body. Pass its URL through settings. Browser code is plain ES modules tested with `node --test`; fail
when `node` is missing, because a skip looks the same as a pass.

## Makefile

`make test` works from a clean checkout. Locally it starts a disposable Postgres; CI sets `DATABASE_URL` for
its own:

```make
PG_NAME ?= notes-test-pg
PG_PORT ?= 55432
DATABASE_URL ?= postgres://notes:notes@127.0.0.1:$(PG_PORT)/notes
export DATABASE_URL

ifneq ($(origin DATABASE_URL),file)
test-db:
	@echo "test-db: using DATABASE_URL from the $(origin DATABASE_URL)"
else
# Ask over TCP. While the image initializes, its first server answers on the
# socket and then shuts down.
test-db:
	@docker start $(PG_NAME) >/dev/null 2>&1 || docker run -d --name $(PG_NAME) \
		-p 127.0.0.1:$(PG_PORT):5432 -e POSTGRES_USER=notes -e POSTGRES_PASSWORD=notes \
		postgres:18-alpine >/dev/null
	@for _ in $$(seq 60); do \
		docker exec $(PG_NAME) pg_isready -q -h 127.0.0.1 -U notes && exit 0; sleep 1; \
	done; echo "test-db: Postgres did not start" >&2; exit 1
endif
```

Go needs `-count=1` here because it caches results without knowing about the database. cargo does not cache test
results. Use `cargo nextest` only when a suite needs a timeout per test.

## Prove the test

Break the code, run the suite, and put it back. Useful breaks: off by one in a resume, the wrong stream for logs,
a lock removed, a limit removed, two settings swapped. If nothing fails, the test is missing.
