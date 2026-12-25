# Telemetry for a Go to Rust comparison

One dashboard can compare two builds only if they export the same names, labels, and buckets, and only if
something scrapes both. Set this up on the Go build first: its history is the baseline.

## The contract

| Metric | Type | Labels |
|---|---|---|
| `<app>_http_requests_total` | counter | `route`, `method`, `status_class` (`2xx`) |
| `<app>_http_request_duration_seconds` | histogram | `route` |
| `process_cpu_seconds_total`, `process_resident_memory_bytes`, `process_open_fds`, `process_start_time_seconds` | standard | none |

- **An app that already has names keeps them.** The Rust build copies the Go build, label for label. cairn,
  for example, says `route_class` where this table says `route` (`internal/metrics/metrics.go`).
- **`route` is the matched pattern, never the path.** A path puts ids into labels and the series explode.
- **Buckets start at 100 µs:** `0.0001, 0.00025, 0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25,
  0.5, 1, 2.5, 5, 10`. Changing buckets on the Go build restarts its baseline, so do it on day one.
- **Leave streams out of the histogram** in both builds: skip responses whose content type is
  `text/event-stream`. Count them in the request counter. Middleware that wraps the handler, as in cairn's
  `instrumentRoutes`, otherwise records how long the client stayed connected.
- **Serve `/metrics` on its own port,** off unless a setting turns it on, so the proxy never publishes it.
- `go_*` metrics have no Rust twin. Never put them in a threshold.

### Go

`prometheus/client_golang` with `collectors.NewGoCollector()` and `collectors.NewProcessCollector()` on the
app's own registry. An app on a custom registry has no `process_*` metrics until they are registered.

### Rust

`metrics`, `metrics-exporter-prometheus` without default features, and `metrics-process`. **All three must
resolve to one version of `metrics`.** On 2026-12-25 the newest releases did not: `metrics-process` 2.4.3
used 0.24 and `metrics-exporter-prometheus` 0.19 used 0.25. It compiles, and every `process_*` metric is
silently missing. The set that agreed was `metrics` 0.24, exporter 0.18, process 2.4.

```sh
# operator Mac, in the Rust workspace: must print one version
cargo tree -e normal | grep -oE '\bmetrics v[0-9.]+' | sort -u
```

Keep a test that scrapes the app and asserts that `process_resident_memory_bytes` and
`process_cpu_seconds_total` are there. Call the exporter's `run_upkeep` on a timer, or samples pile up in
memory between scrapes and the port looks like it leaks.

## Getting both builds scraped

Metrics reach VictoriaMetrics through Grafana Alloy on the app's own host. Before planning anything, check
that the host has Alloy at all; on 2026-12-25 one site's inventory did not mention it:

```sh
# operator Mac, in the stumpcloud/ansible checkout
git grep -c alloy origin/main -- '*.yaml' ':!playbooks' ':!tests'
```

Add one job per build to `alloy_scrape_targets` on that host, named `<app>-go` and `<app>-rust`. The dashboard
finds apps by that suffix. The address is the container's name on the shared proxy network, never
`127.0.0.1`, which inside Alloy means Alloy itself.

```yaml
alloy_scrape_targets:
  - job: myapp-go
    host: "{{ inventory_hostname }}"
    targets: ["myapp:9090"]
  - job: myapp-rust
    host: "{{ inventory_hostname }}"
    targets: ["myapp-rust:9090"]
```

- **Two jobs, not one job with two targets.** The template rewrites `instance` to the host and tells targets
  apart only by port, so two containers on the same port become one series and overwrite each other.
- **The template sends no credential.** An app whose `/metrics` needs a token cannot be scraped this way.
  Serve metrics on an internal port instead of adding a token to the scrape.
- Prove it landed: `up{job=~"myapp-(go|rust)"}` returns two series, both 1.

## The queries

Replace `APP`, and use one window for both builds. `$J` stands for `job="APP-go"` or `job="APP-rust"`.

| Question | Query |
|---|---|
| Requests served | `sum(increase({__name__=~".+_http_requests_total",$J}[24h]))` |
| CPU per request | `sum(increase(process_cpu_seconds_total{$J}[24h]))` divided by the line above |
| Peak memory | `max(max_over_time(process_resident_memory_bytes{$J}[7d]))` |
| p99 per route | `histogram_quantile(0.99, sum by (le, route) (rate({__name__=~".+_http_request_duration_seconds_bucket",$J}[24h])))` |
| 5xx share | `sum(increase({__name__=~".+_http_requests_total",status_class="5xx",$J}[24h]))` divided by requests |
| Restarts | `sum(changes(process_start_time_seconds{$J}[7d]))` |

```sh
# the host running VictoriaMetrics, over SSH
curl -s http://localhost:8428/api/v1/query --data-urlencode 'query=up{job=~"myapp-(go|rust)"}'
```

## Reading them

- **An empty result is not zero.** A ratio with one missing side returns nothing, and a 5xx share returns
  nothing when there were no errors. Check `up` before believing either.
- **CPU:** the Rust counter is a whole number of seconds, so it can be off by one per window. At 100 CPU
  seconds that is 1%. A quiet app may need the 7-day window, or the container counter in
  `references/side-by-side.md`.
- **Memory:** compare peaks over days, not a moment. Go returns memory late, so a sample just after load
  flatters Rust. Give both containers the same limit; if `GOMEMLIMIT` is set, write it in the report.
- **Latency:** a p99 inside the lowest bucket is a guess. Say *under 100 µs*, not a number.
- **Client view:** these timings stop at the handler. Confirm the final claim from the client side, with the
  same load against both. On 2026-12-25 a test pair had handler p99s of 0.24 ms (Go) and 0.10 ms (Rust), and
  from the client two runs of the Rust build differed by more than the two builds did. That is no gain.
- **The gain has to matter.** 0.14 ms off a p99 is real and invisible to anyone on a network.
