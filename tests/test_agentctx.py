# /// script
# requires-python = ">=3.11"
# ///
"""Self-check: `uv run tests/test_agentctx.py`. Runs sync in a sandboxed HOME."""
import json, os, subprocess, sys, tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
os.environ.update(HOME=str(tmp / "home"), CODEX_HOME=str(tmp / "home/.codex"),
                  AGENTCTX_HOME=str(tmp / "home/.agentctx"), AGENTCTX_PROFILE=str(tmp / "profile.toml"))
os.environ["AGENTCTX_NO_UPDATE_CHECK"] = "1"  # tests never touch the network
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agentctx as A  # noqa: E402  (after env so HOME is the sandbox)
A.HOME = tmp / "home"

repo = tmp / "repo"
def w(rel, text):
    p = repo / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
w("layers/global/instructions/a.md", "---\ntitle: A\n---\nglobal rule")
w("layers/users/me/instructions/a.md", "---\ntitle: B\nagents: [claude]\n---\nuser rule")
w("layers/global/memories/m.md", "---\nname: m\ndescription: d\ntype: user\n---\nfact")
w("layers/global/skills/s/SKILL.md", "---\nname: s\ndescription: x\n---\nbody")
w("layers/teams/t/instructions/a.md", "---\ntitle: T\n---\nteam rule")
w("layers/teams/t/memories/tm.md", "---\nname: tm\ndescription: d\ntype: project\n---\nteam fact")
w("layers/teams/t/projects/p/project.toml", 'remote = "https://github.com/X/P.git"\n')
w("layers/teams/t/projects/p/instructions/a.md", "---\ntitle: P\n---\nproj rule")
w("layers/teams/t/projects/p/memories/pm.md", "---\nname: pm\ndescription: d\ntype: project\n---\nproj fact")

def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)
ws = tmp / "ws"                                   # scan root: two clones (https + ssh remote) + one worktree
proj, clone2 = ws / "proj", ws / "nested/proj-codex"
for d, url in ((proj, "https://github.com/x/p"), (clone2, "git@github.com:X/P.git")):
    d.mkdir(parents=True); git(d, "init", "-q"); git(d, "remote", "add", "origin", url)
    git(d, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "i")
git(proj, "worktree", "add", "-q", str(ws / "proj-wt"))
(clone2 / "CLAUDE.md").write_text("# own notes\n")
other_repo = ws / "unrelated"; other_repo.mkdir(); git(other_repo, "init", "-q")
(tmp / "profile.toml").write_text(f'user="me"\nrepo="{repo.as_posix()}"\nteams=["t"]\nscan=["{ws.as_posix()}"]\n')

claude = A.HOME / ".claude/CLAUDE.md"
codex = A.HOME / ".codex/AGENTS.md"
claude.parent.mkdir(parents=True); claude.write_text("my own notes\n")

assert A.main(["sync"]) == 0
c, x = claude.read_text(), codex.read_text()
assert "my own notes" in c and c.index("global rule") < c.index("user rule"), "precedence/preserve"
assert "user rule" not in x, "agents: filter"
long = "từ " * 60
assert A.short("ngắn") == "ngắn" and len(A.short(long)) <= A.DESC_MAX + 1 and A.short(long).endswith("…"), "short cắt mô tả dài ở ranh giới từ"
assert "[m](global/m.md)" in c and (A.HOME / ".agentctx/rendered/memories/global/m.md").exists()
assert (A.HOME / ".claude/skills/s/.agentctx").exists() and (A.HOME / ".agents/skills/s/SKILL.md").exists()
assert "team rule" not in c and "[tm](" not in c, "team context stays out of user-level files"
for d in (proj, clone2):                                  # same project via either remote spelling
    ag = (d / "AGENTS.md").read_text()
    assert "team rule" in ag and ag.index("team rule") < ag.index("proj rule") and "global rule" not in ag
    assert "](.agentctx/memories/teams/t/projects/p/pm.md)" in ag, "relative link, resolves on any clone"
    assert (d / ".agentctx/memories/teams/t/tm.md").exists() and (d / ".agentctx/memories/teams/t/projects/p/pm.md").exists()
assert (proj / "CLAUDE.md").read_text() == "@AGENTS.md\n"
assert (clone2 / "CLAUDE.md").read_text() == "# own notes\n\n@AGENTS.md\n", "import appended, notes kept"
assert not (ws / "proj-wt/AGENTS.md").exists(), "worktrees skipped (get it via git)"
assert not (other_repo / "AGENTS.md").exists(), "unregistered repo untouched"

import io, contextlib
w("layers/global/instructions/b.md", "---\ntitle: B2\n---\nnew rule")      # repo changed, not synced yet
with contextlib.redirect_stdout(io.StringIO()) as buf:
    A.main(["status"])
assert f"stale   {claude}" in buf.getvalue()
(repo / "layers/global/instructions/b.md").unlink()

claude.write_text(c.replace("global rule", "hand edited"))           # drift
assert A.main(["sync"]) == 1 and "hand edited" in claude.read_text()
assert A.main(["sync", "--force"]) == 0 and "global rule" in claude.read_text()

(A.HOME / ".claude/skills/s/.agentctx").unlink()                  # identical unmarked copy -> adopted
assert A.main(["sync"]) == 0 and (A.HOME / ".claude/skills/s/.agentctx").exists()

other = A.HOME / ".claude/skills/own"; other.mkdir(); (other / "SKILL.md").write_text("mine")
(repo / "layers/global/skills/s/SKILL.md").unlink(); (repo / "layers/global/skills/s").rmdir()
A.main(["sync"])
assert not (A.HOME / ".claude/skills/s").exists() and other.exists(), "remove stale, keep unmarked"

w("layers/global/instructions/bad.md", "password: hunter2xyz")        # lint blocks sync
assert A.main(["sync"]) == 1

cj = {"mcpServers": {"x": {"command": "npx", "args": ["a"], "env": {"K": "secret"}},
                     "y": {"url": "https://h/mcp?api_key=SECRET", "headers": {"Authorization": "Bearer T"}}}}
(A.HOME / ".claude.json").write_text(json.dumps(cj))
import io, contextlib
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    A.main(["mcp", "list", "--json"])
assert "SECRET" not in buf.getvalue() and "Bearer" not in buf.getvalue() and "secret" not in buf.getvalue()

# --- propose / review / harvest / import-claudeai (Phase 2) ---
assert A.main(["propose", "--to", "teams/t", "--type", "feedback", "--reason", "r", "Dùng pnpm"]) == 0
inbox = list((repo / "inbox").glob("*.md"))
assert len(inbox) == 1 and "proposed_layer: teams/t" in inbox[0].read_text()

