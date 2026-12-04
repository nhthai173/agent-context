# Concepts

**English** | [Tiếng Việt](concepts.vi.md)

Back to the [README](../README.md).

## Sharing model: one source per project

The generated block in a project's `AGENTS.md` and the files in `.agentctx/memories/` come from the data repo of whoever ran `sync`. Each data repo has a random source id in `agentctx.toml`. `sync` creates it the first time; **commit that file** so all your machines share one source. A block records its own `format`, `source` and `hash`, and `sync` follows these rules:

- **Block ownership.** A block written by another source is refused (`OWNER`) and the whole project is left alone, memories and skills included. The new maintainer runs `sync --takeover`.
- **Self-checking drift.** A block counts as hand-edited when its content does not match its own hash. This does not depend on the machine or the person who wrote it, so two machines syncing one project do not raise false alarms. The check runs before any write: a project in `DRIFT` keeps its memories and skills untouched.
- **Memory origin.** Every generated file in `.agentctx/memories/` carries `origin: <source>`. `sync` only rewrites or deletes files with its own origin. Files with no origin (a teammate added them by hand or in a PR) or with another origin are kept and shown in the index labelled as another source. A file with the same name and a different origin is reported as `CONFLICT` and the other copy stays (`--takeover` overwrites). A file without an origin that has the same name as one of your memories is treated as an older copy of yours and replaced.
- **Teammates contributing memories.** Add a `.md` file under `.agentctx/memories/<layer>/` in a pull request to the project repo. The maintainer runs `agentctx import <project path>` to move files without an origin into `inbox/`, then `review approve`. The next `sync` stamps it with an `origin`.
- **Skills.** Skills in `.claude/skills` carry a source marker. A skill written by another source is not overwritten or removed unless you pass `--takeover`.
- **Format.** A block with a higher `format` than the running tool understands is not overwritten (`FORMAT`: update the tool). With the same `format` the output is byte-identical and has no timestamps, so repeated syncs produce no diff.

Content is never merged: when two sources write the same memory, the first source's copy is kept. `shared` in the profile only adds read-only instructions and skills; memories are not shared through it.

### Who receives what

- **Your machine:** the block in `~/.claude/CLAUDE.md` (and `~/.codex/AGENTS.md`) holds global + user + machine layers. Skills go to `~/.claude/skills` and `~/.agents/skills`.
- **A project repo:** `AGENTS.md` (generated block), `CLAUDE.md` (`@AGENTS.md`), `.agentctx/memories/`, `.agentctx/viz.html` (an HTML view for humans, hidden from search through `.agentctx/.ignore`) and `.claude/skills`. Instructions and memories from the project's owning team layer and the project layer go in; `.claude/skills` only takes the project layer's skills. Global, user and machine layers do not (except the "Environment" rule, plain text inserted by the tool). These files are meant to be committed.
- **Teammates** get the team's instructions and memories from the project repo through git, without installing `agentctx`. Team skills do not go into the project repo: only someone running `agentctx` with `teams = [...]` in their profile has them in `~/.claude/skills`. Codex does not receive project skills.

## Versions

Three different things carry a version.

| Thing | Where | Tells you | Changes when |
| --- | --- | --- | --- |
| **Schema** | `schema = N` in `agentctx.toml` in the data repo | The structure of the data repo: layers, frontmatter fields (`network`, `review_by`, `origin`...), `project.toml` | The way the data repo is organised changes |
| **Format** | First line of a generated block (`format=N`) | The shape of files generated into project repos | Generated files change shape |
| **Tool version** | `VERSION` in `agentctx.py`, tag `vX.Y.Z` | The running code (`agentctx --version`) | Every release. Before 1.0, a minor bump means a breaking change |

The current schema is **2** (schema 1 is a data repo without `agentctx.toml`; schema 2 added the machine layer, `network:` and `origin`).

- A data repo with a **newer** schema than the tool understands: `sync` refuses and asks you to update. It writes nothing.
- An **older** schema: `sync`, `lint` and `status` warn; run `agentctx migrate` (with `--dry-run` first). Migrate does not edit your content: it runs each step from the current schema up to the tool's and writes the new `schema` into `agentctx.toml`. `lint` points out what to adjust.
- A new data repo with no `layers/` folder starts at the current schema. One that has `layers/` but no `agentctx.toml` counts as schema 1.

### Update notice

`sync` and `status` print one line when the tool repo has a newer tag, for example `agentctx 0.3.0 có bản mới (đang dùng 0.2.0, có BREAKING): xem agentctx changelog`.

- It runs at most once a day (the result is cached in `~/.agentctx/state.json`) with `git ls-remote --tags` and a three-second limit. Offline it stays silent. Turn it off with `update_check = false` in the profile or `AGENTCTX_NO_UPDATE_CHECK=1`.
- `agentctx changelog [--since V]` shows newer CHANGELOG entries with `BREAKING:` lines first.
- Nothing updates itself: no automatic pull, no new code run, no automatic sync. An update changes both the code and `layers/global`, which goes straight into your agents' prompts, so review `git log` and `git diff -- layers/global` before `git pull --ff-only`, then `sync --dry-run`.
- Agents read the notice in the output and tell you, thanks to `layers/global/instructions/agentctx-updates.md`. They do not check or update on their own.

## Machine and network

Layers are split by *who and what* (global, team, user, project). The second axis is *where it runs*: which machine, which network. Three mechanisms:

- **"Current machine" header** at the top of the user-level block: machine name, operating system, shell, the networks declared in the profile, and a rule that IPs and paths in memories belong to a named machine or network, so the agent should check `hostname` and `ipconfig`/`ip route` before using them.
- **Machine layer** `layers/users/<user>/machines/<machine>/{instructions,skills,memories}`: loaded only into the user-level files of the machine whose profile says `machine = "<machine>"`. It has the highest priority and never reaches project files, so it is never committed for others. Put things here like the tools installed on this machine, instances running on it, or its own incidents.
- **Lint:**
  - In shared layers (global, team, `users/<u>/projects/`), `this Mac`, `on the Mac`, `máy này`, `my machine`, `this PC`, or paths such as `/Users/<name>`, `C:\Users\` and `~/Desktop|Documents|Downloads` are ERRORs and `sync` stops. In `users/<u>` layers they are usually a WARN. Machine layers are not checked.
  - A private IP (`192.168.x.x`, `10.x`, `172.16-31.x`) without a `network: <name>` field in the frontmatter is a WARN.
  - `/home/<user>` paths on a remote server do not count. Team and project content should describe a clone by repo name ("clone `my-repo`") and avoid placeholders that a teammate or cloud agent cannot resolve.
  - `network:` shows up in the memory index (`[network] description`) and on instruction headings so the agent sees it. Project files (`AGENTS.md`) have an "Environment" section with the same checks and carry no machine-specific facts.
  - `lint` and `sync` warn when `machine` (default: hostname) matches no folder under `machines/`: the machine layer is then not loaded.

`propose` and `remember` replace `this Mac` with the machine name and refuse to write machine-specific content into a shared layer (they suggest `--to users/<user>/machines/<machine>`). `harvest` does the same and proposes the machine layer.
