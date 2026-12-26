# Commands, settings, and logs in Rust

Code is from the tested `notes` service. The behavior matches cairn and harness.

## main

```rust
#[tokio::main]
async fn main() -> ExitCode {
    tracing_subscriber::fmt()
        .json()
        .with_writer(io::stderr)
        .with_env_filter(
            EnvFilter::try_from_default_env().unwrap_or_else(|_| EnvFilter::new("info")),
        )
        .init();
    notes::cli::run(notes::cli::Cli::parse()).await
}
```

Return an `ExitCode`. `std::process::exit` skips destructors, and `fn main() -> Result<…>` prints the `Debug`
form of the error and always exits 1.

## Commands

```rust
#[derive(Subcommand)]
enum Command {
    /// Run the server
    Serve(Flags),
    /// Print a feed's notes
    List {
        feed: String,
        /// Print JSON instead of text
        #[arg(long)]
        json: bool,
        #[command(flatten)]
        api: Api,
    },
```

- One binary holds the server and the client commands. Client commands speak only the public API, as cairn's
  do, and never open the database.
- Doc comments are the help text. Snapshot it, because it is an interface.
- `--json` on every command that prints data.

## Exit codes

Scripts compare them, so they are the same in every app and in both languages. The source is cairn's
`internal/cliexit/exit.go`:

| Code | Meaning | Code | Meaning |
|---|---|---|---|
| 0 | done | 6 | payload too large |
| 1 | internal, or not classified | 7 | rate limited |
| 2 | usage, or validation failed | 8 | network: nothing answered |
| 3 | not signed in | 9 | conflict |
| 4 | forbidden | 130 | interrupted |
| 5 | not found, or expired | | |

`Code::exit()` sits beside `Code::status()`, so the server and the CLI cannot drift. clap already exits 2 for
a bad flag.

## Output

Data goes to stdout. Errors, logs, and progress go to stderr.

```rust
    match result {
        Ok(()) => ExitCode::SUCCESS,
        // `notes list | head` closed the pipe. That is not a failure.
        Err(CliError::Io(error)) if error.kind() == io::ErrorKind::BrokenPipe => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("notes: {error}");
```

- Use `writeln!(out, …)?` on a locked stdout, then `out.flush()?`. `println!` panics when the pipe closes.
- Print each violation on its own line: field, then message.

## Talking to the API

```rust
    fn notes(self, feed: &str) -> Result<Url, ConfigError> {
        let mut url = pick(self.url, process_env, "NOTES_URL", None)?
            .ok_or(ConfigError::Missing("NOTES_URL"))?;
        // Not `format!`: a feed named `a/b?c` would ask for another route.
        if let Ok(mut path) = url.path_segments_mut() {
            path.pop_if_empty().extend(["v1", "feeds", feed, "notes"]);
        }
        Ok(url)
    }

    /// reqwest waits forever unless told not to.
    fn client() -> reqwest::Result<Client> {
        Client::builder().timeout(TIMEOUT).build()
    }
```

Decode a failed response as the error envelope, and fall back to the status when it is not one. A proxy in the
middle answers with its own page.

## Settings

The order is harness's ADR-0016: flag, then environment, then file, then default. An empty variable is not
set, because it is what `export NOTES_LISTEN=$TYPO` leaves behind (harness SPEC-0010). One function does it:

```rust
pub fn pick<T: FromStr<Err: Display>>(
    flag: Option<T>,
    env: impl Fn(&str) -> Option<String>,
    name: &'static str,
    file: Option<T>,
) -> Result<Option<T>, ConfigError> {
    if flag.is_some() {
        return Ok(flag);
    }
    match env(name).filter(|text| !text.is_empty()) {
        Some(text) => match text.parse() {
            Ok(value) => Ok(Some(value)),
            Err(error) => Err(ConfigError::Variable(name, error.to_string())),
        },
        None => Ok(file),
    }
}
```

and each setting is one line:

```rust
            listen: pick(flags.listen, &env, "NOTES_LISTEN", file.listen)?.unwrap_or(LISTEN),
```

- `env` is an argument, so the ladder is tested without touching the process. `std::env::set_var` is `unsafe`
  in edition 2024, and we forbid `unsafe`.
- Flags are `Option<T>` with no clap default. Write the variable and the default into the doc comment:
  `/// Address to listen on [env: NOTES_LISTEN] [default: 127.0.0.1:8080]`.
- The file's struct has `#[serde(default, deny_unknown_fields)]`. A misspelled key then stops the server and
  names the line, instead of doing nothing.
- Only single values get a flag and a variable. Tables of things stay in the file.
- Call it `<APP>_<SETTING>`, and list every one in the README.

## Secrets

```rust
pub fn secret(
    env: impl Fn(&str) -> Option<String>,
    name: &'static str,
) -> Result<SecretString, ConfigError> {
    env(name)
        .filter(|value| !value.is_empty())
        .map(Into::into)
        .ok_or(ConfigError::Missing(name))
}
```

`SecretString` prints as redacted in `Debug` and needs `expose_secret()` to read, which makes each use easy to
find. The connection string is a secret too: it holds a password.

## Logs

- `tracing::info!(listen = %addr, "serving")`: values are fields, the message is constant. `%` uses `Display`,
  `?` uses `Debug`.
- Log an error once, where it is handled. Return it everywhere else.
- `RUST_LOG=notes=debug,info` raises one crate.
