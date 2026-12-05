---
name: shared-memory-in-repo
description: Project memories live in docs/memory/ (committed, shared by the team, read by Claude Code and Codex); shared rules in AGENTS.md; personal memories stay local
metadata:
  type: project
---

On 2026-12-05 Giulio decided that the team shares Claude's project memories through git: they live in `docs/memory/`, one fact per file, indexed by `docs/memory/MEMORY.md`, which `CLAUDE.md` imports. Each teammate's local auto-memory (`~/.claude/projects/<path>/memory/`) keeps only personal things: their machine setup, their own workflow preferences, artifacts they own.


Same day, Alex210604 merged their local memories in (paper-intake-form, multilingual-pages-notranslate; no personal ones, no conflicts) and added two lines to `CLAUDE.md` from their local copy: requirements.md is the primary goal, follow design.md as much as possible.

Later on 2026-12-05 Giulio had CLAUDE.md rewritten: the old "for every decision, make a memory" rule now covers only decisions, constraints and mistakes that the code, design.md and git history don't already record. Requirements win over design.md when they conflict. Setup commands (reinstall after pull, tests, one worker) now live in CLAUDE.md itself (moved to AGENTS.md below).

Later on 2026-12-05 Giulio moved the shared rules from CLAUDE.md into AGENTS.md so a teammate using Codex gets the same rules and memories. Claude Code stays the main agent: CLAUDE.md imports AGENTS.md and the memory index and holds only Claude-only notes. Codex does not load MEMORY.md by itself, so AGENTS.md tells it to read the index at the start of a task; Codex keeps personal facts in `~/.codex/AGENTS.md`. Giulio asked why AGENTS.md and not CLAUDE.md holds the text, then chose to keep it: Codex reads only AGENTS.md and cannot follow `@` imports, while Claude Code imports AGENTS.md, so this is the one layout where both get every rule with a single copy (a symlink breaks on Windows checkouts; two copies drift).

**Why:** two teammates had separate local memories of the same project and wanted one shared set.

**How to apply:** change shared rules in AGENTS.md, not CLAUDE.md. Write project decisions, constraints and lessons learned to `docs/memory/` and add one line to its `MEMORY.md`; write personal facts to the local memory. Name who decided something instead of writing "the user". Before adding a file, check for one that already covers it. If two memories disagree, ask rather than pick one. When a pull brings a conflict in `MEMORY.md`, keep both lines.
