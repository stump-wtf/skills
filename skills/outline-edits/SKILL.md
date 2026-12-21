---
name: outline-edits
description: >-
  Create, edit, format, and clean up documents in Outline, the wiki and knowledge base at
  outline.stump.rocks. Use whenever the user wants to write, update, reorganize, reformat, or tidy
  an Outline doc, wiki page, runbook, or knowledge-base article, including fix up this wiki page,
  add a section to the Outline doc, clean up the notes, or document X in the wiki. It bakes in the
  formatting quirks of Outline (no top-level H1, callout blocks, todo checklists, chips and badges,
  mentions, icons and color) and a proactive cross-linking habit: whenever a doc names an ADR,
  spec, repo file, playbook, or service, link it to the published docs site or source host of the
  project. Reach for it for any Outline write, even when the user means the wiki without saying
  Outline, including appending a run entry to a daily log or run report.
license: MIT
metadata:
  family: "operating"
---

# Editing Outline Docs

Outline is the knowledge base at `outline.stump.rocks`. This skill is for writing and editing its
documents well — correct formatting, and **richly linked** so a reader can always click through to
the decision, the spec, the file, or the running service.

## The toolset

Outline is driven through its MCP server (or the same operations on its REST API); the names
below are the MCP operations:

| Tool | Use |
|------|-----|
| `fetch` | Read a doc's current markdown **before** editing. Always look first. |
| `list_collections` / `list_collection_documents` | Find a collection or locate a doc by title in its tree. |
| `create_document` | New doc. Needs `title` + `collectionId` (and `parentDocumentId` to nest). |
| `update_document` | Edit. The `editMode` you pick matters a lot — see below. |
| `move_document` | Re-parent / reorder. |

### editMode — pick deliberately

- **`patch`** (default for edits): give `findText` (verbatim from the current markdown) + `text`. It
  replaces only that slice and **preserves rich formatting elsewhere** (highlights, comments, table
  widths, mention instances). Use this for surgical changes — it's the safest edit. **Caveat (learned
  the hard way, repeatedly):** a patch can silently **no-op** — it bumps the document revision
  *without* inserting your change — when `findText` lands **inside a `:::` callout block**, **inside a
  table cell/row**, or when you're **swapping a link target** (e.g. `[text](old)` → `[text](new)`).
  These are the usual culprits, but treat *any* silent no-op as possible. So after every patch,
  **re-fetch (or read the returned body) to confirm it actually landed**; if it didn't, fall back to
  `replace` with the full body. Editing table cells or link URLs? Reach for `replace` first — patch
  on those is unreliable enough that verifying-then-retrying just wastes a round trip.
- **`replace`**: overwrites the entire body. Only for a full rewrite, and only when you've fetched
  and understood what you're discarding. It can drop rich marks that don't round-trip through
  markdown.
- **`append` / `prepend`**: add to the end / start without touching the rest. Great for adding a
  section or a dated update.

Rule of thumb: **fetch → patch → re-fetch to verify → done.** Replace is the blunt instrument; reach
for it when the doc is being substantially rewritten, when a patch silently failed to land (callout,
table, link swap), or up front when the edit *is* a table cell or a link target.

## The one rule that bites: no leading H1

Outline stores the **title** as a separate field, so a document body must **not begin with a
top-level `#` heading**. Start with body text, a callout, or a `##`. Set/rename the title via the
`title` parameter, never as the first line of `text`.

## Formatting lessons (use the right element for the content)

Outline supports standard Markdown plus a few rich blocks. Don't write walls of prose when a
structured element fits. **Rule of thumb (learned from review feedback):** if a sentence enumerates
3+ parallel things — statuses, mappings, options, steps — that's a **list or table**, not prose.
Outline readers scan; a run-on paragraph of "X is A, Y is B, Z is C" reads as "smooshed together".
Reach for a table when each item has 2+ attributes, a bullet list when it's a flat enumeration.

### Callouts / notice blocks
Fence with `:::<type>` … `:::`. Match the type to the content — they stop meaning anything if used as
decoration:

```
:::info
Context or "why it's built this way". Also: alternatives ("alternatively, restart via Dozzle").
:::

:::tip
A genuine shortcut or recommendation ("you may want to also…").
:::

:::warning
A footgun: destructive/irreversible steps, data-loss or credential risk, "this will re-break".
:::

:::success
A verified-good / healthy state, or a confirmation.
:::
```

### Todo checklists
Use `- [ ]` / `- [x]` for anything actionable — Outline renders real checkboxes and counts them as
tasks. Prefer a checklist over a prose list whenever the items are things someone should *do*.

### Tables
GFM pipe tables for anything tabular (status matrices, host/role maps, before/after). More scannable
than bullets for structured data.