with contextlib.redirect_stdout(io.StringIO()) as buf:
    A.main(["review"])
assert inbox[0].stem in buf.getvalue()

slug = inbox[0].stem
assert A.main(["review", "approve", slug]) == 0
approved = repo / "layers/teams/t/memories" / f"{slug}.md"
assert approved.exists() and not inbox[0].exists() and "proposed_layer" not in approved.read_text()

assert A.slugify("Build docker trên host acmecorp qua SSH fail", set()) == "build-docker-tren-host-acmecorp-qua-ssh", "bỏ dấu, không '-' cuối"
assert A.slugify("Đường dẫn", set()) == "duong-dan"

w("layers/teams/t/memories/quoting.md", "---\nname: ssh-quoting\ndescription: lệnh ssh tới host acmecorp đi vào cmd\n"
  "type: reference\ncreated: 2020-01-01\n---\ncmd nuốt > nên pipe file qua stdin")
with contextlib.redirect_stdout(io.StringIO()) as buf:
    A.main(["propose", "--to", "teams/t", "--type", "reference", "--reason", "r",
            "Build docker trên host acmecorp qua ssh: tạo config qua stdin vì cmd nuốt >"])
assert "similar: ssh-quoting" in buf.getvalue(), "gợi ý memory liên quan"
A.main(["review", "reject", "build-docker-tren-host-acmecorp-qua-ssh"])

with contextlib.redirect_stdout(io.StringIO()) as buf:   # --name existing: update, layer + created kept
    assert A.main(["propose", "--name", "ssh-quoting", "--type", "reference", "--reason", "gộp", "cmd nuốt > và |"]) == 0
upd = (repo / "inbox/ssh-quoting.md").read_text()
assert buf.getvalue().startswith("update ssh-quoting (teams/t)") and "proposed_layer: teams/t" in upd and "created: 2020-01-01" in upd
assert A.main(["review", "approve", "ssh-quoting", "--to", "users/me"]) == 0
assert not (repo / "layers/teams/t/memories/quoting.md").exists(), "approve moves, never duplicates a name"
assert "cmd nuốt > và |" in (repo / "layers/users/me/memories/ssh-quoting.md").read_text()
try:
    A.main(["propose", "--type", "user", "--reason", "r", "no layer"]); raise AssertionError("--to required for new")
except SystemExit:
    pass

# --- remember: agent tự approve + commit + sync, user review qua git ---
bad = repo / "layers/global/instructions/bad.md"; bad.rename(tmp / "bad.md")  # lint lỗi chặn sync
git(repo, "init", "-q"); git(repo, "config", "user.name", "t"); git(repo, "config", "user.email", "t@t")
git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")
w("layers/global/instructions/wip.md", "---\ntitle: W\n---\nwip"); git(repo, "add", "layers/global/instructions/wip.md")
log = lambda: subprocess.run(["git", "-C", str(repo), "log", "--name-status", "-1", "--format=%s"],
                             capture_output=True, text=True).stdout
import contextlib, io  # noqa: E402
_o = io.StringIO()
with contextlib.redirect_stdout(_o):
    rc = A.main(["remember", "--to", "users/me", "--type", "feedback", "--reason", "r1", "Luôn chạy uv cho Python"])
assert rc == 0 and "sync ok" in _o.getvalue() and not any(l.startswith("ok") for l in _o.getvalue().splitlines()), "output của remember phải gọn"
assert log().startswith("memory: add luon-chay-uv-cho-python -> users/me") and "wip.md" not in log(), "commit chỉ file memory"
assert "luon-chay-uv-cho-python" in claude.read_text(), "đã sync ra ~/.claude"
assert A.main(["remember", "--to", "users/me", "--type", "feedback", "--reason", "r", "Luôn chạy uv cho Python nhé"]) == 2
assert not list((repo / "inbox").glob("luon-chay-uv*")), "gần trùng: dừng trước khi ghi gì"
assert A.main(["remember", "--name", "luon-chay-uv-cho-python", "--to", "teams/t", "--type", "feedback", "--reason", "gộp",
               "Luôn chạy uv cho Python, kể cả script"]) == 0
assert log().startswith("memory: update luon-chay-uv-cho-python -> teams/t") and "layers/users/me/memories/luon-chay-uv-cho-python.md" in log(), "move commit gồm cả file cũ"
assert not (repo / "layers/users/me/memories/luon-chay-uv-cho-python.md").exists()
lk = repo / ".remember.lock"; lk.touch()  # remember khác đang giữ khoá: chờ rồi exit 3, không ghi gì
A.LOCK_WAIT = 1
assert A.main(["remember", "--to", "global", "--type", "user", "--reason", "r", "fact bị khoá"]) == 3
assert not list((repo / "inbox").glob("fact-bi-khoa*")) and lk.exists(), "không ghi gì, không xoá khoá của người khác"
os.utime(lk, (1, 1))  # khoá mồ côi (quá LOCK_STALE) thì bị chiếm
assert A.main(["remember", "--to", "global", "--type", "user", "--reason", "r", "fact sau khoá mồ côi"]) == 0 and not lk.exists()
try:
    A.main(["remember", "--to", "global", "--type", "reference", "--reason", "r", "password: hunter2xyz"]); raise AssertionError
except SystemExit:
    pass
git(repo, "reset", "-q", "layers/global/instructions/wip.md"); (repo / "layers/global/instructions/wip.md").unlink()
(tmp / "bad.md").rename(bad)

w("layers/global/instructions/p.md", "---\ntitle: P\n---\nrun `uv run {{repo}}/agentctx.py`")
assert f"uv run {repo.as_posix()}/agentctx.py" in A.render_block(repo, ["global"], "claude", tmp), "{{repo}} rendered"
(repo / "layers/global/instructions/p.md").unlink()

native = A.HOME / ".claude/projects/-x/memory"
native.mkdir(parents=True)
(native / "feedback_demo.md").write_text(
    "---\nname: feedback-demo\ndescription: d\nmetadata:\n  type: feedback\n---\n\nbody text")
(native / "MEMORY.md").write_text("- index, not a memory")
assert A.main(["harvest"]) == 0
harvested = repo / "inbox/feedback-demo.md"
assert harvested.exists() and "type: feedback" in harvested.read_text()
assert A.main(["review", "reject", "feedback-demo"]) == 0 and not harvested.exists()
assert A.main(["harvest"]) == 0 and not harvested.exists(), "rejected stays rejected"

native = A.HOME / ".claude/projects/-ws-proj-wt"          # session ran inside a worktree of p
(native / "memory").mkdir(parents=True)
(native / "s.jsonl").write_text('{"type":"x"}\n' + json.dumps({"cwd": str(ws / "proj-wt")}) + "\n")
(native / "memory/gotcha.md").write_text("---\nname: gotcha\ndescription: d\ntype: project\n---\nbuild quirk")
assert A.main(["harvest"]) == 0
assert "proposed_layer: teams/t/projects/p" in (repo / "inbox/gotcha.md").read_text(), "harvest maps via git remote"

