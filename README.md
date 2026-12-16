# agent-context

Write your coding agent's rules, skills and memories once, as plain Markdown, and render them into Claude Code and Codex on every machine and into your project repos.

**English** | [Tiếng Việt](README.vi.md)

`agentctx` is a single Python script (standard library only). There is no server and no background process: you run `agentctx sync` and it writes the files each agent reads.

## How it works

Your content lives in **layers**, folders of Markdown files. `sync` merges the layers that apply and renders them in each agent's own format.

![Layers are merged by agentctx sync into files on your machine and in project repos](docs/img/layers-flow.svg)

```
layers/
  global/                 shared defaults (ships with this repo)
  teams/<team>/           a team's rules and memories
  users/<you>/            yours
  users/<you>/machines/<machine>/   only for one computer
  teams/<team>/projects/<repo>/     one project
```

Each layer can hold `instructions/`, `skills/`, `memories/` and (for user-level layers) `hooks/`. When layers disagree, the narrower one wins: machine over user over team over global.

| Output | Receives |
| --- | --- |
| `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md` (a generated block) | global + user + machine layers |
| `~/.claude/skills`, `~/.agents/skills` | skills from global, your teams, user and machine layers |
| A project's `AGENTS.md`, `.agentctx/memories/`, `.claude/skills` | the project's team layer and project layer. These files are meant to be committed, so teammates get them through git without installing anything |

### Two repositories

![The public tool repo and your private data repo, with agentctx reading both and writing only the data repo](docs/img/two-repos.svg)

| | Tool repo (this one, public) | Data repo (yours, keep it private) |
| --- | --- | --- |
| Holds | `agentctx.py` and `layers/global` | your user, team and project layers, the memory inbox |
| Written by `agentctx` | never | always |

**Never skip the data repo.** If `repo` is not set in your profile, memories are written into the public clone of this repo.

## Requirements

