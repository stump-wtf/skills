# HTTP in Go

`net/http` does it all: method patterns since Go 1.22, cross-origin protection since 1.25. The exemplar is
[burrow](https://github.com/stump-wtf/burrow/blob/main/internal/httpapi/server.go).

## Routes

```go
	mux := http.NewServeMux()
	mux.HandleFunc("GET /{$}", s.handleRoot)
	mux.HandleFunc("GET /auth/oidc/start", s.handleOIDCStart)
```

- `{$}` matches only that path. Without it, `GET /` catches everything.
- `r.PathValue("name")` reads `{name}`.
- **Put routes that share a guard on their own mux**, and mount that mux through the guard. A new route is then
  guarded by where it is registered:

```go
	// Every console route, present and future, is mounted through the
	// cross-origin check: register console pages on the console mux above,
	// never on the outer mux, where a more specific pattern would bypass it.
	guarded := s.sameOriginConsole(console)
	mux.Handle("/admin", guarded)
	mux.Handle("/admin/", guarded)
```

- `Routes() http.Handler` returns the whole tree with its middleware, so tests run what production runs.
- Handlers are methods on a `Server` struct that holds the dependencies. No globals, no `init`.

## Bodies

Cap every body once, at the edge:

```go
func limitBody(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.ContentLength > maxRequestBody {
			writeBodyTooLarge(w)
			return
		}
		r.Body = http.MaxBytesReader(w, r.Body, maxRequestBody)
		next.ServeHTTP(w, r)
	})
}
```

- A read past the cap fails with `*http.MaxBytesError`. Find it with `errors.As` and answer 413, not 400.
- Use `dec.DisallowUnknownFields()` on JSON that people write, such as admin input. Leave it off where an older
  server must accept a newer client.

## Errors

The exemplar is cairn: [errs.go](https://github.com/stump-wtf/cairn/blob/main/internal/errs/errs.go) and
[errors.go](https://github.com/stump-wtf/cairn/blob/main/internal/httpapi/errors.go). A domain error carries a
stable code:

```go
func CodeOf(err error) Code {
	if err == nil {
		return ""
	}
	var de *Error
	if errors.As(err, &de) {
		return de.code
	}
	return CodeInternal
}
```

One function turns a code into a status, and one writes the response:

```json
{"error": {"code": "not_found", "message": "not found or expired", "request_id": "…"}}
```

| Code | Status | Code | Status |
|---|---|---|---|
| `validation_failed` | 400 | `conflict` | 409 |
| `unauthorized` | 401 | `payload_too_large` | 413 |
| `forbidden` | 403 | `rate_limited` | 429 |
| `not_found` | 404 | `internal` | 500 |

- **The message comes from the code, never from `err.Error()`.** The error goes to the log with the request id.
- Unknown, expired, and not yours all answer the same `not_found`. A test compares the two bodies.
- Log 5xx at error and the rest at info: those are the caller's problem.
- An existing client contract wins. burrow's envelope is flat because its client expects that.

## Limits and shutdown

From [burrow's main.go](https://github.com/stump-wtf/burrow/blob/main/cmd/burrow/main.go):

| Limit | Value | Why |
|---|---|---|
| `ReadHeaderTimeout` | 10 s | half a request line otherwise holds a connection forever |
| `ReadTimeout` | 60 s | headers and body. It does not cut a slow handler |
| `IdleTimeout` | 120 s | keep-alive connections |
| `WriteTimeout` | not set | it runs from the end of the headers, so it would cut slow handlers and every stream |
| shutdown | 8 s | under the 10 s that Docker waits before it kills |

```go
func serve(ctx context.Context, srv *http.Server, ln net.Listener, grace time.Duration) error {
	failed := make(chan error, 1)
	go func() { failed <- srv.Serve(ln) }()

	select {
	case err := <-failed:
		return err
	case <-ctx.Done():
	}

	slog.Info("burrow shutting down", "grace", grace)
	drain, cancel := context.WithTimeout(context.Background(), grace)
	defer cancel()
	if err := srv.Shutdown(drain); err != nil {
		slog.Warn("shutdown grace ran out; closing the connections still open", "error", err)
		return srv.Close()
	}
	return nil
}
```

- **`Shutdown` runs in the function that returns.** The common form calls it in a goroutine and returns when
  `ListenAndServe` does. That happens the moment `Shutdown` starts, so the process exits and cuts the requests
  it meant to drain. Measured 2026-12-25: a 2 s request got an empty reply.
- `ctx` comes from `signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)` in `main`.
- Taking a `net.Listener` lets a test use port 0.
- Open streams need one more line: `references/sse.md`.

## Outgoing requests

- Build one `http.Client` with a `Timeout` and keep it. `http.DefaultClient` waits forever.
- `http.NewRequestWithContext`, always. Close the body. Read it through `io.LimitReader`.
- `url.PathEscape` each value that goes into a path. `Sprintf` alone breaks on a name like `a/b?c`.

## Pages

- `html/template`, parsed once at startup from `go:embed`. htmx is vendored and embedded too. No CDN, no bundler.
- **Cross-origin writes:** wrap every page mux in `http.NewCrossOriginProtection()`. It checks `Sec-Fetch-Site`
  and `Origin`, so forms need no token. A proxy that rewrites `Host` or drops `Origin` weakens it.
- A signed-in page sends `Cache-Control: no-store`, `X-Frame-Options: DENY`, and `frame-ancestors 'none'`.

## MCP

`mcp.NewStreamableHTTPHandler` from the official SDK, mounted on the same mux behind the same auth. A tool
validates, calls the function that the route calls, and maps the error through the same codes. Schemas are
inferred from the Go types, so a wrong one panics at startup and not in a request.