(repo / "layers/global/instructions/bad.md").unlink()
tracked = proj / ".claude/skills/kept"; tracked.mkdir(parents=True)  # committed skill w/ stray marker
(tracked / "SKILL.md").write_text("---\nname: kept\ndescription: d\n---\nx"); (tracked / ".agentctx").write_text("{}")
git(proj, "add", ".claude/skills/kept/SKILL.md")
assert A.main(["sync"]) == 0 and (tracked / "SKILL.md").exists() and not (tracked / ".agentctx").exists()

w("layers/global/skills/kept/SKILL.md", "---\nname: kept\ndescription: d\n---\nother")  # user symlinked it
(A.HOME / ".claude/skills/kept").symlink_to(tracked)
assert A.main(["sync"]) == 0 and not (tracked / ".agentctx").exists() and (tracked / "SKILL.md").read_text().endswith("x")
(repo / "layers/global/skills/kept/SKILL.md").unlink(); (repo / "layers/global/skills/kept").rmdir()

if sys.platform != "win32":  # decode_project_dir is POSIX-only (ponytail note in agentctx.py)
    spaced = tmp / "App Scripts/Smart Wallet"; spaced.mkdir(parents=True)  # no transcript: decode dir name
    (tmp / "App-Scripts").mkdir()                                           # decoy that encodes the same prefix
    enc = "-" + "-".join(__import__("re").sub(r"[^A-Za-z0-9]", "-", p) for p in spaced.resolve().parts[1:])
    assert A.decode_project_dir(enc) == spaced.resolve(), "decodes dir names containing spaces"

assert A.main(["project", "add", str(other_repo), "--owner", "users/me"]) == 0
assert (repo / "layers/users/me/projects/unrelated/project.toml").exists()
(other_repo / "AGENTS.md").write_text("hand written\n")
assert A.main(["sync"]) == 0 and (other_repo / "AGENTS.md").read_text() == "hand written\n", "no content -> no empty block"
w("layers/users/me/projects/unrelated/instructions/a.md", "---\ntitle: U\n---\nmine")
assert A.main(["sync"]) == 0 and "mine" in (other_repo / "AGENTS.md").read_text(), "no-remote repo matched by dir name"
assert A.main(["project", "add", str(clone2), "--owner", "teams/t"]) == 1, "dup rejected"
with contextlib.redirect_stdout(io.StringIO()) as buf:
    A.main(["project", "list"])
assert "teams/t/projects/p" in buf.getvalue() and "users/me/projects/unrelated" in buf.getvalue()

assert A.SECRET_RE.search("password: `SuperAdmin@123`") and not A.SECRET_RE.search("token: `EDGELINK_TOKEN`")
assert not A.SECRET_RE.search("password: <from .env>")

synced = A.HOME / ".claude/skills/synced/bucket1"
(synced / "mine/refs").mkdir(parents=True)
(synced / "mine/SKILL.md").write_text("---\nname: mine\ndescription: d\n---\nbody")
(synced / "mine-plugin/refs").mkdir(parents=True)
(synced / "mine-plugin/SKILL.md").write_text("---\nname: mine-plugin\ndescription: d\n---\nbody")
(synced / "vendor-plugin").mkdir(parents=True)
(synced / "vendor-plugin/SKILL.md").write_text("---\nname: vendor-plugin\ndescription: d\n---\nbody")
(synced / "manifest.json").write_text(json.dumps({"skills": [
    {"skillId": "x", "name": "mine", "source": "custom", "updatedAt": "now"},
    {"skillId": "y", "name": "mine-plugin", "source": "plugin", "backingPluginId": "plugin_private", "updatedAt": "now"},
    {"skillId": "z", "name": "vendor-plugin", "source": "plugin", "backingPluginId": "plugin_marketplace", "updatedAt": "now"}]}))
plugins_synced = A.HOME / ".claude/plugins/synced/bucket1"
plugins_synced.mkdir(parents=True)
(plugins_synced / "manifest.json").write_text(json.dumps({"plugins": [
    {"pluginId": "plugin_marketplace", "name": "vendor-plugin"}]}))
assert A.main(["import-claudeai", "--to", "users/me"]) == 0
assert (repo / "layers/users/me/skills/mine/SKILL.md").exists()
assert (repo / "layers/users/me/skills/mine-plugin/SKILL.md").exists(), "plugin-backed skill not in any marketplace is still 'created by you'"
assert not (repo / "layers/users/me/skills/vendor-plugin").exists(), "marketplace plugin skill stays out of the repo"
with contextlib.redirect_stdout(io.StringIO()) as buf:
    A.main(["status"])
assert "skill-drift" not in buf.getvalue()
(synced / "mine/SKILL.md").write_text("---\nname: mine\ndescription: d\n---\nchanged upstream")
with contextlib.redirect_stdout(io.StringIO()) as buf:
    A.main(["status"])
assert "skill-drift" in buf.getvalue()

(tmp / "profile.toml").write_text(f'user="me"\nrepo="{repo.as_posix()}"\nteams=["t"]\nscan=["{ws.as_posix()}"]\nwrite_user_level=false\n')
assert A.main(["sync"]) == 0
assert "global rule" not in claude.read_text() and "global rule" not in codex.read_text(), "write_user_level=false clears user-level files"
assert A.block_info(claude.read_text())["body"] == "" and A.block_info(codex.read_text())["body"] == "", "block cleared"
assert codex.read_text().endswith(A.END + "\n") and "my own notes" in claude.read_text(), "hand-written content around it kept"
assert (proj / "AGENTS.md").read_text().count("team rule") == 1, "project files keep writing regardless of write_user_level"
with contextlib.redirect_stdout(io.StringIO()) as buf:
    A.main(["status"])
out = buf.getvalue()
assert "CHỈ ĐỌC" in out and f"ok      {claude}" in out, "status reports read-only mode, no false drift/stale"

vz = tmp / "viz.html"
assert A.main(["viz", "-o", str(vz)]) == 0
h = vz.read_text()
assert '"name": "pm"' in h and '"layer": "teams/t/projects/p"' in h and "/*DATA*/" not in h, "viz embeds memories with their layer"
pv = proj / ".agentctx/viz.html"
assert pv.exists() and '"name": "pm"' in pv.read_text() and '"name": "m"' not in pv.read_text(), "project viz = project layers only"
assert (proj / ".agentctx/.ignore").read_text() == "viz.html\n" and "viz.html" not in (proj / "AGENTS.md").read_text(), "agent never pointed at viz"

