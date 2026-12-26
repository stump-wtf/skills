# Event streams in Go

The exemplar is `handleRunStream` in
[cairn](https://github.com/stump-wtf/cairn/blob/main/internal/httpapi/stream.go). A client sees every event
once, in order, across reconnects.

## Decide which kind it is

| | A record | A hint |
|---|---|---|
| Example | cairn: the spans of a run | switchboard: "a todo arrived" |
| The truth | the stream, so nothing may be missed | the table, which the client reads again |
| `id:` | the row's sequence number | none |
| A slow client | is disconnected, reconnects, and resumes | loses the event, by design |

Write which one it is in the package comment. Most bugs here come from treating a hint as a record.

## The order that loses nothing

1. **Subscribe first.**
2. Read the rows after `Last-Event-ID`. An error here is still a normal JSON error, because no header has gone.
3. Send the headers, then the rows. Remember the last sequence number.
4. Send live events, and skip those that the rows already covered.

```go
	// Subscribe FIRST so an append between the replay read and the tail loop is
	// buffered, not dropped. Torn down on every exit path.
	sub := s.traj.Subscribe(id)
	defer sub.Close()
```

```go
				if ev.StreamSeq <= lastSeq {
					continue // already covered by the replay snapshot
				}
```

Swap steps 1 and 2 and an event that lands between them is lost, which a test on a quiet machine will not show.

**The sequence number must become visible in order.** A `bigserial` does not: two transactions can commit in the
opposite order to their ids, and a client that has seen 7 never asks for 6. Take the number from a counter row
that the transaction locks: `references/storage.md`. The test is in `references/testing.md`.

## Headers and flushing

```go
	h := w.Header()
	h.Set("Content-Type", "text/event-stream")
	h.Set("Cache-Control", "no-cache")
	h.Set("Connection", "keep-alive")
	// Defeat proxy response buffering so events flush to the browser immediately.
	h.Set("X-Accel-Buffering", "no")
	w.WriteHeader(http.StatusOK)

	rc := http.NewResponseController(w)
```

- `rc.Flush()` after each event or batch, and return on its error: the client has gone.
- `http.NewResponseController`, not `w.(http.Flusher)`. The assertion fails behind middleware that wraps the
  writer. The middleware needs an `Unwrap` method.
- Send a comment every 15 s or so. It keeps proxies from closing the connection and finds clients that left.
- `data:` must be one line. JSON always is. Split HTML on newlines and send a `data:` line for each.

## The fan-out

- One mutex, a map of subscribers, a buffered channel for each. **Publish never blocks**: one stuck browser must
  not stop the writer.
- When a buffer is full, a hint is dropped. A record stream closes a `lagged` channel instead, the handler
  returns, and the browser reconnects with `Last-Event-ID`.
- `Subscribe` takes the tenant and matches nothing without one. Check it in the hub, not in the handler.
- `defer sub.Close()` on the line after `Subscribe`.

## Shutdown

`Shutdown` waits for open requests and does not cancel their contexts, so one open tab holds up every deploy for
the full limit. End the streams when shutdown begins:

```go
	ending, end := context.WithCancel(context.Background())
	s := &server{ending: ending}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /v1/feeds/{name}/events", s.handleEvents)
	srv := &http.Server{Addr: addr, Handler: mux}
	srv.RegisterOnShutdown(end)
```

```go
	select {
	case <-r.Context().Done():
	case <-s.ending.Done():
	}
```

No app does this yet, so neither cairn nor switchboard is an exemplar for it. The example is tested: without
`RegisterOnShutdown` the test fails with `context deadline exceeded`.

## The browser

- `EventSource` reconnects by itself and sends `Last-Event-ID`. It cannot set headers, so accept
  `?last_event_id=` for the first connection.
- With htmx: `hx-ext="sse" sse-connect="/events"`.
- A browser opens at most six HTTP/1.1 connections to a host, and each stream holds one. Serve HTTP/2 at the
  proxy.
