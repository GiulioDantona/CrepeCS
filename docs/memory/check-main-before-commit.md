---
name: check-main-before-commit
description: "Mistake: other sessions commit to main in parallel; run git log/status on the exact files before writing a commit message or PR body"
metadata:
  type: feedback
---

On 2026-12-05 Claude wrote a commit message saying it included design.md and docs/changes-2026-12-05.html, but another session (Giulio's) had already committed both to main in fe7cb17. The commit held only the two explainer pages, so the message had to be amended before the PR.

**Why:** several Claude sessions and teammates work on this repo at the same time, and files can be committed under you between edits.

**How to apply:** before committing, run `git status --short --untracked-files=all` and `git log --oneline -3`, then write the message from `git diff --cached --stat`, not from memory of what you edited. If a file you changed shows no diff, look for who committed it. See [[shared-memory-in-repo]].