# shared source: extra read-only layers; main repo wins on same skill name, memories stay main-only
shared = tmp / "shared"
for rel, t in (("layers/global/skills/sh/SKILL.md", "---\nname: sh\ndescription: x\n---\nb"),
               ("layers/global/skills/s/SKILL.md", "---\nname: s\ndescription: x\n---\nshared copy"),
               ("layers/global/instructions/z.md", "---\ntitle: Z\n---\nshared rule")):
    p = shared / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t)
(tmp / "profile.toml").write_text(f'user="me"\nrepo="{repo.as_posix()}"\nshared=["{shared.as_posix()}"]\nteams=["t"]\nscan=["{ws.as_posix()}"]\n')
w("layers/global/skills/s/SKILL.md", "---\nname: s\ndescription: x\n---\nmain copy")
prof = A.load_profile()
sk = dict(A.layer_skills(repo, "global", "claude"))
assert set(sk) == {"s", "sh"} and sk["s"].resolve() == (repo / "layers/global/skills/s").resolve(), "shared skill added, main repo wins on same name"
assert any(t == "Z" for t, _ in A.layer_instructions(repo, "global", "claude")), "shared instructions are read"
assert not A.layer_memories(shared, "global"), "shared repo has no memories"

# environment axis: header, machine layer, lint zones, localize
(tmp / "profile.toml").write_text(f'user="me"\nmachine="mbp"\nnetworks=["home","office"]\nrepo="{repo.as_posix()}"\nteams=["t"]\nscan=["{ws.as_posix()}"]\n')
w("layers/users/me/machines/mbp/memories/mm.md", "---\nname: mm\ndescription: d\ntype: project\n---\nThis Mac keeps it in /Users/me/Desktop/x, host 192.168.1.5")
w("layers/users/me/machines/other/memories/om.md", "---\nname: om\ndescription: d\ntype: project\n---\nother machine fact")
assert A.main(["sync"]) == 0, "machine layer may hold machine-specific text"
c = claude.read_text()
assert "## Máy hiện tại" in c and "machine: `mbp`" in c and "networks (khai trong profile): home, office" in c, "env header in user-level file"
assert "[mm](" in c and "om](" not in c, "only this machine's layer is rendered"
assert c.index("## Máy hiện tại") < c.index("global rule"), "header first"
for d in (proj, clone2):
    assert "Máy hiện tại" not in (d / "AGENTS.md").read_text() and "mm.md" not in (d / "AGENTS.md").read_text(), "machine layer never reaches project files"
def lint_text():
    with contextlib.redirect_stdout(io.StringIO()) as b:
        A.main(["lint"])
    return b.getvalue()
w("layers/teams/t/memories/bad1.md", "---\nname: bad1\ndescription: d\ntype: project\n---\nrun on this Mac")
w("layers/teams/t/memories/bad2.md", "---\nname: bad2\ndescription: d\ntype: project\n---\nsee /Users/me/code")
w("layers/teams/t/memories/ip1.md", "---\nname: ip1\ndescription: d\ntype: project\n---\nPLC at 192.168.7.9")
w("layers/teams/t/memories/ip2.md", "---\nname: ip2\ndescription: d\ntype: project\nnetwork: plant\n---\nPLC at 192.168.7.9")
w("layers/users/me/memories/u1.md", "---\nname: u1\ndescription: d\ntype: user\n---\nmáy này dùng zsh")
out = lint_text()
assert "ERROR  layers" in out.replace("\\", "/") and "bad1.md: 'this Mac'" in out and "bad2.md: đường dẫn" in out, "shared layer: deictic + home path are errors"
assert "WARN   layers/users/me/memories/u1.md" in out.replace("\\", "/"), "user layer: warning only"
assert "ip1.md: IP riêng" in out and "ip2.md" not in out and "WARN   layers/teams/t/memories/ip1.md".replace("/", os.sep) in out, "private IP needs network:, tagged one passes"
assert A.main(["sync"]) == 1, "lint error stops sync"
for n in ("bad1", "bad2"):
    (repo / f"layers/teams/t/memories/{n}.md").unlink()
assert A.main(["sync"]) == 0
assert A.localize("on this Mac and máy này", "mbp") == 'on machine "mbp" and máy "mbp"'
import argparse
ns = argparse.Namespace(text="path /Users/me/x", type="project", reason="r", to="teams/t", name=None, new=False)
try:
    A.propose(ns, A.load_profile()); raise AssertionError("propose into shared layer with a home path must fail")
except SystemExit as e:
    assert "users/me/machines/mbp" in str(e), "propose tells which layer to use"
ns = argparse.Namespace(text="this Mac runs go2rtc", type="project", reason="r", to="users/me/machines/mbp", name=None, new=False)
slug, _ = A.propose(ns, A.load_profile())
assert 'machine "mbp" runs go2rtc' in (repo / f"inbox/{slug}.md").read_text(), "propose pins this Mac to its name"
(repo / f"inbox/{slug}.md").unlink()

# review fixes: regex holes/false positives, env rule in project files, network visible, machine layer warning
assert A.env_issues(r"c:\users\bob\x", {}, "shared") and A.env_issues(r"%USERPROFILE%\x", {}, "shared"), "lowercase drive path, %USERPROFILE%"
assert A.env_issues("on this PC", {}, "shared") and A.env_issues("100.100.1.2", {"network": ""}, "shared"), "this PC, Tailscale CGNAT"
assert not A.env_issues("GET /api/Users/list and local machine advice", {}, "shared"), "no false positive on API paths / generic text"
assert not A.env_issues("/home/ipc/edgelink on the IPC", {}, "shared"), "remote Linux home paths are fine"
w("layers/teams/t/memories/net1.md", "---\nname: net1\ndescription: plc\ntype: project\nnetwork: plant\n---\nPLC at 192.168.7.9")
w("layers/teams/t/projects/p/memories/net2.md", "---\nname: net2\ndescription: plc2\ntype: project\nnetwork: [plant, vpn]\n---\nbody")
w("layers/users/me/instructions/h.md", "---\ntitle: Host\nnetwork: office\n---\nssh in")
assert A.main(["sync"]) == 0
assert "[plant] plc" in claude.read_text() or "[plant] plc" in (proj / "AGENTS.md").read_text(), "network shown in memory index"
assert "[network: office]" in claude.read_text(), "network shown on instruction title"
assert "[plant, vpn] plc2" in (proj / "AGENTS.md").read_text()
ag = (proj / "AGENTS.md").read_text()
assert "## Môi trường" in ag and "Kiểm tra `hostname`" in ag and "machine:" not in ag, "project files carry the static rule, no machine facts"
(repo / "layers/users/me/machines/other").rename(repo / "layers/users/me/machines/zzz")
(repo / "layers/users/me/machines/mbp").rename(repo / "layers/users/me/machines/yyy")
with contextlib.redirect_stdout(io.StringIO()) as b:
    A.main(["lint"])
