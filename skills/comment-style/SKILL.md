---
name: comment-style
description: >-
  House format for block comments in stump.wtf and StumpCloud repos: a stable header, a short
  TL;DR, then an append-only dated log signed @joestump or @joestump-agent, never ASCII banners or
  divider lines. Use whenever writing or editing a block comment, file header, section preamble,
  or function-level context comment in code, shell scripts, Makefiles, configs, YAML or TOML,
  Dockerfiles, CI workflows, or chezmoi templates, anywhere a decorative banner is tempting. Also
  load when a substantive edit to a commented section needs its log line, or when reviewing a PR
  whose comments use banners instead of the dated log.
license: MIT
metadata:
  family: "coding"
---

# Comment style — the dated log format

Block comments (file headers, section preamble, function-level context) use a header, a
TL;DR, and a dated log. Never decorative ASCII banners or `----` divider lines.

```
# Some Sensible Section Header That Rarely Ever Changes
#
# Some TL;DR of a few sentences. No more than 2-3 paragraphs explaining
# what is going on.
#
# @joestump MM/DD/YYYY - Updated the code to support blah blah blah.
#
# @joestump-agent MM/DD/YYYY - Added more tests. This can be multiple lines if
# you want, as long as it looks reasonably neat. You can even:
#   * Do lists for
#   * All
#   * I care.
```

Use the language's own comment token (`#`, `//`, `--`, `;`, `{{/* */}}`); the shape is the same.

## Rules

- **Header, TL;DR, then a dated log.** The header is a stable name for the section. The TL;DR
  is 2-3 paragraphs MAX of *current-state* explanation — rewrite it when the state changes.
  Log entries are append-only history.
- **Pick one log order per file** — newest last or newest first — and keep to it.
- **Every substantive edit gets a log line** attributed to the identity you are running as,
  with the date: the account the commit is authored under. The agent identity signs
  `@joestump-agent`; work under Joe's own account signs `@joestump`.
- **No ASCII art, no `----------` dividers, no box-drawing banners.** A blank comment line
  (`#`) separates entries; that is all the structure there is.
- **Existing files:** when you touch a section that still carries the old banner style,
  convert that section opportunistically — but do not mass-reformat untouched files in a PR
  whose concern is something else (unrelated reformatting hides the real diff).
