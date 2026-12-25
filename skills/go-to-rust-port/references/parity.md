# Parity: proving the two builds behave the same

A port is a rewrite with a specification: whatever the Go build does today. Unit tests do not carry that
over, because they get ported by the same hands as the code. A suite that talks to both builds from the
outside does.

## Contents

- What to compare
- The script
- Differences to expect
- Writes and the database
- Streams
- Deciding what to do with a difference

## What to compare

| Surface | Compare | Easy to miss |
|---|---|---|
| Status | the exact code | 415 against 422 is the same class and a different contract |
| Headers | every header except a short ignore list | security headers on *error* responses |
| Body | bytes, or parsed JSON with sorted keys | a missing field against `null`; number formatting |
| Errors | malformed, oversized, unauthenticated, wrong method, unknown path | frameworks answer these before your handler runs |
| Streams | event names, ids, order, reconnect | what a client gets after `Last-Event-ID` |
| Database | the rows left behind | timestamps' precision and time zone |
| CLI | stdout, stderr, exit code | output when it is not a terminal |
| Settings | names, defaults, precedence | an empty variable against an unset one |

Build the request list from the router, not from memory, so no route is skipped:

```sh
# operator Mac, in the app's checkout: adjust the pattern to its router
git grep -nE '"(GET|POST|PUT|PATCH|DELETE) /|\.(Get|Post|Put|Patch|Delete)\("/' origin/main -- '*.go' ':!*_test.go'
```

Every route needs one case that succeeds and one that fails. Take real inputs from fixtures, never from
production bodies, which may hold secrets.

## The script

Sends each request to both builds and prints what a client would see differ. Extend the last block.

```bash
#!/bin/bash
# usage: parity.sh http://127.0.0.1:18081 http://127.0.0.1:18082
GO=$1 RUST=$2; t=$(mktemp -d); bad=0
ask() { base=$1; shift; path=$1; shift
  : > "$t/head"; : > "$t/body"
  curl -s -m 3 -o "$t/body" -D "$t/head" "$@" "$base$path"
  tr -d '\r' < "$t/head" | awk 'NR==1{print "status " $2; next} NF{sub(/^[^:]*/, tolower(substr($0, 1, index($0, ":") - 1))); print}' \
    | grep -vE '^(date|content-length|transfer-encoding|connection|vary):' | sort
  sed -E 's/^id: [0-9]+/id: N/' "$t/body"; }
same() { name=$1; shift; ask "$GO" "$@" > "$t/go"; ask "$RUST" "$@" > "$t/rust"
  if ! grep -q '^status ' "$t/go"; then echo "DEAD  $name: no answer from $GO"; bad=1
  elif diff "$t/go" "$t/rust" > "$t/d"; then echo "same  $name"
  else echo "DIFF  $name"; head -12 "$t/d"; bad=1; fi; }

form=(-H 'content-type: application/x-www-form-urlencoded')
same index /
same not-found /nope
same wrong-method /messages
same post /messages "${form[@]}" -d 'text=<b>hi</b> "q" it'"'"'s'
same post-no-type /messages -H 'content-type:' -d 'text=x'
same post-too-big /messages "${form[@]}" --data-binary "text=$(head -c 70000 /dev/zero | tr '\0' a)"
same cross-site /messages "${form[@]}" -H 'sec-fetch-site: cross-site' -d 'text=x'
same stream /events -m 1
exit $bad
```

- **Run it Go against Go first.** Anything that differs there is noise: add it to the ignore list or the
  `sed` line, and nothing else.
- **`DEAD` matters.** Two builds that are both down give two empty answers, which are identical.
- Once it is green, make it a `make parity` target and run it in CI against both images.

## Differences to expect

Seen on 2026-12-25 between a net/http service and the same service on axum. None was a decision anyone made:

| Request | Go | Rust |
|---|---|---|
| POST without a content type | 422, the handler saw an empty form | 415, the extractor refused |
| POST over the body limit | 400 | 413 |
| Refused cross-site POST | no security headers | security headers |
| Unknown path, wrong method | a text body | an empty body |
| `<` in rendered HTML | `&lt;` | `&#60;` |

In general, expect more where Rust is stricter than Go:

- `encoding/json` matches field names without regard to case and ignores unknown ones. serde is
  case-sensitive.
- Go marshals a nil slice as `null` and an empty one as `[]`. A Rust `Vec` is always `[]`.
- Go strings may hold invalid UTF-8. Rust strings cannot, so the port has to choose what to do.
- Go integers wrap on overflow. Rust panics in debug builds and wraps in release builds unless told
  otherwise. Decide each one in the core, where it can be proved.

## Writes and the database

Give each build its own clone of the same snapshot, replay the same writes in the same order, then compare
the tables:

```sh
# operator Mac, against two local clones, never the live database
for db in port_go port_rust; do
  psql "$db" -XAtc "select id, state, attempts from todos order by id" > "$db.txt"
done
diff port_go.txt port_rust.txt
```

Name the columns. Generated ids and timestamps differ by design, so compare whether they are set, not their
values. Then swap: start each build on the clone the *other* one wrote. That is the rollback test, and it is
the one that finds a row Rust can write and Go cannot read.

## Streams

A stream has no end, so cap the request time and compare what arrived. Cover four cases: a fresh client, a
reconnect with a recent `Last-Event-ID`, one with an id older than the build still holds, and one with an id
from the future. Then restart the server and reconnect. An id that means one thing in Go and another in
Rust loses events at cutover, when every client reconnects at once.

## Deciding what to do with a difference

1. **A client can notice:** the Rust build changes to match.
2. **The Go build is wrong:** fix it in Go, release that, and re-run. The port does not carry fixes.
3. **Nobody can notice,** such as `&#60;` against `&lt;`: normalize it in the script, with a comment.

Write every case of 3 in `docs/port.md`. A silent ignore list is how a real difference gets waved through.
