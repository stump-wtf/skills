# Storage in Rust

Postgres for services, SQLite for single-user tools, sqlx for both. Raw SQL, as in the Go apps.

## Queries

```rust
pub async fn after(pool: &PgPool, feed: i64, seq: i64, limit: i64) -> Result<Vec<Note>, Error> {
    let notes = sqlx::query_as!(
        Note,
        "SELECT seq, body FROM notes WHERE feed_id = $1 AND seq > $2 ORDER BY seq LIMIT $3",
        feed,
        seq,
        limit
    )
    .fetch_all(pool)
    .await?;
    Ok(notes)
}
```

- `query!` checks the SQL, the argument types, and nullability against a real schema at compile time.
- Every list has a `LIMIT`.
- `fetch_optional` plus `ok_or_else` for a row that may be missing. `fetch_one` turns a missing row into an
  internal error.
- Free functions in `store.rs` that take a pool or a transaction. No repository trait: there is one database,
  and tests use it.

**The check is cached.** `cargo sqlx prepare` writes `.sqlx/`, which is committed so that builds need no
database. The cache is trusted, not re-checked: with a column renamed in a new migration, `cargo check` still
passed. `make queries-check` failed, and so did 8 tests. Run it in CI.

Put this in `.cargo/config.toml` so a stray `DATABASE_URL` does not change how the build behaves:

```toml
[env]
SQLX_OFFLINE = "true"
```

## Transactions

A store function that must be atomic with something else takes the transaction. The caller owns begin and
commit:

```rust
    let mut tx = app.pool.begin().await?;
    let seq = store::add(&mut tx, feed, body).await?;
    tx.commit().await?;
    app.changed.send_replace(());
```

- Dropping `tx` rolls back, so an early `?` is safe.
- Wake listeners after the commit. Before it, they look and find nothing.
- Do not call another service while a transaction is open.

## Numbering rows that clients follow

A client that resumes after 6 must never have missed 5. An identity column or a sequence does not promise
that: a transaction can take 5, be slow, and commit after the one that took 6. Take the number under a lock
that lasts until the commit:

```rust
    let seq = sqlx::query_scalar!(
        "UPDATE feeds SET last_seq = last_seq + 1 WHERE id = $1 RETURNING last_seq",
        feed
    )
    .fetch_one(&mut **tx)
    .await?;
```

Writers to one feed wait for each other. Writers to different feeds do not. The test holds the first
transaction open and asserts that the second one waits:

```rust
    let mut first = pool.begin().await.unwrap();
    assert_eq!(store::add(&mut first, feed, "one").await.unwrap(), 1);

    let mut second = tokio::spawn({
        let pool = pool.clone();
        async move { crate::add(&pool, feed, "two").await }
    });
    timeout(Duration::from_millis(300), &mut second)
        .await
        .expect_err("the second note must wait for the first to commit");

    first.commit().await.unwrap();
    assert_eq!(second.await.unwrap(), 2);
```

A test that only inserts in a loop passes with either design.

## Migrations

```rust
    sqlx::migrate!().run(&pool).await?;
```

- Files in `migrations/`, `0001_init.sql` and up, embedded in the binary and run at startup.
- sqlx takes a Postgres advisory lock around the run, so two instances can start together. The Go apps do this
  by hand (switchboard's `internal/db/db.go`).
- Each file runs in its own transaction. `CREATE INDEX CONCURRENTLY` cannot, so put it alone in a file whose
  first line is `-- no-transaction`.
- **Never edit a file that has shipped.** sqlx stores a checksum and refuses to start.
- The schema has to work for the old binary too while a deploy is in progress: add first, remove in a later
  release.
- **Add this `build.rs`.** Without it, a build whose only change is a new `.sql` file reports success and embeds
  the old set:

```rust
fn main() {
    println!("cargo:rerun-if-changed=migrations");
}
```

## Pool

`PgPoolOptions::new().max_connections(n)`, with `n` from settings and 10 as the default. Add up every instance
and stay under the server's `max_connections`. Set `acquire_timeout` to 5 s: the default is 30 s, as long as the
whole request may take.

## SQLite

For a tool with one user and one process: `sqlx` with the `sqlite` feature. FTS5 is compiled in, checked with a
`MATCH` query. It builds C code, so a cross-compile needs a C compiler for the target. The Go apps use
`modernc.org/sqlite` to avoid that.

- Turn on WAL with `SqliteConnectOptions::journal_mode`. sqlx already enables foreign keys and a 5 s
  `busy_timeout`.
- One writer: a pool with `max_connections(1)` for writes and a second one for reads.
