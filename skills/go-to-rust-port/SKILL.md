---
name: go-to-rust-port
description: >-
  Port an existing Go service or CLI to Rust and prove the port was worth it. Use whenever someone
  says port this to Rust, rewrite this Go app in Rust, should we move X to Rust, run the Go and
  Rust versions side by side, is the Rust build faster, compare the two in Grafana, or cut over to
  the Rust version. Load it before writing any Rust for an app that already exists in Go, because
  the baseline has to be collected from the Go build first. Covers the go or no-go with thresholds
  agreed in advance, a parity suite that runs against both builds, keeping both in one repo, which
  apps are unsafe to run twice, shadow and canary runs, the metric names both must share, reading
  the comparison without fooling yourself, cutover, and rollback. Not for new Rust services.
license: MIT
metadata:
  family: "coding"
---

# Porting a Go app to Rust

**A port ships when it beats numbers written down before the Rust existed. Otherwise the Go stays,
and that is a normal result.** Most ports that fail do so quietly: nobody measured the Go build, so
nobody can say what the rewrite bought.

Work in this order. Each step has an exit test; do not start the next one without it.

| Step | Exit test |
|---|---|
| 1. Decide | Thresholds and a stop date are merged in the app's repo |
| 2. Baseline the Go build | Seven days of its metrics are saved in the repo |
| 3. Pin the behavior | The parity suite is green, Go against Go |
| 4. Build the Rust beside it | Parity is green, Go against Rust; both gate sets pass |
| 5. Run both | The window has enough requests to judge (step 6) |
| 6. Decide again | Every threshold is met or missed, in writing |
| 7. Cut over, or delete the Rust | One build is left in the repo |

## 1. Decide whether to port at all

Look for libraries that have no equal in Rust. If one of them *is* the product, stop here.

```sh
# operator Mac, in the app's checkout
git grep -hoE 'charm\.land/[a-z]+|charmbracelet/[a-z]+|wailsapp/wails|go-proton-api' origin/main -- go.mod | sort -u
```

Then write `docs/port.md`: the reason, each expected gain with its metric, the threshold that counts as
success, what stops the port, and a date. A worked example:

| Expected gain | Measure | Ship if | Stop if |
|---|---|---|---|
| Memory | peak resident memory, 7 days | Rust ≤ 50% of Go | > 80% |
| CPU | CPU seconds per request | Rust ≤ 70% of Go | > 100% |
| Latency | p99 per route | no route worse by > 10% | any route worse by > 25% |
| Correctness | past bugs the core now rules out | each one named, with its proof | none can be named |

- **Latency is a weak reason.** When a request spends its time in Postgres or upstream, a faster
  handler does not show. Measure how much of the p99 is spent waiting before promising a gain.
- **Correctness is the strongest reason,** and it needs a pure decision core. Name the past bugs.
- **Fix Go bugs in Go.** A port that also changes behavior cannot be compared with anything.

## 2. Baseline the Go build

Instrument the Go app **first**, with the names in `references/telemetry.md`, and get it scraped. Check
that the store has it; an app that exports metrics is not an app that is scraped:

```sh
# the host running VictoriaMetrics, over SSH
curl -s http://localhost:8428/api/v1/label/job/values
```

Collect at least seven days, so a weekend is in it. Save the results in `docs/port.md`: the store
drops old data (30 days on 2026-12-25; `git grep retentionPeriod` in `stumpcloud/ansible`).

## 3. Pin the behavior

Write the parity suite from the outside: same request to two base URLs, compare everything a client can
see. Run it Go against Go first. Whatever differs there is noise to normalize, such as dates and ids.
Method, script, and the differences to expect are in `references/parity.md`.

## 4. Build the Rust beside the Go

- **Same repo.** The port shares issues, fixtures, and the parity suite. Two images, two tags.
- **Both gate sets run on every PR.** Under the CI contract a skipped gate counts as failed, so never
  path-filter one stack out.
- **Go owns the schema until cutover.** The Rust build runs no migrations, and a migration that lands
  mid-port has to work for both.
- **Extract the decisions first.** Put them in a pure crate with no I/O, port their Go tests, then prove
  them. The shell calls the core and is tested.
- **A Go change during the port lands in both builds**, with a parity case, or the port is chasing a
  moving target. If that costs too much, freeze features and say so in `docs/port.md`.

## 5. Run both

First find out what running two copies would break. The commands and what each hit means are in
`references/side-by-side.md`. Then pick the strongest mode that is safe:

| Mode | How | Safe when |
|---|---|---|
| Lab | Both on one host, own databases, generated load | Always. Do this first. |
| Shadow | Rust gets a copy of real reads and its own database clone; its answers are dropped | Always for reads. Never send it writes that reach a third party. |
| Canary | A share of real clients goes to Rust, both on the live database | No in-process fan-out, no queue, and every timer is safe to run twice |
| Swap | Rust replaces Go for a week, compared with the same week before | Whenever canary is not; needs a tested rollback |

**Never let two builds drain one queue, and never write everything twice.** Both corrupt the live data
that the comparison is meant to protect.

## 6. Read the result

Open the dashboard with uid `go-rust-port`, *Go and Rust, side by side*, and pick the app. If it is not in
`stumpcloud/ansible` yet, adding it is its own PR, before the port. Queries are in
`references/telemetry.md`.

Do not judge until all of these hold:

- Both builds ran at the same time, on the same host class, with the same limits.
- Each build served at least 1,000 requests per route you judge. Below that, fewer than ten sit above p99.
- Each build used at least 100 CPU seconds in the window.
- Neither restarted during it.
- Error shares match. A build that fails fast looks quick.

Compare **per request, never totals**, and **per route, never only overall**: a different traffic mix moves
the overall p99 without either build changing.

Write every threshold's result into `docs/port.md`, including the ones it missed.

## 7. Cut over, or stop

**Cut over:** deploy the Rust image under the app's own name, keep the Go image tag for two weeks, and
rehearse going back before you need to. Then delete the Go code, its gates, and the `-go` and `-rust`
scrape jobs in one PR.

**Stop:** delete the Rust and keep `docs/port.md` with the numbers, so the next person does not retry it
blind. Keep the parity suite and the new Go metrics; they paid for themselves.

A repo left with both builds after the stop date is the worst outcome: every change costs double.

## Traps, each one seen

| Trap | What it looks like | Do |
|---|---|---|
| Buckets start too high | With a lowest bucket of 5 ms, a Go and a Rust build both reported p99 = 4.95 ms. The real values were 0.24 and 0.10 ms. | Start buckets at 100 µs, in both builds |
| Rust CPU counter is whole seconds | Two identical 9-second runs read 55 and 110 µs per request | Long windows, or the container counter |
| Two versions of the `metrics` crate | `process_*` is missing from `/metrics`, with no error | Assert the names in a test |
| Streams in the latency histogram | Go middleware times a stream until it closes, Rust until its headers | Leave streams out of both |
| Same status class, different code | 422 against 415, and 400 against 413: both are 4xx on a dashboard | Parity compares exact codes |
| One build always runs second | It gets the warm cache | Alternate: Go, Rust, Rust, Go |

All six were measured on 2026-12-25 with a small service built both ways.

## References

Resolve these against this skill's own directory.

- `references/parity.md` — what to compare, a script that does it, and differences to expect.
- `references/side-by-side.md` — finding what breaks with two copies, the four modes, fair load, and CPU
  and memory read from the host.
- `references/telemetry.md` — the metric contract, wiring the scrape, the queries, and reading them.
