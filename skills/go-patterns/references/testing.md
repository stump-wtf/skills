# Testing in Go

The standard library and the real database. No testify, no go-cmp, no mock library: 0 of 1,383 test files in six
apps use one (2026-12-25).

## Shape

- **`package x_test`**, so a test sees what a caller sees. `package x` only for something with no public way in.
- **The name is a sentence that is true when the test passes**: `TestServeDrainsInFlightRequests`,
  `TestAccessConnectHidesInvisibleRowsAndKeys`. Not `TestServer2`.
- A comment above says what went wrong before, or which rule this holds.
- **The message must be enough to fix it without a debugger**: input, got, want.
- `t.Fatalf` when the rest makes no sense without it, `t.Errorf` when it does.
- Helpers call `t.Helper()`, take `t` first, fail by themselves, and clean up with `t.Cleanup`.
- `t.TempDir()` for files and `t.Setenv()` for variables. A test that calls `t.Setenv` cannot use `t.Parallel`.

```go
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			signInAs(t, e, tc.groups...)
			if got := visibleModels(t, e); strings.Join(got, ",") != strings.Join(tc.want, ",") {
				t.Fatalf("groups %v:\n got %v\nwant %v", tc.groups, got, tc.want)
			}
		})
	}
```

Use a table when only the data changes. A `wantErr bool` or an `if` in the loop means these are two tests.

## Database

**One schema for each test, and no database is a failure.** The exemplar is burrow's
[storetest](https://github.com/stump-wtf/burrow/blob/main/internal/store/storetest/storetest.go): it creates a
schema, sets `search_path` in the URL, runs the real migrations, and drops the schema in `t.Cleanup`.

```go
	dsn := os.Getenv("BURROW_TEST_DATABASE_URL")
	if dsn == "" {
		t.Fatalf("BURROW_TEST_DATABASE_URL is unset, and burrow's tests only run against a real Postgres.\n" +
```

switchboard and cairn call `t.Skip` there, so `go test ./...` reports `ok` for a store that nobody tested.

A race needs two transactions that overlap on purpose. Begin A, begin B, commit B first, and check what a reader
sees. Two goroutines and luck is not a test.

## Routes

Run `Routes()`, not one handler, so auth, limits, and middleware count:

- `httptest.NewRequest` and `httptest.NewRecorder` for most.
- `httptest.NewServer` when cookies, redirects, or streaming matter.
- Check the status, the error code, and that the body does **not** contain the internal error.
- **For each guarded route, one table with every wrong caller**: nobody, the wrong role, the wrong tenant.

Fake the other side of the network, not your own code: an `httptest.Server` that plays the OIDC issuer or the
upstream API, with its failures.

## Streams and shutdown

Use a real listener on `127.0.0.1:0`:

```go
	ctx, cancel := context.WithTimeout(t.Context(), 2*time.Second)
	defer cancel()
	if err := srv.Shutdown(ctx); err != nil {
		t.Fatalf("Shutdown with a stream open: %v", err)
	}
```

Test three things: resume after `Last-Event-ID` repeats and skips nothing, an open stream does not hold up
shutdown, and a request in flight finishes.

## Time

`testing/synctest` runs the code on a fake clock. Sleeping goroutines wake as soon as all of them wait:

```go
	synctest.Test(t, func(t *testing.T) {
		start := time.Now()
		failed := errors.New("failed")
		err := retry(t.Context(), 4, func(context.Context) error { return failed })
		if !errors.Is(err, failed) {
			t.Fatalf("got %v, want %v", err, failed)
		}
		if got, want := time.Since(start), 3500*time.Millisecond; got != want {
			t.Fatalf("waited %v, want %v", got, want)
		}
	})
```

That is 3.5 s of backoff in no time, checked exactly. It does not work across a real socket. There, wait for the
event itself: a channel that the handler closes, or a read that returns.

No app uses it yet, and their tests call `time.Sleep` 337 times. A sleep is too short on a busy runner and too
long everywhere else. Replace them as you touch them.

## Commands

Call the command with its streams, as cairn does:

```go
	var out, errOut bytes.Buffer
	streams := IOStreams{In: strings.NewReader(stdin), Out: &out, ErrOut: &errOut}
	root := NewRootCmd(streams, configPath)
	root.SetArgs(args)
```

- Clear the variables that the command reads with `t.Setenv("CAIRN_URL", "")`, or the test passes only on your
  machine.
- Check stdout, stderr, and the exit code separately.
- Build the binary for signals and closed pipes. Nothing else needs it.

## Golden files

For a payload that someone else consumes. `testdata/<name>.golden.json`, compared byte for byte, with a flag to
rewrite it:

```go
var updateGolden = flag.Bool("update", false, "rewrite the testdata/*.golden.json payload files")
```

Read the diff before you commit it. An update that nobody read is not a test.

## Fuzzing

Every parser gets a target that round-trips: what `Parse` accepts, `String` must print in a form that `Parse`
accepts again, with the same meaning. The exemplar is
[harness's hours](https://github.com/stump-wtf/harness/blob/main/internal/hours/fuzz_test.go). Seeds run on every
`go test`. `make fuzz` searches for a limited time. Commit what it finds under `testdata/fuzz`.

## Makefile

```make
test: test-db
	$(GO) test -count=1 ./...

# -race needs CGO enabled.
race: test-db
	CGO_ENABLED=1 $(GO) test -race -count=1 ./...
```

- `test-db` starts a throwaway `postgres:18-alpine`, or does nothing when CI has set the variable.
- **Probe with `pg_isready -h 127.0.0.1`.** The image first runs a temporary server on the socket, so a socket
  probe says ready and the server then goes away.
- `-count=1`: the test cache does not know whether the database is there.
- A step that needs `node` fails when `node` is missing. "Not found; skipping" is a green check for nothing.
