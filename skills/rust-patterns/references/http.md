# HTTP in Rust

Routes, limits, errors, pages, and MCP. The accept loop and event streams are in `references/serving.md`.
Code is from one tested service, `notes`, unless it says otherwise.

## Router

```rust
pub fn router(app: App) -> Router {
    Router::new()
        .route("/v1/feeds/{name}/notes", get(list).post(add))
        .route("/v1/feeds/{name}/events", get(feed::events))
        .nest_service("/mcp", mcp::service(&app))
        .route("/healthz", get(|| async { "ok" }))
        .fallback(async || Error::NoRoute)
        .layer(DefaultBodyLimit::max(BODY_LIMIT))
        .layer(TimeoutLayer::with_status_code(
            StatusCode::SERVICE_UNAVAILABLE,
            REQUEST_TIMEOUT,
        ))
        .layer(CatchPanicLayer::new())
        .layer(TraceLayer::new_for_http())
        .with_state(app)
}
```

- `router(app)` is public and takes everything it needs. Tests call it without a socket.
- **The last layer added runs first.** Tracing goes last so it also sees timeouts and panics.
- `TimeoutLayer` limits the time to a response, not the time to send it. A handler that hangs gets 503, and
  an event stream is not cut: 6 of 6 events arrived through a 500 ms limit.
- `CatchPanicLayer` is the `middleware.Recoverer` of axum. Without it a panic drops the connection.
- `.fallback` keeps a missing route in the same error shape as everything else.
- Go keeps `MaxBytesReader` at the edge for the same reason `DefaultBodyLimit` is here.

State is one cloneable struct. Everything in it is already a handle, so it needs no `Arc`:

```rust
#[derive(Clone)]
pub struct App {
    pub pool: PgPool,
    /// Sent after every commit that adds a note.
    pub changed: watch::Sender<()>,
    pub stop: CancellationToken,
    /// The name clients use for this server, without a port.
    pub public_host: String,
}
```

## Handlers

```rust
async fn add(
    State(app): State<App>,
    Path(name): Path<String>,
    Json(new): Json<NewNote>,
) -> Result<(StatusCode, Json<Note>), Error> {
    let note = add_note(&app, &name, &new.body).await?;
    Ok((StatusCode::CREATED, Json(note)))
}
```

`add_note` is a plain function that owns the transaction. The MCP tool calls it too.

## Errors

The shape is cairn's (https://github.com/stump-wtf/cairn/blob/main/internal/httpapi/errors.go), so one client
library reads both stacks:

```json
{"error": {"code": "validation_failed", "message": "the request was invalid",
           "violations": [{"field": "body", "reason": "empty", "message": "body must not be empty"}]}}
```

`Code` is the public contract: a fieldless enum with `status()`, `exit()`, and `message()`. Each is a `match`
with no `_` arm, so a new code does not compile until someone decides all three. `Error` is the internal
side:

```rust
#[derive(Debug, thiserror::Error)]
pub enum Error {
    #[error("feed {0:?} not found")]
    NoFeed(String),
    #[error("invalid request: {0:?}")]
    Invalid(Vec<Violation>),
    /// A body axum refused: not JSON, the wrong shape, or too large.
    #[error("body refused: {0}")]
    Body(#[from] JsonRejection),
    #[error("no such route")]
    NoRoute,
    #[error("database: {0}")]
    Db(#[from] sqlx::Error),
}
```

- `IntoResponse for Error` logs `self` and sends `code.message()`. The `Display` text never leaves the
  process. A test closes the pool, calls the route, and compares the whole body.
- Internal errors log at `error`. Refused requests log at `info`: they are the caller's problem.
- An unknown id, an expired one, and one the caller may not see all answer `not_found`, as in Go.

axum's own `Json` answers a bad body with plain text and a status of its choosing. Wrap it once, and import
the wrapper everywhere instead of `axum::Json`:

```rust
#[derive(FromRequest)]
#[from_request(via(axum::Json), rejection(Error))]
pub struct Json<T>(pub T);

impl<T: Serialize> IntoResponse for Json<T> {
    fn into_response(self) -> Response {
        axum::Json(self.0).into_response()
    }
}
```

## Pages

Server-rendered Askama templates with htmx, both from the binary. From the service template:

```rust
#[derive(Template)]
#[template(path = "snapshot.html")]
struct Snapshot<'a> {
    messages: &'a [Message],
}
```

- Askama escapes by default and checks the template against the struct at compile time.
- Vendor htmx and serve it with `include_bytes!`. No CDN, no bundler. daisyUI is optional.
- **CSRF:** `tower_http::csrf::CsrfLayer` checks `Sec-Fetch-Site` and `Origin`, as Go's
  `http.CrossOriginProtection` does. No token in forms. A proxy that rewrites `Host` or drops `Origin` weakens it.
- **CSP:** `default-src 'none'` and only `'self'` for scripts, styles, and connections. Turn off htmx's eval
  with `<meta name="htmx-config" content='{"allowEval":false,"includeIndicatorStyles":false}'>`.
- `Event::data` panics on a carriage return, and a textarea posts CRLF. Use `.data(html.replace('\r', ""))`.

## MCP

A tool is a second door to the same function:

```rust
#[tool_router]
impl Tools {
    #[tool(description = "Add a note to a feed")]
    async fn add_note(
        &self,
        Parameters(new): Parameters<AddNote>,
    ) -> Result<Json<Added>, ErrorData> {
        let note = http::add_note(&self.app, &new.feed, &new.body).await?;
        Ok(Json(Added { seq: note.seq }))
    }
}
```

`Json` here is `rmcp::handler::server::wrapper::Json`, and `AddNote` derives `schemars::JsonSchema`, so its doc
comments become the tool's schema. The service needs two settings:

```rust
    let config = StreamableHttpServerConfig::default()
        // The default allows only loopback names, so a proxied request gets 403.
        .with_allowed_hosts([app.public_host.clone()])
        .with_cancellation_token(app.stop.clone());
```

`impl From<Error> for ErrorData` sends `code.message()` with the code as `data`, and logs the rest, exactly
like the HTTP side. A client that sends the wrong arguments gets a tool result with `isError`, not a protocol
error; rmcp does that itself.