assert "WARN   machine 'mbp'" in b.getvalue() and "yyy, zzz" in b.getvalue(), "warns when machine matches no machine layer"
(repo / "layers/users/me/machines/yyy").rename(repo / "layers/users/me/machines/mbp")
(repo / "layers/users/me/machines/zzz").rename(repo / "layers/users/me/machines/other")
assert A.suggest_scope({"type": "project"}, "this Mac runs it", A.load_profile()) == "users/me/machines/mbp"
assert A.suggest_scope({"type": "project"}, "see /Users/me/x", A.load_profile()) != "users/me/machines/mbp", "a stray path alone does not hide a memory from the team"

# strict_env = false: env violations in shared layers are warnings, sync keeps working
w("layers/teams/t/memories/loose.md", "---\nname: loose\ndescription: d\ntype: project\n---\nrun on this Mac")
assert A.main(["sync"]) == 1, "strict (default): shared 'this Mac' stops sync"
prof_text = (tmp / "profile.toml").read_text()
(tmp / "profile.toml").write_text(prof_text + "strict_env = false\n")
out = lint_text().replace("\\", "/")
assert "WARN   layers" in out and "loose.md: 'this Mac'" in out and "ERROR" not in out, "non-strict: warning only"
assert A.main(["sync"]) == 0
(tmp / "profile.toml").write_text(prof_text)
(repo / "layers/teams/t/memories/loose.md").unlink()
assert A.main(["sync"]) == 0

# log mỗi lệnh gọi: ghi dòng JSON, không lộ nội dung text
A.main(["lint"])
logf = tmp / "home/.agentctx/log.jsonl"
row = json.loads(logf.read_text().splitlines()[-1])
assert row["args"]["cmd"] == "lint" and row["rc"] in (0, 1) and "ms" in row and "cwd" in row, "lint is logged"
head_before = A.git(repo, "rev-parse", "HEAD")
for layer in ("users/typo", "nowhere/x", "teams/typo", "teams/t/projects/typo", "users/me/machines/typo"):
    for command in ("remember", "propose"):
        try:
            A.main([command, "SECRET-FACT-XYZ", "--type", "user", "--reason", "r", "--to", layer])
            raise AssertionError(f"accepted invalid layer: {layer}")
        except SystemExit as e:
            assert "layer memory không hợp lệ" in str(e), e
    assert not (repo / "layers" / layer).exists()
assert A.git(repo, "rev-parse", "HEAD") == head_before and not (repo / ".remember.lock").exists()
assert not list((repo / "inbox").glob("*secret-fact*"))
assert "SECRET-FACT-XYZ" not in logf.read_text(), "fact text never logged, only its length"

# Review preflights the whole batch: one stale/typo layer leaves every proposal in place.
for name, target in (("first-valid", "users/me"), ("last-invalid", "users/typo")):
    w(f"inbox/{name}.md", f"---\nname: {name}\ndescription: test\ntype: user\n"
      f"proposed_layer: {target}\nscope_reason: test\n---\nfixture")
try:
    A.main(["review", "approve", "first-valid", "last-invalid"])
    raise AssertionError("review accepted an unknown layer")
except SystemExit as e:
    assert "layer memory không hợp lệ" in str(e)
assert all((repo / "inbox" / f"{name}.md").exists() for name in ("first-valid", "last-invalid"))
assert not (repo / "layers/users/me/memories/first-valid.md").exists()
malformed = repo / "inbox/last-invalid.md"
malformed.write_text(malformed.read_text().replace("users/typo", "[global]"))
try:
    A.main(["review", "approve", "first-valid", "last-invalid"])
    raise AssertionError("review accepted a list as a layer")
except SystemExit as e:
    assert "layer memory không hợp lệ" in str(e)
assert malformed.exists() and (repo / "inbox/first-valid.md").exists()
assert A.main(["review", "approve", "first-valid", "first-valid"]) == 0
assert (repo / "layers/users/me/memories/first-valid.md").exists()
(repo / "layers/users/me/memories/first-valid.md").unlink()
malformed.unlink()

if os.name != "nt":
    layer = "teams/review-edge"
    w(f"layers/{layer}/projects/fixture/project.toml", "# fixture registry entry\n")
    alias = repo / "layers" / layer / "memories"
    alias.symlink_to(repo / "layers/global/memories", target_is_directory=True)
    try:
        A.main(["remember", "Fixture for aliased memory", "--type", "user", "--reason", "r", "--to", layer])
        raise AssertionError("remember accepted an alias into a different layer")
    except SystemExit as e:
        assert "đường dẫn layer memory không hợp lệ" in str(e)
    assert A.git(repo, "rev-parse", "HEAD") == head_before
    assert not list((repo / "inbox").glob("*aliased-memory*"))
    alias.unlink()

# ---- one source per project: owner guard, stateless drift, origin stamping, import, skill provenance ----
ws2 = tmp / "ws2"
pj, pj2 = ws2 / "app", ws2 / "nested/app-2"          # two clones of the same project
for d in (pj, pj2):
    d.mkdir(parents=True)
    git(d, "init", "-q"); git(d, "remote", "add", "origin", "https://github.com/acme/app.git")
    git(d, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "i")
OLD_BLOCK = "<!-- agentctx:begin (generated — đừng sửa tay, sửa trong agent-context) -->\nold body\n<!-- agentctx:end -->"
(pj2 / "AGENTS.md").write_text("notes\n\n" + OLD_BLOCK + "\n", encoding="utf-8")

PL = "layers/teams/acme/projects/app"
def wr(base, rel, text):
    f = base / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text, encoding="utf-8", newline="\n")
def mem(n, d):
    return f"---\nname: {n}\ndescription: {d}\ntype: project\n---\n{d}"
def member(name, mems):
    r = tmp / f"data-{name}"
    wr(r, f"{PL}/project.toml", 'remote = "https://github.com/acme/app.git"\n')
    for n in mems:
        wr(r, f"{PL}/memories/{n}.md", mem(n, f"fact {n}"))
    h = tmp / f"home-{name}"; h.mkdir(exist_ok=True)
    prof = tmp / f"profile-{name}.toml"
    prof.write_text(f'user="{name}"\nrepo="{r.as_posix()}"\nteams=["acme"]\nscan=["{ws2.as_posix()}"]\nagents=["claude"]\n')
    return dict(repo=r, home=h, prof=prof)
