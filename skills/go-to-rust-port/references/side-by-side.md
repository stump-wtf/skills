# Running both builds at once

Two builds of one app are two instances. An app that was only ever deployed once may have never met a second
one, so find out before the port does.

## Find what breaks with two copies

```sh
# operator Mac, in the app's checkout
git grep -nE 'time\.(NewTicker|Tick)\(' origin/main -- '*.go' ':!vendor/*' ':!*_test.go'
git grep -nE 'pg_notify|LISTEN [a-z]|SKIP LOCKED' origin/main -- '*.go' '*.sql' ':!vendor/*' ':!*_test.go'
git grep -nE 'text/event-stream|chan [a-zA-Z*]+' origin/main -- '*.go' ':!vendor/*' ':!*_test.go'
git grep -nE 'os\.(Create|WriteFile|OpenFile)|sqlite' origin/main -- '*.go' go.mod ':!vendor/*' ':!*_test.go'
```

| Hit | Why it matters | Safe with two copies when |
|---|---|---|
| A ticker | The job runs twice | It is an idempotent cleanup. burrow's hourly purge of expired rows looks like one; a reminder or a retry is not. |
| `LISTEN` / `pg_notify` | Both builds wake for every event | The work behind it is claimed in the database |
| `SKIP LOCKED` | Both builds take from one queue | **Not during a port.** Rust would finish real work with unproven code. |
| In-process streams | A client on one build never sees an event published on the other | Never, unless a shared bus carries events |
| SQLite, local files | One writer | Never |
| Startup migrations | Both try to own the schema | The Rust build has none |

Caches and rate limits kept in memory count too: with two copies each allows its own quota.

Any hit you cannot call safe rules out canary. Use lab, shadow, then swap.

## Lab

Both builds on one machine, own database clones, same limits, generated load. It answers *is it worth going
on*, not *what will production save*.

- **Open loop, not closed.** A tool that waits for each answer before sending the next slows down with the
  server and hides the slow one. Send on a schedule.
- **Rate near production's peak,** and once more at the rate where the Go build starts to queue.
- **Include open streams** if the app has them. They dominate memory.
- **Alternate:** Go, Rust, Rust, Go. If the two runs of one build disagree by more than the gap between
  the builds, you have no result yet.
- **Release builds.** A debug Rust build is many times slower.

A generator that needs nothing installed but Go:

```go
// usage: go run load.go http://127.0.0.1:18081 2000 30 /
package main

import (
	"fmt"
	"io"
	"net/http"
	"os"
	"slices"
	"strconv"
	"sync"
	"time"
)

func main() {
	url := os.Args[1] + os.Args[4]
	rate, _ := strconv.Atoi(os.Args[2])
	secs, _ := strconv.Atoi(os.Args[3])
	client := &http.Client{Transport: &http.Transport{MaxIdleConnsPerHost: 512}}
	took, failed := make([]time.Duration, rate*secs), make([]bool, rate*secs)
	var wg sync.WaitGroup
	start := time.Now()
	for i := range took {
		due := start.Add(time.Duration(i) * time.Second / time.Duration(rate))
		time.Sleep(time.Until(due))
		wg.Add(1)
		go func() {
			defer wg.Done()
			res, err := client.Get(url)
			if err == nil {
				_, err = io.Copy(io.Discard, res.Body)
				res.Body.Close()
			}
			// Timed from when it was due, so time spent queueing counts.
			took[i], failed[i] = time.Since(due), err != nil || res.StatusCode >= 400
		}()
	}
	wg.Wait()
	slices.Sort(took)
	bad := 0
	for _, f := range failed {
		if f {
			bad++
		}
	}
	fmt.Println("p50", took[len(took)/2], "p99", took[len(took)*99/100], "failed", bad, "of", len(took))
}
```

## CPU and memory from the host

The kernel counts these for each container, in microseconds and bytes, the same way for both builds. Use
them for short runs, and to check the exported numbers once.

```sh
# the Linux host running the containers, over SSH; no root needed. APP is the process name.
p=$(pgrep -o -f APP); c=/sys/fs/cgroup$(cut -d: -f3 /proc/$p/cgroup)
grep usage_usec "$c/cpu.stat"; cat "$c/memory.peak"
```

Read `usage_usec` before and after a run and divide the difference by the requests sent. On a Mac, use
`ps -o time= -p PID`, which shows hundredths of a second; on Linux the same command rounds to seconds.

`memory.peak` includes page cache and never goes down, so restart the container before a run that uses it.

## Shadow

Replay real reads against the Rust build and drop its answers.

- Take only `GET` requests from the proxy's access log, and keep their timing. Drop credentials; use a test
  account on the clone.
- Give the Rust build a clone of the database, and no route to anything that sends mail, webhooks, or
  payments. Reads can have side effects: check for last-seen updates and lazy creation.
- Send the same replay to a Go copy on its own clone. Comparing shadow Rust with *live* Go is not fair: live
  Go also carries the writes.

## Canary

Only when the table above came out clean.

- Pin each client to one build, by cookie or by host name. Mixing them per request hides session bugs.
- Start with your own account, then 10%, then 50%. Hold each for a day.
- Give both containers the same CPU and memory limits, on the same host.
- Agree in advance what sends everyone back: any 5xx on a route that has none in Go, or a parity difference
  seen by a user. Going back must be one change that you have already rehearsed.

## Swap

For anything with a queue, live streams, or a single writer. Only one build runs at a time.

1. Rehearse the rollback on a clone: Rust writes, Go starts on the result and works.
2. Stop Go, start Rust, on the live database. Clients with open streams reconnect.
3. Run for one full week, and compare with the same week before, per request and per route.
4. Traffic will not match exactly. Compare only routes with at least 1,000 requests in both weeks, and say in
   the report that the weeks differ.

A swap is weaker evidence than a canary. Make up for it with a longer lab run at the same request mix.
