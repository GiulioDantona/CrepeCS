# CLAUDE.md

The project rules are shared with Codex and live in `AGENTS.md`. Edit them there, not here; keep this file for what only Claude Code needs.

@AGENTS.md

## Claude Code only

- Run the site with the `navigator` entry in `.claude/launch.json` (Windows) or `navigator-mac` (macOS; one worker, proxy headers for the Cloudflare tunnel), port 8000, instead of starting uvicorn yourself.
- Personal memories go in your local auto-memory, never in `docs/memory/`.

## Shared memory index

@docs/memory/MEMORY.md
