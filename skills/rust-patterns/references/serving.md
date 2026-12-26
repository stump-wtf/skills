# Serving and event streams in Rust

## The accept loop

`axum::serve` is fine for tests and demos. hyper has a 30 s header timeout, but it needs a timer and
`axum::serve` sets none, so a client that sends half a request keeps a task and a socket for good. The Go
services set `ReadHeaderTimeout` to 10 s for this reason. Serve through hyper-util instead. This is the whole loop, from the tested `notes` service:

```rust
pub async fn serve(
    listener: TcpListener,
    app: App,
    limits: Limits,
    signal: impl Future<Output = ()>,
) -> io::Result<()> {
    let stop = app.stop.clone();
    let service = TowerToHyperService::new(router(app));
    let mut http = http1::Builder::new();
    http.timer(TokioTimer::new())
        .header_read_timeout(limits.header);
    let open = GracefulShutdown::new();
    let mut signal = pin!(signal);
    loop {
        let stream = tokio::select! {
            () = &mut signal => break,
            accepted = listener.accept() => match accepted {
                Ok((stream, _)) => stream,
                Err(error) => {
                    // Usually out of file descriptors. Let some close.
                    tracing::warn!(%error, "accept failed");
                    time::sleep(Duration::from_millis(100)).await;
                    continue;
                }
            },
        };
        let connection = http.serve_connection(TokioIo::new(stream), service.clone());
        let connection = open.watch(connection);
        tokio::spawn(async move {
            if let Err(error) = connection.await {
                tracing::debug!(%error, "connection ended");
            }
        });
    }
    drop(listener);
    // Event streams never end by themselves.
    stop.cancel();
    if time::timeout(limits.drain, open.shutdown()).await.is_err() {
        tracing::warn!("requests still open at the drain deadline");
    }
    Ok(())
}
```

- `limits.header` is 10 s and also bounds an idle keep-alive connection. `limits.drain` is 8 s, because
  Docker kills a container 10 s after asking it to stop. burrow's `cmd/burrow/main.go` has the same numbers.
- `limits` and `signal` are arguments, so tests use 300 ms and a channel.
- HTTP/1.1 only. The proxy in front speaks HTTP/2 to browsers, which is also what lifts the browser's limit
  of six event streams per site.
- `signal` waits for SIGINT or SIGTERM. A CLI command installs no handler: Ctrl-C then ends it with status
  130, which is the exit code we document.

## Streams: rows in a database

Use this when events are rows, which is most of the time. The channel carries no data. It only says "look
again", so there is no buffer to overflow and nothing to de-duplicate:

```rust
    async fn next(&mut self) -> Option<Note> {
        loop {
            if let Some(note) = self.page.pop_front() {
                self.cursor = note.seq;
                return Some(note);
            }
            // Mark the channel read before the query: a note added during the
            // query then wakes the wait below.
            self.changed.borrow_and_update();
            match store::after(&self.pool, self.feed, self.cursor, PAGE).await {
                Ok(notes) => self.page = notes.into(),
                Err(error) => {
                    tracing::error!(%error, feed = self.feed, "feed query failed");
                    return None;
                }
            }
            if self.page.is_empty()
                && let Ok(Err(_)) = timeout(POLL, self.changed.changed()).await
            {
                return None; // the server is gone
            }
        }
    }
```

`changed` is a `tokio::sync::watch::Receiver<()>`. The writer calls `app.changed.send_replace(())` after the
commit. `POLL` is 5 s, so a row written by another process still arrives.

The struct becomes a stream, and the token ends it:

```rust
    stream::unfold(follower, |mut follower| async move {
        let note = follower.next().await?;
        Some((note, follower))
    })
    // An event stream never finishes by itself, and shutdown waits for it.
    .take_until(app.stop.clone().cancelled_owned())
```

The handler:

```rust
    // Resolve the feed first, so a failure is a normal JSON error.
    let feed = store::feed_id(&app.pool, &name).await?;
    let cursor = headers
        .get("last-event-id")
        .and_then(|id| id.to_str().ok())
        .and_then(|id| id.parse().ok())
        .unwrap_or(0);
    let events = follow(&app, feed, cursor).map(|note| Ok::<_, Infallible>(event(&note)));
    Ok(Sse::new(events).keep_alive(KeepAlive::new().interval(HEARTBEAT)))
```

- The `id:` is the row's sequence number, and rows must become visible in that order. An identity column does
  not promise it. See `references/storage.md`.
- `HEARTBEAT` is 15 s and `retry:` is 2 s.
- axum sets `Content-Type` and `Cache-Control`. Add `X-Accel-Buffering: no` if nginx is in front.

## Streams: events only in memory

Use this for output that is never stored, such as terminal bytes or model tokens. It follows cairn's
`internal/httpapi/stream.go`: subscribe, replay, tail, skip duplicates, and end the stream when the client
falls behind.

- One `Mutex` holds a bounded tail and a `tokio::sync::broadcast::Sender`. Take the tail and subscribe under
  the same lock, or a message can fall between them.
- Every choice is a call into the proved core: `resume(oldest, next, last_seen)` picks snapshot, replay, or
  nothing, and `cursor.offer(seq)` answers deliver, duplicate, or gap.
- `RecvError::Lagged` ends the stream. The browser reconnects with `Last-Event-ID` and `resume` decides again.
  Never skip ahead silently.
- The first sequence number must be higher than any the last process used, or a client that reconnects after a
  restart resumes at the wrong place. Microseconds since 1970 work.
- Closing the hub drops the sender, which ends every stream. Do it when the stop signal arrives.

## Work outside a request

- A handler is a future that axum drops when the client hangs up. In the test, code after an `.await` never
  ran. Put work that must finish in `tokio::spawn`, or commit it to a table that a worker reads.
- Give each background task the token: `select!` on `stop.cancelled()` and the work.
- Bound the fan-out with a `Semaphore`, not with hope.
- Never hold a `std::sync::Mutex` guard across an `.await`. Clippy's `await_holding_lock` catches it.
- `spawn_blocking` for work that blocks for more than a millisecond, such as hashing or a large file.