### Diagrams (Mermaid)
Outline **renders [Mermaid](https://mermaid.js.org/intro/)** (bundles v11.9.0). Via the API, fence a
code block with the language **`mermaidjs`** — that exact tag is what Outline turns into a live
diagram (plain ```` ```mermaid ```` is unreliable; use `mermaidjs`). In the editor you'd instead use
the block menu → "Mermaid diagram" or type `/diagram`. Prefer a diagram over ASCII art for
relationships and flows — it's far clearer and survives the markdown round-trip.

Supported diagram types: **flowchart, sequence, gantt, class, git, entity-relationship, user
journey, quadrant chart, XY chart.** Gotchas: quote node labels (`A["Label"]`) and use `<br/>` for
line breaks **inside** a label (literal newlines break the parse); emoji inside labels render fine.
Diagrams display best with the document's **full-width** option on (`fullWidth: true` on
create/update, or the document options menu) — worth enabling on diagram-heavy docs. Upgrading an
existing ASCII-art diagram to Mermaid is a welcome improvement.

### Chips & badges (status / kind / level / tags)
Outline has no native badge, but these combine into convincing chips that survive the markdown API:
- `==highlight==` → a colored chip background. (Color can't be set per-chip via the API, so it's
  uniform — encode meaning with a leading color emoji: 🟥🟧🟨🟦🟩 for severity, 🟢🟡🔴 for status.)
- `` `code` `` → a small boxed monospace chip — good for short tags/kinds (`prevent`, `open`).
- **bold** + emoji for lightweight emphasis.
Mixing highlight (for a header badge row) with code-spans (for inline tags) keeps them visually
distinct.

### Mentions
`@[Display Name](mention://user/<userId>)` (find IDs with `list_users`). Documents and collections
can be mentioned too, rendering a live preview. Use mentions to assign owners on action items so
they're **notified** — but mention deliberately (the person actually responsible), never as
decoration, because it pings them.

### Inline emoji, icons & color
- Inline emoji: `:name:` (e.g. `:fire:`).
- Document **icon**: the `icon` field takes an **actual emoji glyph** (`"🔑"`, `"👤"`), **not** a
  name string. Passing a word like `"key"` or `"paintbrush"` silently fails to render the icon in the
  sidebar — it must be the real emoji character. (A handful of Outline named icons happen to work,
  e.g. `"art"`, but don't rely on it; use the glyph.)
- Document **color**: the `color` field (hex) tints the title/icon in the sidebar. The web icon
  picker hides color, but the API sets it — use it for color-coded docs (e.g. severity).

## Link proactively (the StumpCloud habit)

A named thing should almost always be a link, and **every URL should be a real link** — never leave a
bare URL sitting as plain text (wrap it: `[identity.stump.rocks](https://identity.stump.rocks)`).
When a doc mentions an ADR, spec, playbook, repo file, or service, link it. **Pick the host that
matches the project you're documenting** — figure this out from the repo's remote / CLAUDE.md if
unsure:

- **StumpCloud** (`stumpcloud/*` on Gitea): ADRs, specs, playbooks, guides and app pages link
  to the published docs site, `https://stumpcloud.pages.stump.rocks/<repo>/…`; a specific file
  links to its Gitea source; every StumpCloud issue lives in the single `stumpcloud/stumpcloud`
  tracker, while a PR links to the repo the code is in.
- **GitHub-hosted projects**: the GitHub Pages docs site for prose, `github.com` for source,
  issues and PRs.

The published site can be ahead of a local checkout; prefer it for human-readable links. The
full URL patterns for both are in `references/formatting-and-linking.md` (resolve it against this
skill's own directory). When you're unsure which host a project uses, check its git remote or
CLAUDE.md. Don't guess a host; verify, then link.

### Daily logs and run reports — link the real operation

When a scheduled task or skill appends a run entry to an Outline daily log (the "Scheduled Tasks"
collection, "Automation Run Reports", or similar), **every operation mentioned links to the actual
artifact**, not just its name:

- Commits → the specific commit, not the repo (`https://gitea.stump.rocks/<owner>/<repo>/commit/<sha>`).
- Pull/merge requests → the specific PR.
- Issues → the specific issue created or updated.
- Gitea Actions / GitHub Actions runs → the specific run.
- Documents (Outline, wiki, etc.) → the specific doc URL.

If an operation genuinely has no URL (a local file count, a purge summary), plain text is fine —
the rule only applies when a linkable artifact exists.

## Workflow

1. **Fetch** the target doc (or list the collection to find it). Read what's there.
2. **Edit** with the narrowest tool: `patch` for a change, `append`/`prepend` for an addition,
   `replace` only for a full rewrite. Keep the body free of a leading H1.
3. **Format for the content:** callouts for warnings/context/tips, checklists for todos, tables for
   data, chips for tags, code blocks (language-tagged) for commands.
4. **Link everything you name** — ADRs, specs, playbooks, files, services, issues — to the right
   host (above).
5. **Set icon/color** if the doc's type or status warrants it.
6. **Report** the doc URL and a one-line summary of what changed.

For the deeper token-level reference (callout/mention/chip syntax, link tables, edge cases), read
`references/formatting-and-linking.md`, resolved against this skill's own directory.
