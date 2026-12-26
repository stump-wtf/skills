# Commands, settings, and logs in Go

Cobra for commands. The exemplars are
[cairn](https://github.com/stump-wtf/cairn/blob/main/cmd/cairn/main.go) for the commands and
[harness](https://github.com/stump-wtf/harness/blob/main/internal/settings/settings.go) for the settings.

## main

`main` owns the process and nothing else:

```go
func main() {
	os.Exit(run(os.Args[1:]))
}

func run(args []string) int {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	streams := clicmd.IOStreams{In: os.Stdin, Out: os.Stdout, ErrOut: os.Stderr}
	root := clicmd.NewRootCmd(streams, "")
	root.SetArgs(args)
```

- `os.Exit` appears once. It skips deferred calls, so nothing below `main` may use it.
- Commands take their streams as arguments and never touch `os.Stdout`. That is what makes them testable.
- `NewRootCmd` builds a new tree on each call. No package-level commands, no `init`.

## Commands

- `SilenceUsage: true` and `SilenceErrors: true`, or Cobra prints the whole usage text for a network error.
- A bad flag is a usage error, so give it the usage exit code:

```go
	root.SetFlagErrorFunc(func(c *cobra.Command, err error) error {
		return usageErrorf("%v", err)
	})
```

- One binary, `cairn serve` and `cairn add`, unless the client must stay small. A client command speaks only the
  public API and holds no rules of its own.
- `--json` on every command that prints data.

## Exit codes

From [exit.go](https://github.com/stump-wtf/cairn/blob/main/internal/cliexit/exit.go). They are an interface:
never renumber them. The Rust apps use the same table.

| Code | Meaning | Code | Meaning |
|---|---|---|---|
| 0 | done | 6 | payload too large |
| 1 | internal, or not classified | 7 | rate limited |
| 2 | usage, or validation failed | 8 | network: nothing answered |
| 3 | not signed in | 9 | conflict |
| 4 | forbidden | 130 | interrupted |
| 5 | not found, or expired | | |

`ForError(err)` maps an error to a code with `errors.Is` and `errors.As`, in one place.

## Output

- **stdout is the answer, stderr is everything else**: errors, progress, logs. `cairn add x | pbcopy` must copy
  only the link.
- Errors read `cairn: not_found: no artifact 9qz1a`: app, code, message. With `--json` the same thing is an
  object on stderr.
- Color only when the stream is a terminal, and never with `NO_COLOR`.

## Settings

Flag, then environment, then file, then default. **An empty variable is unset**: it is nearly always
`export APP_SOCKET=$TYPO`.

One table lists every setting, and a loop does the rest:

```go
	{Name: "socket", Env: "HARNESS_SOCKET", FileKey: "daemon.socket", Kind: KindString, Desc: "daemon socket path"},
```

```go
	// 2. The environment, treating empty as absent.
	if raw, present := os.LookupEnv(s.Env); present && raw != "" {
```

- **A flag wins because it was typed** (`f.Changed`), not because its value differs from the default. Otherwise
  `--json=false` does nothing.
- A bad value stops startup and names its origin: `HARNESS_SCROLLBACK: invalid value "lots": expected an integer`.
- The result records which source won, so a `doctor` command can answer "why is it using that?".
- Only single values get a flag and a variable. Tables of things stay in the file.
- A service with ten variables and no file needs only `FromEnv() (Config, error)`, as in burrow.

**Refuse unknown keys in a file.** `toml.Decode` ignores them, so a misspelled key silently does nothing:

```go
	if undecoded := md.Undecoded(); len(undecoded) > 0 {
```

## Secrets

- From the environment or a file the environment names. Never a flag: flags show in `ps`.
- `strings.TrimSpace` it. A trailing newline from a secret file breaks headers.
- Give a type that holds one a `String` and a `LogValue` method that print `[redacted]`.

## Logs

- `log/slog`: JSON to stderr for a service, text for a CLI.
- The message is constant and the values are attributes: `slog.Info("cairn serve listening", "addr", addr)`.
- Pass `*slog.Logger` in. Tests pass `slog.New(slog.DiscardHandler)`.
- Log an error once, where it is handled. Return it everywhere else.