def run(m, *args, home=None):
    h = home or m["home"]
    os.environ["AGENTCTX_PROFILE"], os.environ["AGENTCTX_HOME"] = str(m["prof"]), str(h / ".agentctx")
    A.HOME = h
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            rc = A.main(list(args))
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
            print(e.code if isinstance(e.code, str) else "", file=buf)
    return rc, buf.getvalue()
def snapshot():
    return {p.relative_to(pj).as_posix(): p.read_bytes() for p in [pj / "AGENTS.md", *(pj / A.PROJ_MEM).rglob("*.md")]}

alice, bob = member("alice", ["a1"]), member("bob", ["b1"])
agp, pdir = pj / "AGENTS.md", pj / A.PROJ_MEM / "teams/acme/projects/app"

# 1. self-hashing block with source + format, memory copies stamped with their origin, old block upgraded
rc, out = run(alice, "sync"); assert rc == 0, out
sid = A.read_config(alice["repo"])["source"]
info = A.block_info(agp.read_text(encoding="utf-8"))
assert info["source"] == sid and info["format"] == A.FORMAT and info["hash"] == A.sha(info["body"]), "block carries source/format/hash"
assert f"origin: {sid}" in (pdir / "a1.md").read_text(), "memory copy stamped with its origin"
i2 = A.block_info((pj2 / "AGENTS.md").read_text(encoding="utf-8"))
assert i2["source"] == sid and "notes" in (pj2 / "AGENTS.md").read_text(), "legacy block upgraded, text around it kept"
git(pj, "add", "-A"); git(pj, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "alice")

# 2. owner guard: another source is refused and the project is left exactly as it was
before = snapshot()
rc, out = run(bob, "sync"); assert rc == 1 and "OWNER" in out, out
assert snapshot() == before, "refused project untouched (block and memories)"
rc, out = run(bob, "sync", "--takeover"); assert rc == 0, out
bsid = A.read_config(bob["repo"])["source"]
assert bsid != sid and A.block_info(agp.read_text(encoding="utf-8"))["source"] == bsid
assert (pdir / "a1.md").exists(), "takeover does not delete the previous owner's memories"
rc, out = run(alice, "sync"); assert rc == 1 and "OWNER" in out
rc, out = run(alice, "sync", "--takeover"); assert rc == 0, out
assert (pdir / "b1.md").exists() and "[nguồn khác]" in agp.read_text(encoding="utf-8"), "other source's memory kept and indexed"

# 3. drift is stateless: a second machine of the same source sees no DRIFT
home2 = tmp / "home-alice2"; home2.mkdir()
rc, out = run(alice, "sync", home=home2); assert rc == 0 and "DRIFT" not in out, out

# 4. DRIFT is decided before anything else is written; own stale memories go only after --force
good = agp.read_text(encoding="utf-8")
agp.write_text(good.replace("fact a1", "HAND EDIT"), encoding="utf-8")
(alice["repo"] / f"{PL}/memories/a1.md").unlink()
rc, out = run(alice, "sync"); assert rc == 1 and "DRIFT" in out
assert (pdir / "a1.md").exists(), "on DRIFT the memory copy is not touched"
rc, out = run(alice, "sync", "--force"); assert rc == 0 and not (pdir / "a1.md").exists(), "own removed memory deleted"
assert (pdir / "b1.md").exists(), "someone else's memory survives"

# 5. teammate adds a memory by hand/PR: kept, indexed, importable, stamped once adopted
t1 = pdir / "t1.md"
t1.write_text("---\nname: t1\ndescription: from mate\ntype: project\n---\nmate fact\n", encoding="utf-8")
rc, out = run(alice, "sync"); assert rc == 0 and t1.exists()
line = next(l for l in agp.read_text(encoding="utf-8").splitlines() if "[t1](" in l)
assert "[nguồn khác]" in line, "origin-less memory stays visible to agents"
rc, out = run(alice, "status"); assert f"stale   {agp}" not in out, "status counts foreign memories like sync (no false stale)"
rc, out = run(alice, "import", str(pj)); assert rc == 0 and "t1" in out, out
inbox = (alice["repo"] / "inbox/t1.md").read_text(encoding="utf-8")
assert "proposed_layer: teams/acme/projects/app" in inbox and "b1" not in out, "only origin-less files are imported"
assert run(alice, "review", "approve", "t1")[0] == 0 and (alice["repo"] / f"{PL}/memories/t1.md").exists()
rc, out = run(alice, "sync"); assert rc == 0
line = next(l for l in agp.read_text(encoding="utf-8").splitlines() if "[t1](" in l)
assert "[nguồn khác]" not in line and f"origin: {sid}" in t1.read_text(), "adopted memory is stamped and no longer foreign"

# 6. a same-name file of another source is kept until --takeover
x1 = pdir / "x1.md"
x1.write_text("---\nname: x1\ndescription: theirs\ntype: project\norigin: zzz\n---\ntheirs\n", encoding="utf-8")
wr(alice["repo"], f"{PL}/memories/x1.md", mem("x1", "mine"))
rc, out = run(alice, "sync"); assert "CONFLICT" in out and "theirs" in x1.read_text(encoding="utf-8")
rc, out = run(alice, "sync", "--takeover"); assert "mine" in x1.read_text(encoding="utf-8") and f"origin: {sid}" in x1.read_text(encoding="utf-8")

# 7. skills: a same-name skill (and a stale one) marked by another source is left alone
sk, old = pj / ".claude/skills/sk", pj / ".claude/skills/old"
for d, body in ((sk, "theirs"), (old, "old")):
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {d.name}\ndescription: d\n---\n{body}\n", encoding="utf-8")
    (d / A.MARK).write_text(json.dumps({"layer": "x", "hash": "dead", "source": "zzz"}))
wr(alice["repo"], f"{PL}/skills/sk/SKILL.md", "---\nname: sk\ndescription: mine\n---\nmine\n")
rc, out = run(alice, "sync")
assert "theirs" in (sk / "SKILL.md").read_text(encoding="utf-8") and "của nguồn khác" in out and old.exists(), "foreign skills untouched"
rc, out = run(alice, "sync", "--takeover"); assert "mine" in (sk / "SKILL.md").read_text(encoding="utf-8")

# 8. a block with a newer format is not overwritten by an older tool
keep = (pj2 / "AGENTS.md").read_text(encoding="utf-8")
newer = keep.replace(f"format={A.FORMAT}", "format=99", 1)
(pj2 / "AGENTS.md").write_text(newer, encoding="utf-8")
rc, out = run(alice, "sync"); assert rc == 1 and "FORMAT" in out and (pj2 / "AGENTS.md").read_text(encoding="utf-8") == newer
(pj2 / "AGENTS.md").write_text(keep, encoding="utf-8")