- Python 3.11 or newer and `git`
- [`uv`](https://docs.astral.sh/uv/) is optional. Without it, run `python agentctx.py ...` instead of `uv run agentctx.py ...`.
- Claude Code and/or Codex. Those are the only agents supported today.

## Quickstart

On a new machine:

```bash
git clone https://github.com/nhthai173/agent-context.git ~/code/agent-context
uv run ~/code/agent-context/agentctx.py init --repo ~/code/my-context-data --create --user me --machine my-pc --dry-run
```

![The five steps of agentctx init](docs/img/init-flow.svg)

Drop `--dry-run` to apply. `init`:

1. Creates your data repo (`--create`), clones one (`--repo <git-url>`) or uses an existing folder. `--gh-create <name>` also creates a private GitHub repo and pushes.
2. Writes `~/.agentctx/profile.toml` and your machine layer.
3. Installs an `agentctx` shim in `~/.local/bin`. It warns if that folder is not on your `PATH` and never edits your shell or registry.
4. Runs `sync`.
5. With `--hooks`, turns on hook merging (see [Hooks](#hooks)).

`init` does not commit anything. Commit and push your data repo so your other machines share it. If you work with Claude Code, you can also just say "install agent-context" and the bundled `agentctx-install` skill asks the questions and runs `init` for you.

After `init`, the shim means you can type `agentctx ...`. `uv run <path>/agentctx.py ...` is the same thing.

## Daily use

```bash
agentctx project add ~/work/app --owner teams/acme   # register a project by its git remote
# add Markdown under layers/<layer>/{instructions,skills,memories}/ in your data repo
agentctx sync --dry-run
agentctx sync
```

Then commit the files `sync` wrote inside the project repo. A project is recognised by its git remote, so every clone and worktree matches.

Agents can save things they learn: `agentctx remember --to <layer> --type <user|feedback|project|reference> --reason "<why>" "<fact>"` writes a memory, commits it to the data repo and syncs, without asking. Use `propose` to put it in `inbox/` for review instead.

`remember` and `propose` require an explicit `--to` for new memories; the current project is not guessed. An existing `--name` keeps its layer unless you pass `--to`. The destination must be global, the current user/machine, a team in the profile or project registry, or a registered project. Invalid destinations are rejected before any memory is written or committed. Project memories appear in a checkout only when that registered project is found during sync.

## Commands

| Command | What it does |
| --- | --- |
| `init` | Set up a new machine: profile, machine layer, shim, sync. Flags: `--repo`, `--create`, `--gh-create`, `--user`, `--machine`, `--network`, `--team`, `--agents`, `--hooks`, `--codex-hooks`, `--no-shim`, `--force`, `--dry-run` |
| `sync [--dry-run] [--agent X] [--force] [--takeover]` | Render layers into agent files, skills and project files. Stops on lint errors. Skips a project whose block was edited by hand (`--force`), written by another source (`--takeover`) or has a newer format |
| `status` | Which generated blocks drifted, how many memories wait in the inbox |
| `lint` | Check frontmatter, secrets, duplicate memories, overdue `review_by`, and content tied to one machine or network |
| `project add <path>... --owner teams/T\|users/U`, `project list` | Register repos; list repos found under `scan` |
| `propose`, `remember` | Add a memory to the inbox, or save it straight away |
| `review`, `review approve <slug>... [--to L]`, `review reject <slug>...` | Work through the inbox |
| `harvest` | Copy Claude's native memories that are not in your data repo into the inbox |
| `import [path]` | Pull memory files a teammate added by hand to a project's `.agentctx/memories/` into the inbox |
| `import-claudeai [--to L]` | Copy custom skills from `~/.claude/skills/synced/` into the data repo |
| `mcp list [--agent X] [--project P] [--json]` | List MCP servers, with env, header and token values masked. MCP is read-only: sync does not manage it |
| `viz [-o FILE] [--open]` | Build all memories into one HTML page |
| `migrate [--dry-run]` | Upgrade the data repo to the tool's schema |
| `changelog [--since V]` | Changes newer than the running version, `BREAKING:` first |

Every call is logged to `~/.agentctx/log.jsonl` (arguments and lengths, never the memory text).

## Configuration

`~/.agentctx/profile.toml` is local to the machine and is not committed.

```toml
user = "me"
repo = "~/code/my-context-data"            # your data repo: the only place agentctx writes
shared = ["~/code/agent-context"]          # read-only repos that add layers (this repo supplies layers/global)
agents = ["claude", "codex"]
teams = ["acme"]                           # team skills are installed at user level
machine = "my-pc"                          # selects layers/users/<user>/machines/<machine>/; default: hostname
networks = ["home", "office"]              # networks this machine is usually on; shown in the generated header only
scan = ["~/work"]                          # where to look for checkouts of registered projects (two levels deep)
hooks = false                              # true: sync merges layer hooks into ~/.claude/settings.json
codex_hooks = false                        # true: enable the separate Codex memory reminder
write_user_level = true                    # false: sync never touches ~/.claude or ~/.codex
# update_check = false                     # silence the "new version" notice
# strict_env = false                       # temporarily downgrade machine/path lint errors to warnings
```

Secrets never go in the data repo. Keep them in the OS keyring (`uvx keyring set <service> <user>`, `uvx keyring get <service> <user>`) and reference them by name.

## Hooks

A layer can ship Claude Code hooks as `hooks/*.json` (user-level layers only: global, user, machine). With `hooks = true`, `sync` merges them into `~/.claude/settings.json`: it adds handlers that are not there yet, keeps your own hooks, saves a backup as `settings.json.agentctx.bak`, refuses to touch a file that is not valid JSON, and removes only the handlers it added when a layer drops them.

It is off by default because hooks run commands automatically. Turn it on only for repos you trust. The bundled `precompact-propose-memory.json` reminds the agent to run `remember` before its context is compacted.

For local Codex, opt in separately with `codex_hooks = true` in the profile (or `init --codex-hooks` on a new machine). Preview with `agentctx sync --agent codex --dry-run`, then sync and review/trust the hook in Codex with `/hooks`. It merges the reminder into `$CODEX_HOME/hooks.json` (default `~/.codex/hooks.json`), preserves other hooks, and backs up an existing file once. If `hooks.json` is a symlink, sync reports it and leaves the file and link unchanged. Set `codex_hooks = false` and sync to remove only the entry agentctx added. Existing `hooks = true` profiles do not silently opt in.

The Codex reminder runs on `SessionStart` at startup, resume, and after compaction. Unlike Claude's `PreCompact`, it adds an instruction to the next Codex model request and does not run `remember`, write memory, or commit on its own. It is for local sessions, not cloud-orchestrated tasks.

## Concepts

Short versions here, the full rules in [docs/concepts.md](docs/concepts.md).

- **One source per project.** The generated block in a project's `AGENTS.md` comes from the data repo of whoever ran `sync`. Another source's block is refused (`OWNER`) unless the new maintainer runs `sync --takeover`. A block edited by hand is reported as `DRIFT`.
- **Memories and the inbox.** Memories are Markdown files with frontmatter. New ones land in `inbox/` and move into a layer when you approve them. Generated copies carry an `origin` so `sync` only rewrites its own.
- **Machine and network.** Layers are split by who and what; the second axis is where you run. The generated user-level block starts with a "current machine" header. The machine layer holds facts about one computer. Lint rejects `this Mac`, home-folder paths and private IPs without a `network:` field in shared layers.
- **Three versions.** The data repo has a `schema`, generated files have a `format`, and the tool has a version. They change independently. See [docs/concepts.md](docs/concepts.md#versions).

## Updating

`sync` and `status` print a line when this repo has a newer tag. The check runs at most once a day, times out after three seconds, stays silent offline, and can be turned off (`update_check = false` or `AGENTCTX_NO_UPDATE_CHECK=1`). Nothing updates itself: the update changes both the code and `layers/global`, which goes straight into your agents' prompts. Read `agentctx changelog`, then `git log` and `git diff -- layers/global`, then `git pull --ff-only` and `agentctx sync --dry-run`. Upgrading from an older version: [docs/MIGRATION.md](docs/MIGRATION.md).

## Platform notes

- The test suite passes on Windows 11 (Python 3.13, Git for Windows). Linux and macOS have not been run through it yet.
- In `profile.toml` write Windows paths with `/` or in single quotes (`'C:\Users\me\data'`). A backslash inside double quotes is a TOML escape.
- `harvest` cannot decode project paths that start with a drive letter yet. The other commands are not affected.
- Generated headings, labels and CLI messages are in Vietnamese today.

## Troubleshooting

- **`sync` stops with a lint error.** Run `agentctx lint`. Machine- or path-specific text in a shared layer is an error: move it to your machine layer.
- **Machine layer is not loaded.** `machine` (default: your hostname) must match a folder under `machines/`. `lint` warns when it does not.
- **A project is skipped.** `DRIFT`: its block was edited by hand (`--force` overwrites). `OWNER`: another source wrote it (`--takeover`). `FORMAT`: it was written by a newer tool, so update.
- **`remember` exits 3 (`BUSY`).** Another `remember` holds the lock; nothing was written, retry.

## Contributing

Run `uv run tests/test_agentctx.py` (it uses a sandboxed home folder). User-visible changes get an entry in [CHANGELOG.md](CHANGELOG.md); changes that break existing setups also need a step in [docs/MIGRATION.md](docs/MIGRATION.md). Do not put personal names, hosts or paths in `layers/global` or in tests. The diagrams in `docs/img/` are generated: edit `tools/gen_diagrams.py` and run `python tools/gen_diagrams.py`.

## License

[MIT](LICENSE)
