---
name: agentctx-install
description: Set up agent-context (agentctx) on a new machine, or check that a machine is fully set up. Use when the user says "cài agent-context", "install agent-context", "setup agentctx trên một máy", "đăng ký máy mới", or asks whether a machine has agentctx, its PATH shim and hooks. Asks where the private data repo is, offers to create one if missing, registers the machine, then runs `agentctx init`.
---

# Install agent-context on a machine

All logic lives in `agentctx init` (deterministic, no prompts, safe to re-run with `--dry-run`). This skill only asks the questions and passes the answers as flags.

## 1. Look first

- Tool repo: is there a clone of `github.com/nhthai173/agent-context`? If not, `git clone` it (suggest `~/code/agent-context`).
- Already set up? `~/.agentctx/profile.toml` exists → run `agentctx status` (or `uv run <tool>/agentctx.py status`) and report what is missing instead of re-initialising. Do not use `--force` unless the user asks.
- Prerequisites: `git`, `uv` (and `gh` only if creating a GitHub repo). Tell the user what is missing; do not install system software without asking.

## 2. Ask (one short batch)

1. **Where is your private data repo?** A local path, a git URL to clone, or "none yet". The data repo holds memories and personal layers, so it must be private. Never use the tool repo itself.
2. If none: propose `--create` (local `git init`), and optionally `--gh-create <name>` (private GitHub repo, needs `gh`). Say what will be created before running.
3. **Who and which machine?** `--user` (defaults to the OS user), `--machine` (defaults to the hostname), `--network` for each network the machine is usually on, `--team` for each team.
4. **Hooks?** `--hooks` turns on `hooks = true`: sync then merges the layers' Claude Code hooks (e.g. PreCompact reminder) into `~/.claude/settings.json`. Those hooks run commands automatically, so enable only if the user trusts the repos in `shared`/`repo`.

## 3. Run

```
agentctx init --repo <path|url> [--create] [--gh-create NAME] --user U --machine M --network N --team T [--hooks] --dry-run
```

Show the `[dry]` plan, get a yes, then run again without `--dry-run`. Exit code 2 means a required answer is missing; the message lists the flags.

## 4. Finish

- `init` writes the profile, creates `layers/users/<u>/machines/<m>/` in the data repo, installs the `agentctx` shim in `~/.local/bin`, runs `sync`. It never commits: tell the user to commit and push the data repo so their other machines share it.
- If it warns that `~/.local/bin` is not in PATH, tell the user how to add it for their shell; do not edit shell rc files or the registry yourself.
- MCP servers are not synced yet: `agentctx mcp list` shows what exists. Say so rather than claiming it is set up.