# 9. rendering is deterministic: nothing changes on a repeated sync (no timestamps in committed files)
rc, out = run(alice, "sync"); assert rc == 0
files = [agp, pj / ".agentctx/viz.html", *pdir.glob("*.md")]
b1 = [f.read_bytes() for f in files]
rc, out = run(alice, "sync"); assert rc == 0 and [f.read_bytes() for f in files] == b1, "sync is idempotent byte for byte"

# 10. data-repo schema: an old repo stays schema 1 until `migrate`; a newer one is refused; an empty one is current
cfg = A.read_config(alice["repo"])
assert cfg["schema"] == 1 and cfg["source"] == sid, "existing repo without agentctx.toml starts at schema 1, source kept"
rc, out = run(alice, "sync"); assert rc == 0 and "schema 1" in out and "agentctx migrate" in out, out
rc, out = run(alice, "lint"); assert "WARN   repo dữ liệu dùng schema 1" in out, out
rc, out = run(alice, "migrate", "--dry-run"); assert rc == 0 and A.read_config(alice["repo"])["schema"] == 1, "dry-run writes nothing"
rc, out = run(alice, "migrate"); assert rc == 0 and A.read_config(alice["repo"]) == {"schema": A.SCHEMA, "source": sid}, out
rc, out = run(alice, "sync"); assert rc == 0 and "schema" not in out, "no warning once migrated"
assert run(alice, "migrate")[1].startswith(f"schema {A.SCHEMA}: không cần migrate")
(tmp / "fresh").mkdir()
assert A.data_schema(tmp / "fresh") == A.SCHEMA, "a repo with no layers yet is current"
before = snapshot()
A.write_config(bob["repo"], {"schema": A.SCHEMA + 1, "source": bsid})
rc, out = run(bob, "sync", "--takeover"); assert rc == 1 and f"schema {A.SCHEMA + 1}" in out and snapshot() == before, "newer schema refused, nothing written"
rc, out = run(bob, "migrate"); assert rc == 1 or "cập nhật agentctx" in out
A.write_config(bob["repo"], {"schema": A.SCHEMA, "source": bsid})

