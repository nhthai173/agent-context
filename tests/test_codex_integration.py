"""Offline integration test using the agentctx CLI and an installed Codex app-server."""
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

CLI = Path(__file__).resolve().parents[1] / "agentctx.py"
CODEX = sys.argv[1] if len(sys.argv) > 1 else "codex"


def inspect_hook(project, env):
    with subprocess.Popen(
        [CODEX, "app-server"], cwd=project, env=env, stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8",
    ) as server:
        lines = Queue()
        Thread(target=lambda: [lines.put(line) for line in server.stdout], daemon=True).start()

        def send(method, params=None, request_id=None):
            req = {"jsonrpc": "2.0", "method": method}
            if params is not None:
                req["params"] = params
            if request_id is not None:
                req["id"] = request_id
            server.stdin.write(json.dumps(req) + "\n")
            server.stdin.flush()
            if request_id is not None:
                try:
                    while True:
                        msg = json.loads(lines.get(timeout=25))
                        if msg.get("id") == request_id:
                            assert "result" in msg, msg
                            return msg["result"]
                except Empty:
                    raise AssertionError(f"no response to {method}") from None

        try:
            send("initialize", {"clientInfo": {"name": "agentctx-test", "version": "1"},
                                "capabilities": {"experimentalApi": True}}, 1)
            send("initialized")
            result = send("hooks/list", {"cwds": [str(project)]}, 2)
            data = json.dumps(result)
            assert "sessionStart" in data and "startup|resume|compact" in data and "untrusted" in data, result
            assert '"errors": []' in data and '"warnings": []' in data, result
        finally:
            server.terminate()
    print("Codex lists the generated untrusted SessionStart hook without errors or warnings")


with TemporaryDirectory(prefix="agentctx e2e ") as temp:
    root = Path(temp).resolve()
    home, codex, data, workspace = (root / d for d in ("home", "custom codex", "data", "workspace"))
    project, profile, state = workspace / "clone", root / "profile.toml", home / ".agentctx"
    for path in (home, data, project):
        path.mkdir(parents=True)
    conf = (f'repo = {json.dumps(data.as_posix())}\nuser = "tester"\nmachine = "test-machine"\n'
            f'agents = ["codex"]\nscan = [{json.dumps(workspace.as_posix())}]\nhooks = true\n')
    profile.write_text(conf, encoding="utf-8")
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(codex),
               AGENTCTX_PROFILE=str(profile), AGENTCTX_HOME=str(state), PYTHONUTF8="1",
               AGENTCTX_NO_UPDATE_CHECK="1", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
               GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid")

    def run(args, cwd=project, allowed=0):
        proc = subprocess.run(args, cwd=cwd, env=env, capture_output=True, encoding="utf-8", timeout=30)
        assert proc.returncode == allowed, (args, proc.stdout, proc.stderr)
        return proc.stdout, proc.stderr

    def git(cwd, *args):
        return run(["git", *args], cwd=cwd)[0].strip()

    def agent(*args, allowed=0):
        return run([sys.executable, str(CLI), *args], allowed=allowed)

    for path in (data, project):
        git(path, "init", "-q")
        git(path, "commit", "-q", "--allow-empty", "-m", "fixture")
    git(project, "remote", "add", "origin", "https://github.com/example/fixture.git")
    project_layer = "users/tester/projects/fixture"
    reg = data / "layers" / project_layer / "project.toml"
    reg.parent.mkdir(parents=True)
    reg.write_text('remote = "git@github.com:example/fixture.git"\n', encoding="utf-8")
    (data / "unrelated.txt").write_text("keep staged", encoding="utf-8")
    git(data, "add", "unrelated.txt")
    for slug, layer, fact in (
        ("user-fact", "users/tester", "Prefer compact explanations."),
        ("machine-fact", "users/tester/machines/test-machine", "This machine uses a mounting tool."),
        ("project-fact", project_layer, "Enclosure clearance is six millimetres."),
    ):
        out, _ = agent("remember", "--new", "--name", slug, "--to", layer,
                       "--type", "reference", "--reason", "integration test", fact)
        assert "sync ok" in out
        relative = f"layers/{layer}/memories/{slug}.md"
        assert git(data, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD") == relative
        assert git(data, "diff", "--name-only", "--cached") == "unrelated.txt"
        assert (data / relative).is_file()
        path = f"{layer}/{slug}.md"
        if layer == project_layer:
            assert f"](.agentctx/memories/{path})" in (project / "AGENTS.md").read_text(encoding="utf-8")
            assert (project / ".agentctx/memories" / path).is_file()
            assert path not in (codex / "AGENTS.md").read_text(encoding="utf-8")
        else:
            assert f"]({path})" in (codex / "AGENTS.md").read_text(encoding="utf-8")
            assert (state / "rendered/memories" / path).is_file()
    head = git(data, "rev-parse", "HEAD")
    for bad in ("users/typo", "Users/tester", r"users\tester"):
        _, error = agent("remember", "--new", "--to", bad, "--type", "reference",
                         "--reason", "integration test", "Should not write.", allowed=1)
        assert "layer memory không hợp lệ" in error
    assert git(data, "rev-parse", "HEAD") == head and not list((data / "inbox").glob("*.md"))
    print("Memory layers, commits, staged changes and rendered paths verified")

    hooks = codex / "hooks.json"
    assert not hooks.exists()
    existing = '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo existing"}]}]}}'
    hooks.write_text(existing, encoding="utf-8")
    profile.write_text(conf + "codex_hooks = true\n", encoding="utf-8")
    agent("sync", "--agent", "codex", "--dry-run")
    assert hooks.read_text(encoding="utf-8") == existing
    agent("sync", "--agent", "codex")
    after = hooks.read_text(encoding="utf-8")
    handler = json.loads(after)["hooks"]["SessionStart"][0]["hooks"][0]
    shell = (["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", handler["commandWindows"]]
             if os.name == "nt" else ["/bin/sh", "-c", handler["command"]])
    output = json.loads(run(shell)[0])
    assert output["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "does not authorize" in output["hookSpecificOutput"]["additionalContext"]
    assert hooks.with_name("hooks.json.agentctx.bak").read_text(encoding="utf-8") == existing
    agent("sync", "--agent", "codex")
    assert hooks.read_text(encoding="utf-8") == after
    inspect_hook(project, env)
    profile.write_text(conf, encoding="utf-8")
    agent("sync", "--agent", "codex")
    assert json.loads(hooks.read_text(encoding="utf-8")) == json.loads(existing)
    print("Opt-in, dry-run, hook output, backup, idempotence and removal verified")
