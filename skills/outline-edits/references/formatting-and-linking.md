# Outline formatting & linking — token reference

Exact syntax for the rich elements and the cross-linking patterns. Pair with `SKILL.md`.

## Callouts (notice blocks)

```
:::info
… context / alternatives / "why it's built this way" …
:::

:::tip
… a shortcut or recommendation …
:::

:::warning
… a footgun: destructive step, data-loss/credential risk, "this re-breaks" …
:::

:::success
… verified-good / healthy state / confirmation …
:::
```

Each block is fenced on its own lines and closed with a bare `:::`. One or two per doc that genuinely
fit beat a dozen decorative ones.

## Inline marks

| Want | Syntax |
|------|--------|
| Bold | `**text**` |
| Italic | `*text*` |
| Strikethrough | `~~text~~` |
| Highlight (chip) | `==text==` |
| Monospace / code chip | `` `text` `` |
| Underline | `__text__` |
| Inline emoji | `:name:` (e.g. `:fire:`) |
| Inline math | `$$formula$$` |

## Blocks

- Headings `##`, `###` — **never `#` at the start of a body** (the title field owns the H1).
- Lists `- ` / `1. `; **checklists `- [ ]` / `- [x]`** (real, counted checkboxes — use for todos).
- Blockquote `> `.
- Tables: GFM pipe tables.
- Code fences with a language tag (```bash) — keep commands correct and copy-pasteable.
- Divider `---`.
- Links `[text](url)`.

## Chips / badges

No native badge element; compose them:

- **Header badge row** — highlight chips, color carried by a leading emoji square/circle:
  `==🟦 Small==  ==🎬 Media==  ==🟢 Resolved==`
- **Inline tag** — code-span: `` `prevent` `` / `` `open` ``.

(`==…==` highlight color is uniform via the API; that's why the emoji carries the color meaning.)

## Mentions

- User/group: `@[Display Name](mention://user/<userId>)` — find IDs with `list_users`. Outline fills
  in a per-instance id on save (you write `mention://user/<id>`; it normalizes). **Notifies the
  person** — use for owners/assignees, not decoration.
- Document/collection mentions render a live preview with auto-updating title/icon — handy for
  linking a doc to the runbook/ADR it relates to.

## Icons & color (API-settable)

- `icon` — an emoji (or custom icon name).
- `color` — hex; tints the title/icon in the sidebar/index. Set via create/update_document even
  though the web picker hides it. Use for color-coded doc types or statuses.

## update_document editMode

| Mode | Behaviour | When |
|------|-----------|------|
| `patch` | replace the `findText` slice only; preserves rich formatting elsewhere | default for edits |
| `replace` | overwrite whole body | full rewrites only |
| `append` / `prepend` | add to end / start | new section, dated update |

`patch` needs `findText` copied verbatim from the current markdown (fetch first). It can span
multiple blocks; the first match is replaced.

:::warning
A `patch` whose `findText` falls **inside a `:::` callout block** can silently no-op — the revision
bumps but the text isn't inserted. Always **re-fetch to verify a patch landed**; if it didn't, use
`replace` with the full body. (Observed repeatedly when linkifying callout-heavy docs.)
:::

## Linking patterns

### StumpCloud — Gitea + Garage Pages
Repo `stumpcloud/ansible` (the `infra/` directory); docs published at
`https://stumpcloud.pages.stump.rocks/ansible/`.

| Target | URL |
|--------|-----|
| ADR | `https://stumpcloud.pages.stump.rocks/ansible/decisions/ADR-XXXX-<slug>` |
| Spec | `https://stumpcloud.pages.stump.rocks/ansible/specs/<slug>/spec` |
| Playbook / guide / app page | `https://stumpcloud.pages.stump.rocks/ansible/{playbooks,guides,apps}/…` |
| Source file | `https://gitea.stump.rocks/stumpcloud/ansible/src/branch/main/<path>` |
| Issue (any StumpCloud) | `https://gitea.stump.rocks/stumpcloud/stumpcloud/issues/NN` (single tracker) |
| PR (code repo) | `https://gitea.stump.rocks/stumpcloud/ansible/pulls/NN` |
| Service | its `*.stump.rocks` / `*.stump.wtf` URL |

Other StumpCloud repos: `docker`, `ansible-runner`, `garage-pages-deploy`, `stumpcloud` (C&C) — same
host patterns, swap the repo name. Published-site URLs can be ahead of a local checkout.

### GitHub projects (e.g. `spotter`)
| Target | URL |
|--------|-----|
| Docs site | `https://joestump.github.io/<project>/` |
| Source file | `https://github.com/joestump/<project>/blob/main/<path>` |
| Issue / PR | `https://github.com/joestump/<project>/{issues,pull}/NN` |

Pick the host by the project's actual git remote / CLAUDE.md — verify, don't guess.