# 11. versioning: VERSION matches CHANGELOG, breaking rule, update notice (cached, daily, quiet offline), changelog output
import re, time
secs = A.changelog_sections((Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8"))
assert re.fullmatch(r"\d+\.\d+\.\d+", A.VERSION) and secs[0][0] == A.VERSION, "CHANGELOG top entry is VERSION"
assert A.breaking("0.2.0", "0.3.0") and not A.breaking("0.2.0", "0.2.1") and A.breaking("0.9.0", "1.0.0") and not A.breaking("1.2.0", "1.3.0")
os.environ.pop("AGENTCTX_NO_UPDATE_CHECK")
calls, real_latest = [], A.latest_tag
A.latest_tag = lambda: (calls.append(1), "9.9.9")[1]
state, prof0 = {}, {}
note = A.update_notice(prof0, state)
assert "9.9.9" in note and "BREAKING" in note and "agentctx changelog" in note, note
assert A.update_notice(prof0, state) == note and len(calls) == 1, "checked once, then cached"
state["_update"]["checked"] -= 25 * 3600
A.update_notice(prof0, state); assert len(calls) == 2, "asks again after a day"
assert A.update_notice({"update_check": False}, {}) is None, "profile opt-out"
os.environ["AGENTCTX_NO_UPDATE_CHECK"] = "1"
assert A.update_notice(prof0, {}) is None, "env opt-out"
os.environ.pop("AGENTCTX_NO_UPDATE_CHECK")
A.latest_tag = lambda: None
off = {}
assert A.update_notice(prof0, off) is None and off["_update"]["latest"] is None, "offline: silent, retry later"
assert off["_update"]["checked"] < time.time() - A.UPDATE_TTL + 3700, "offline retry is within the hour, not a day"
A.latest_tag = lambda: A.VERSION
assert A.update_notice(prof0, {}) is None, "same version: nothing to say"
A.latest_tag = real_latest
os.environ["AGENTCTX_NO_UPDATE_CHECK"] = "1"
text = "## 0.3.0 — d\n- nice thing\n- BREAKING: big change\n\n## 0.2.0 — d\n- old\n"
out = A.render_changelog(text, "0.2.0")
assert out.startswith("## 0.3.0") and out.index("BREAKING") < out.index("nice thing") and "old" not in out, "BREAKING lines first, only newer sections"
A.fetch_tags = lambda: None
rc, out = run(alice, "changelog", "--since", "0.1.0"); assert rc == 0 and "## 0.2.0" in out and out.index("BREAKING:") < out.index("Thêm trục"), out
rc, out = run(alice, "changelog"); assert "Không có mục nào mới hơn" in out
rc, out = run(alice, "status"); assert f"agentctx {A.VERSION}" in out, out
try:
    A.main(["--version"])
except SystemExit as e:
    assert e.code == 0

os.environ["AGENTCTX_PROFILE"], os.environ["AGENTCTX_HOME"] = str(tmp / "profile.toml"), str(tmp / "home/.agentctx")
A.HOME = tmp / "home"

# 12. init (máy mới), shim, hooks merge
import io as _io
os.environ["AGENTCTX_PROFILE"] = str(tmp / "new/profile.toml")
os.environ["AGENTCTX_HOME"] = str(tmp / "new/home")
A.HOME = nh = tmp / "new/hhome"
nrepo = tmp / "new/data"
def init(*args):
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try: rc = A.main(["init", *args])
        except SystemExit as e: rc = e.code
    return rc, buf.getvalue()
rc, out = init(); assert rc == 2 and "--repo" in out, "no repo: asks, writes nothing"
rc, out = init("--repo", str(nrepo)); assert rc == 2 and "--create" in out and not nrepo.exists(), out
rc, out = init("--repo", str(A.REPO)); assert rc == 2, "tool repo is public: refuse"
rc, out = init("--repo", str(nrepo), "--create", "--user", "me", "--machine", "my-pc", "--network", "home", "--dry-run")
assert rc == 0 and "[dry]" in out and not nrepo.exists() and not (tmp / "new/profile.toml").exists() and not (nh / ".local").exists(), out
rc, out = init("--repo", str(nrepo), "--create", "--user", "me", "--machine", "my-pc", "--network", "home", "--agents", "claude", "--hooks")
assert rc == 0, out
assert (nrepo / "layers/users/me/machines/my-pc/memories/.gitkeep").exists() and (nrepo / ".git").exists()
nprof = A.tomllib.loads((tmp / "new/profile.toml").read_text())
assert nprof["machine"] == "my-pc" and nprof["networks"] == ["home"] and nprof["hooks"] is True and nprof["shared"] == [A.REPO.as_posix()], nprof
assert (nh / ".claude/CLAUDE.md").exists() and (nh / ".local/bin/agentctx").exists(), "sync ran, shim written"
assert "agentctx-shim" in (nh / ".local/bin/agentctx").read_text()
cfg = json.loads((nh / ".claude/settings.json").read_text())
assert len(cfg["hooks"]["PreCompact"]) == 1, "global PreCompact hook merged"
rc, out = init("--repo", str(nrepo)); assert rc == 2 and "đã init" in out, "second init refuses"
pf = tmp / "new/profile.toml"; pf.write_text(pf.read_text() + 'scan = ["x"]\nstrict_env = false\n')
mem = nrepo / "layers/users/me/machines/my-pc/memories"
(mem / ".gitkeep").unlink(); (mem / "k.md").write_text("---\nname: k\ndescription: d\ntype: user\n---\nf")
rc, out = init("--repo", str(nrepo), "--user", "me", "--machine", "my-pc", "--agents", "claude", "--force"); assert rc == 0, out
p2 = A.tomllib.loads(pf.read_text()); assert p2["scan"] == ["x"] and p2["strict_env"] is False and p2["hooks"] is True, "--force keeps foreign keys and hooks"
assert not (mem / ".gitkeep").exists(), "no .gitkeep when the layer already exists"
(mem / "k.md").unlink()
st = nh / ".claude/settings.json"
def hsync(dry=False):
    prof = A.load_profile(); state = A.load_state(); msgs = []
    ok = A.sync_hooks(prof["repo"], prof["layers"], st, state, dry, msgs.append)
    if not dry: A.save_state(state)
    return ok, msgs
ok, msgs = hsync(); assert ok and not msgs, "re-merge is a no-op"
cfg["hooks"]["Stop"] = [{"hooks": [{"type": "command", "command": "echo mine"}]}]
st.write_text(json.dumps(cfg)); hsync()
assert json.loads(st.read_text())["hooks"]["Stop"][0]["hooks"][0]["command"] == "echo mine", "user hook untouched"
(A.REPO / "layers/global/hooks/precompact-propose-memory.json").rename(tmp / "hook.bak")
try:
    ok, msgs = hsync(); c2 = json.loads(st.read_text())
    assert "PreCompact" not in c2["hooks"] and c2["hooks"]["Stop"], "removed hook gone, user hook stays"
    assert (nh / ".claude/settings.json.agentctx.bak").exists()
finally:
    (tmp / "hook.bak").rename(A.REPO / "layers/global/hooks/precompact-propose-memory.json")
st.write_text("{not json")
ok, msgs = hsync(); assert not ok and st.read_text() == "{not json", "invalid settings.json: refuse, untouched"
real_which = A.shutil.which
A.shutil.which = lambda n: None if n == "uv" else real_which(n)
assert 'agentctx.py' in list(A.shim_files(nh / "b").values())[0] and "uv run" not in list(A.shim_files(nh / "b").values())[0], "no uv: falls back to python"
A.shutil.which = real_which
os.environ["AGENTCTX_PROFILE"], os.environ["AGENTCTX_HOME"] = str(tmp / "profile.toml"), str(tmp / "home/.agentctx")
A.HOME = tmp / "home"


# Codex hook is separately opt-in, scoped to CODEX_HOME, and dry-run is read-only.
codex_path = Path(os.environ["CODEX_HOME"]) / "hooks.json"
pf = Path(os.environ["AGENTCTX_PROFILE"])
prev_profile = pf.read_text()
assert A.main(["sync", "--agent", "codex"]) == 0 and not codex_path.exists()
pf.write_text(prev_profile + "\ncodex_hooks = true\n")
codex_path.parent.mkdir(parents=True, exist_ok=True)
mine = {"matcher": "startup", "hooks": [{"type": "command", "command": "echo mine"}]}
before = json.dumps({"description": "my config", "hooks": {"SessionStart": [mine], "Stop": [mine]}})
codex_path.write_text(before)
assert A.main(["sync", "--agent", "codex", "--dry-run"]) == 0 and codex_path.read_text() == before
assert A.main(["sync", "--agent", "codex"]) == 0
after = codex_path.read_text()
hook = A.codex_reminder_entry()
cfg = json.loads(after)
assert cfg["description"] == "my config" and cfg["hooks"]["Stop"] == [mine]
assert cfg["hooks"]["SessionStart"] == [mine, hook]
assert codex_path.with_name("hooks.json.agentctx.bak").read_text() == before
assert A.main(["sync", "--agent", "codex"]) == 0 and codex_path.read_text() == after
if os.name != "nt":
    output = subprocess.check_output(["/bin/sh", "-c", hook["hooks"][0]["command"]], text=True)
    assert json.loads(output)["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "compact" in hook["matcher"] and "does not authorize" in output
pf.write_text(prev_profile)
assert A.main(["sync", "--agent", "codex"]) == 0
assert json.loads(codex_path.read_text())["hooks"]["SessionStart"] == [mine]
codex_path.write_text(json.dumps({"hooks": {"SessionStart": [mine, hook]}}))
pf.write_text(prev_profile + "\ncodex_hooks = true\n")
assert A.main(["sync", "--agent", "codex"]) == 0  # existing identical hook is not claimed
pf.write_text(prev_profile)
assert A.main(["sync", "--agent", "codex"]) == 0
assert json.loads(codex_path.read_text())["hooks"]["SessionStart"] == [mine, hook]
customized = {**hook, "matcher": "compact"}
codex_path.write_text(json.dumps({"hooks": {"SessionStart": [mine, customized]}}))
pf.write_text(prev_profile + "\ncodex_hooks = true\n")
assert A.main(["sync", "--agent", "codex"]) == 0
assert json.loads(codex_path.read_text())["hooks"]["SessionStart"] == [mine, customized]
codex_path.write_text("{not JSON")
pf.write_text(prev_profile + "\ncodex_hooks = true\n")
assert A.main(["sync", "--agent", "codex"]) == 1 and codex_path.read_text() == "{not JSON"
if os.name != "nt":
    dotfiles_cfg = tmp / "dotfiles-hooks.json"
    dotfiles_cfg.write_text(before)
    codex_path.unlink()
    codex_path.symlink_to(dotfiles_cfg)
    for dry_flag in ([], ["--dry-run"]):
        assert A.main(["sync", "--agent", "codex", *dry_flag]) == 1
        assert codex_path.is_symlink() and dotfiles_cfg.read_text() == before
    dotfiles_cfg.unlink()
    assert A.main(["sync", "--agent", "codex"]) == 1
    assert codex_path.is_symlink() and not dotfiles_cfg.exists()
pf.write_text(prev_profile)

print("ok")
