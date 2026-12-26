# Storage in Go

pgx v5 and SQL you can read. No ORM, no query generator, no migration tool.

## Queries

```go
	rows, err := s.db.QueryContext(ctx, `SELECT id, email, name, oidc_groups FROM users ORDER BY created_at, id`)
	if err != nil {
		return nil, fmt.Errorf("store: list users: %w", err)
	}
	defer rows.Close()
```

- **Check `rows.Err()` after the loop.** A connection that drops halfway ends the loop normally, and you return
  half a list with no error.
- With pgx directly, `pgx.CollectRows(rows, pgx.RowToStructByName[User])` replaces the loop and that check.
- `pgx.ErrNoRows` becomes `errs.ErrNotFound` in the store. Nothing above it knows about pgx.
- Every list has a `LIMIT` and a total order. Add `id` to break ties.
- Never build SQL from input. Column names come from a fixed list.
- `context` goes to every call, so a client that hangs up also stops its query.
- Methods on one concrete `Store`. No repository interface: there is one database, and tests use a real one.
- Filter by tenant in the query, not after it.

## Transactions

```go
func (s *Service) inTx(ctx context.Context, fn func(tx pgx.Tx) error) error {
	tx, err := s.pool.Begin(ctx)
	if err != nil {
		return fmt.Errorf("annotation: begin tx: %w", err)
	}
	defer func() { _ = tx.Rollback(ctx) }()
	if err := fn(tx); err != nil {
		return err
	}
	if err := tx.Commit(ctx); err != nil {
		return fmt.Errorf("annotation: commit tx: %w", err)
	}
	return nil
}
```

- The deferred rollback does nothing after a commit.
- Publish to a hub **after** the commit. Before it, listeners look and find nothing.
- Do not call another service while a transaction is open.
- Let the database decide a race: a unique index and `ON CONFLICT`, or `UPDATE … WHERE state = 'pending'` and a
  look at the row count. Reading first and writing after is a bug.

## Numbering rows that clients follow

A `bigserial` is taken early and becomes visible at commit, so row 7 can appear before row 6. Update a counter on
the parent row instead, first thing in the transaction:

```sql
		UPDATE hooks SET next_seq = hooks.next_seq + 1
		FROM artifacts a
		WHERE hooks.artifact_id = a.id AND a.public_id = $1 AND a.expires_at > now()
		RETURNING hooks.id, hooks.next_seq, hooks.request_cap
```

The lock on that row makes the next writer wait until this one commits. That is
[cairn's webhook capture](https://github.com/stump-wtf/cairn/blob/main/internal/webhook/service.go).

## Work queues

`FOR UPDATE SKIP LOCKED` hands each row to one worker, across processes:

```sql
	WITH claim AS (
		SELECT artifact_id, reason, attempts
		  FROM search_queue
		 WHERE not_before <= now()
		 ORDER BY not_before, artifact_id
		 LIMIT $1
		   FOR UPDATE SKIP LOCKED
	), taken AS (
```

- Say in the comment what a crash costs. cairn deletes on claim and accepts losing the work, because the next
  write repairs it. switchboard keeps the row with a lease.
- A lease has an upper limit. Multiplying an unchecked number of seconds by `time.Second` can overflow and give
  a lease that has already ended.

## Migrations

The exemplar is [switchboard's db.go](https://github.com/stump-wtf/switchboard/blob/main/internal/db/db.go).

```go
//go:embed migrations/*.sql
var migrationsFS embed.FS
```

- `migrations/0001_init.sql` and up, run at startup in name order, each in its own transaction, recorded in
  `schema_migrations`.
- **Hold `pg_advisory_lock` around the whole run**, on one connection. Two instances that start together
  otherwise both apply the same file.
- **Never edit a file that has shipped.** Databases that ran it will not run it again. msgbrowse checks this in
  CI with `make check-migrations`.
- The old binary runs against the new schema during a deploy. Add first, remove in a later release.
- `applyMigrations` takes an `fs.FS`, so a test can pass a file that fails and check the rollback.
- Bound the wait at startup. burrow allows 30 s to connect and migrate, then exits with an error.

## SQLite

For a single-user app on one machine: `modernc.org/sqlite`, which needs no cgo.

- Pragmas belong in the connection string, because they apply to each connection in the pool:
  `_pragma=busy_timeout(5000)`, `journal_mode(WAL)`, and `foreign_keys(1)`. SQLite does not enforce foreign keys
  unless asked.
- One writer: `SetMaxOpenConns(1)` on the pool that writes.
