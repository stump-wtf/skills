# Proofs with Verus

Verus checks Rust functions against a specification with a solver, before the code runs. It is the only formal
tool here. It cannot see async, tokio, axum, SQL, or HTML, so it proves decisions, not services.

## What goes in the core

Prove a decision when being wrong is quiet: nothing crashes, and somebody loses data, money, or access.

| Prove | Test |
|---|---|
| What a client that reconnects is owed | that the bytes arrive |
| Which backend, queue, or person gets the work | the HTTP call |
| Budgets, retries left, lease arithmetic | the clock |
| Who may do what | the login flow |
| State machines: which step may follow which | storing the state |

Parsing and formatting are cheaper with proptest.

## Shape

```rust
#![no_std]
// Verus proves these cannot overflow or go out of bounds. Clippy cannot see that.
#![allow(clippy::arithmetic_side_effects, clippy::indexing_slicing)]
```

- `no_std` is the boundary. There is no clock, socket, or file to reach for, so the caller passes in what the
  decision needs.
- **A public function has no `requires`.** The caller is not verified, so nothing would check it. Take every
  input and return a value for the bad case.
- Fields are private, so the shell can change state only through proved functions.
- Dependencies are `vstd` and nothing else.

The specification says what the function promises, in terms a reviewer can check without the body:

```rust
pub fn resume(oldest: u64, next: u64, last_seen: Option<u64>) -> (r: Resume)
    ensures
        r is UpToDate <==> last_seen is Some && last_seen->0 + 1 == next,
        r is Replay <==> last_seen is Some && oldest <= last_seen->0 + 1 < next,
        r is Replay ==> r->from == last_seen->0 + 1,
{
```

Then a lemma says why anyone cares, over any sequence of calls:

```rust
pub proof fn lemma_no_gap_no_duplicate(next: int, offers: Seq<u64>)
    ensures
        forall|i: int|
            0 <= i < delivered(next, offers).len() ==> #[trigger] delivered(next, offers)[i] == next
                + i,
    decreases offers.len(),
{
```

And a second lemma rules out the empty answer. A cursor that never delivers anything also has no gaps and no
duplicates:

```rust
pub proof fn lemma_next_is_delivered(next: int, offers: Seq<u64>)
    requires
        offers.len() > 0,
        offers[0] == next,
        offers[0] < u64::MAX,
    ensures
        delivered(next, offers).len() > 0,
        delivered(next, offers)[0] == next,
```

**Always write that second one.** The most common weak proof is a safety property that doing nothing satisfies.

## Order of work

1. Write the property as a lemma, and name the bug it rules out.
2. Write the code.
3. Add a mutant: a patch that puts that bug into the code and into its spec function.
4. Raise the floor.

## Green is not proved

`cargo verus` exited 0 in each of these cases on 2026-12-25:

- the crate had no `[package.metadata.verus]` table with `verify = true`, so nothing was checked;
- a lemma was false and marked `external_body`, or its body was `assume(false)`.

`cargo verus verify` also checks `vstd` itself, so it refuses `--no-cheating`. Use
`cargo verus focus -p app-core -- --no-cheating`, which checks only the crate. CI runs three gates, all through
`cargo xtask`:

| Gate | Fails when |
|---|---|
| `make verify` | the core uses trusted code (`--no-cheating`), the run prints no result line or an error, or it proves fewer items than `verification/floor.txt` |
| `make mutants` | a patch in `verification/mutants/` still verifies, does not apply, or does not compile |
| `make boundary` | the core is not `no_std`, depends on a crate that is not listed, or a public function has a `requires` |

Read the result line, `verification results:: 14 verified, 0 errors`, and not the exit code.

## When a proof will not close

Say which obligation is stuck, and stop there. Never do these to get a green check:

- add `assume`, `admit`, `external_body`, or `assume_specification`;
- weaken or delete an `ensures`, or add a `requires`;
- lower the floor, delete a mutant, or raise `rlimit`;
- move code out of `verus!`.

Weakening a specification is a design change and gets reviewed as one. Reviewers read the diff of every `ensures`
first, then the code.

What usually helps: an `assert` of the middle step, an explicit `#[trigger]`, a smaller lemma, `decreases` on the
sequence length, and `assert forall|i| … implies … by { … }`.

## Versions

- Verus, `vstd`, and the Rust toolchain are one set and move in one commit. A `vstd` from another week does not
  build.
- Pin them in the repo, not in a shared pipeline: `verification/verus.env` with a digest per platform, an exact
  `vstd = "=…"`, and `rust-toolchain.toml`.
- **Pin a weekly release.** The files of a `rolling` release are deleted when the next one ships, so that pin works
  for a few days and then answers 404.
- The whole workspace builds, lints, and tests with that one toolchain.
