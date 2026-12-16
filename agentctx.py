#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.11"
# ///
"""agentctx: sync instructions/skills/memories from layers into coding agents. Stdlib only."""
import contextlib, getpass, io, argparse, hashlib, json, math, os, platform, re, shutil, socket, subprocess, sys, tempfile, time, tomllib, unicodedata, uuid
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent
HOME = Path.home()
BEGIN_TAG = "<!-- agentctx:begin"
BEGIN_NOTE = "(sinh bởi agentctx, github.com/nhthai173/agent-context; đừng sửa tay, sửa trong repo dữ liệu rồi sync) -->"
END = "<!-- agentctx:end -->"
BLOCK_RE = re.compile(re.escape(BEGIN_TAG) + r"[^\n]*-->.*?" + re.escape(END), re.S)
FORMAT = 1  # đổi khi hình dạng file sinh ra đổi; tool cũ không ghi đè block có format cao hơn
VERSION = "0.2.2"  # semver; trước 1.0, tăng minor = có thay đổi gây gián đoạn. Mục đầu của CHANGELOG.md khớp số này
UPDATE_TTL = 24 * 3600  # kiểm tra bản mới tối đa một lần một ngày
CONFIG_FILE = "agentctx.toml"  # trong repo dữ liệu: schema + source (id ngẫu nhiên của nguồn); commit để mọi máy của bạn dùng chung
SCHEMA = 2      # cấu trúc repo dữ liệu (layer, field frontmatter, project.toml); xem README "Phiên bản"
MIN_SCHEMA = 1  # cũ hơn thì tool này không đọc được (schema 1 = repo chưa có agentctx.toml)
MARK = ".agentctx"
PROJ_MEM = Path(".agentctx/memories")  # committed copy of memories inside a project repo
SECRET_RE = re.compile(
    r"(password|passwd|token|secret|api[_-]?key)\s*[:=]\s*(?![\"'`]?([$<]|(?-i:[A-Z_]{3,})`))\S{4,}"  # $VAR, <placeholder>, `ENV_NAME` are references
    r"|-----BEGIN [A-Z ]*PRIVATE KEY"
    r"|\b(sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16})\b", re.I)

# Execution-environment axis: facts tied to ONE machine (paths, "this Mac") or ONE network (private IPs)
# must say so. Shared layers are committed/read by other machines, people and cloud agents.
DEICTIC_RE = re.compile(r"\b(?:this|my) (?:mac|macbook|laptop|machine|pc)\b|\bon the mac\b|\b(?:máy|mac) này\b", re.I)
HOME_PATH_RE = re.compile(r"(?<![\w.])/Users/[A-Za-z][\w.-]*|(?i:\b[a-z]:\\users\\)|%USERPROFILE%|~/(?:Desktop|Documents|Downloads)\b")
PRIVATE_IP_RE = re.compile(r"\b(?:192\.168\.\d{1,3}|10\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3})\.(?:\d{1,3}|x)\b")


def codex_home():
    return Path(os.environ.get("CODEX_HOME", HOME / ".codex"))


# ponytail: adapters are plain data; a new agent = a new entry. project_skills None = unsupported.
ADAPTERS = {
    "claude": dict(
        instr=lambda: HOME / ".claude/CLAUDE.md", skills=lambda: HOME / ".claude/skills",
        settings=lambda: HOME / ".claude/settings.json",
        proj_instr="CLAUDE.md", proj_skills=".claude/skills", limit=None),
    "codex": dict(
        # Codex scans user skills in ~/.agents/skills; ~/.codex/skills is where older agentctx put them
        instr=lambda: codex_home() / "AGENTS.md", skills=lambda: HOME / ".agents/skills",
        legacy_skills=lambda: codex_home() / "skills",
        proj_instr="AGENTS.md", proj_skills=None, limit=32 * 1024),
}

# ---------- parsing ----------

def parse_md(path):
    """-> (meta dict, body). Minimal frontmatter: `key: value`, `key: [a, b]`."""
    text = Path(path).read_text(encoding="utf-8").replace("\r\n", "\n")
    meta, body = {}, text
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            if ":" not in line or line.startswith((" ", "#")):
                continue
            k, v = line.split(":", 1)
            v = re.sub(r"\s+#.*$", "", v).strip()
            if v.startswith("[") and v.endswith("]"):
                v = [x.strip() for x in v[1:-1].split(",") if x.strip()]
            if isinstance(v, str) and len(v) > 1 and v[0] == v[-1] == '"':
                v = v[1:-1].replace('\\"', '"')  # YAML double-quoted scalar
            meta[k.strip()] = v.strip("\"'").replace('\\"', '"') if isinstance(v, str) else v
    return meta, body.strip()


def dump_md(meta, body):
    lines = ["---"]
    for k, v in meta.items():
        lines.append(f"{k}: [{', '.join(v)}]" if isinstance(v, list) else f"{k}: {v}")
    lines.append("---")
    return "\n".join(lines) + "\n\n" + body.strip() + "\n"


def fold(text):
    """Bỏ dấu tiếng Việt: 'Đường trên' -> 'duong tren' (NFKD không tách được đ)."""
    t = unicodedata.normalize("NFKD", text.lower().replace("đ", "d").replace("Đ", "d"))
    return "".join(c for c in t if not unicodedata.combining(c))


def slugify(text, existing):
    base = re.sub(r"[^a-z0-9]+", "-", fold(text))[:40].strip("-") or "memory"
    slug, i = base, 2
    while slug in existing:
        slug, i = f"{base}-{i}", i + 1
    return slug


def existing_slugs(repo):
    """Dedup key is the memory's `name:` field, not the filename — a memory can be
    approved under a filename that differs from its slug (git mv by hand, etc)."""
    files = list(repo.glob("inbox/*.md")) + list(repo.glob("layers/**/memories/*.md"))
    out = set()
    for f in files:
        meta, _ = parse_md(f)
        out.add(meta.get("name", f.stem))
    return out


def suggest_scope(meta, body, prof):
    """§5.2 heuristic: suggestion only, người duyệt quyết định cuối cùng."""
    text = f"{body} {meta.get('description', '')}".lower()
    if DEICTIC_RE.search(f"{body} {meta.get('description', '')}"):
        return prof["machine_layer"]
    personal_kw = ("~/", "mình thích", "tôi thích", "máy cá nhân", "account cá nhân")
    if meta.get("type") == "user" or any(k in text for k in personal_kw):
        return f"users/{meta.get('author', prof['user'])}"
    for pr in projects(prof["repo"]):
        if pr["name"].lower() in text:
            return pr["layer"]
    if "mọi team" in text or "mọi project" in text:
        return "global"
    return f"teams/{prof['teams'][0]}" if prof["teams"] else "global"


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()[:16]


def dir_hash(d):
    h = hashlib.sha256()
    for p in sorted(x for x in Path(d).rglob("*") if x.is_file() and x.name != MARK):
        h.update(str(p.relative_to(d)).replace("\\", "/").encode() + p.read_bytes())
    return h.hexdigest()[:16]

# ---------- profile / layers ----------

SHARED = []  # filled by load_profile; searched before the main repo so the main repo wins on same name
ENV_STRICT = [True]  # profile `strict_env = false` turns env lint errors into warnings (migration period)


def layer_dirs(repo, layer, kind):
    return [r / "layers" / layer / kind for r in (*SHARED, repo)]

def profile_path():
    return Path(os.environ.get("AGENTCTX_PROFILE", HOME / ".agentctx/profile.toml"))


def default_machine():
    return re.sub(r"[^a-z0-9._-]+", "-", socket.gethostname().split(".")[0].lower())


def load_profile():
    p = profile_path()
    if not p.exists():
        sys.exit(f"thiếu profile: {p} (xem README)")
    prof = tomllib.loads(p.read_text(encoding="utf-8"))
    raw = set(prof)
    prof["repo"] = Path(os.path.expanduser(prof.get("repo", REPO))).resolve()
    # shared = read-only repos with extra layers (instructions/skills); prof["repo"] stays the only one written to.
    prof["shared"] = [Path(os.path.expanduser(p)).resolve() for p in prof.get("shared", [])]
    SHARED[:] = [p for p in prof["shared"] if p != prof["repo"]]
    prof.setdefault("agents", list(ADAPTERS))
    prof.setdefault("teams", [])
    prof.setdefault("scan", [])
    prof.setdefault("user", os.environ.get("USER", "me"))
    prof.setdefault("machine", default_machine())
    prof.setdefault("networks", [])  # tên các mạng máy này hay ở (home, office...), chỉ để hiện trong header
    ENV_STRICT[0] = prof.setdefault("strict_env", True)  # false = lỗi máy/đường dẫn của lint chỉ cảnh báo, sync không dừng
    prof.setdefault("hooks", False)  # true = sync merge layers/*/hooks/*.json vào ~/.claude/settings.json (chạy lệnh tự động: chỉ bật khi tin repo)
    prof.setdefault("codex_hooks", False)  # riêng với hooks của Claude, không tự bật khi nâng cấp
    prof.setdefault("write_user_level", True)  # false = chỉ đọc, không ghi vào ~/.claude, ~/.codex
    # User-level files get only global + me; team instructions/memories go into the team's repos.
    # The machine layer comes last (narrowest wins) and only ever lands in user-level files, never in project files.
    prof["machine_explicit"] = "machine" in raw
    prof["machine_layer"] = f"users/{prof['user']}/machines/{prof['machine']}"
    prof["layers"] = ["global", f"users/{prof['user']}", prof["machine_layer"]]
    # Skills load on demand (only the description sits in context), and Codex has no project
    # skills dir, so the teams' skills stay user-level.
    prof["skill_layers"] = ["global", *(f"teams/{t}" for t in prof["teams"]), f"users/{prof['user']}", prof["machine_layer"]]
    return prof

# ---------- projects: identity = git remote, owner = folder it sits under ----------

def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v.split("-")[0])[:3])


def breaking(cur, new):
    """Before 1.0 a minor bump is breaking; from 1.0 a major bump is."""
    c, n = vtuple(cur), vtuple(new)
    return n[0] > c[0] or (n[0] == c[0] == 0 and n[1] > c[1])


def latest_tag():
    """Newest vX.Y.Z tag on the tool repo's origin, or None (offline, no origin, no tags). Never prompts, 3s limit."""
    url = git(REPO, "remote", "get-url", "origin")
    if not url:
        return None
    try:
        r = subprocess.run(["git", "-C", str(REPO), "ls-remote", "--tags", "--refs", url], capture_output=True, text=True,
                           timeout=3, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    tags = re.findall(r"refs/tags/v(\d+\.\d+\.\d+)\s*$", r.stdout, re.M) if r.returncode == 0 else []
    return max(tags, key=vtuple) if tags else None


def update_notice(prof, state):
    """One line when a newer tagged release exists. Checks at most once a day (cached in state), silent when offline
    or disabled (`update_check = false` in the profile, or AGENTCTX_NO_UPDATE_CHECK=1). Never pulls or runs anything."""
    if prof.get("update_check", True) is False or os.environ.get("AGENTCTX_NO_UPDATE_CHECK"):
        return None
    cache = state.get("_update") or {}
    now = time.time()
    if now - cache.get("checked", 0) >= UPDATE_TTL:
        latest = latest_tag()  # failure (offline): ask again in an hour and keep what we knew
        cache = state["_update"] = dict(checked=now if latest else now - UPDATE_TTL + 3600, latest=latest or cache.get("latest"))
    latest = cache.get("latest")
    if latest and vtuple(latest) > vtuple(VERSION):
        flag = ", có BREAKING" if breaking(VERSION, latest) else ""
        return f"agentctx {latest} có bản mới (đang dùng {VERSION}{flag}): xem `agentctx changelog`"


def changelog_sections(text):
    """[(version, [lines])] from '## X.Y.Z' headings."""
    out = []
    for line in text.splitlines():
        m = re.match(r"##\s+v?(\d+\.\d+\.\d+)", line)
        if m:
            out.append((m.group(1), []))
        elif out:
            out[-1][1].append(line)
    return out


def render_changelog(text, since):
    """Sections newer than `since`, each with its BREAKING lines first."""
    out = []
    for v, lines in changelog_sections(text):
        if vtuple(v) > vtuple(since):
            lines = [l for l in lines if l.strip()]
            out.append(f"## {v}\n" + "\n".join([*(l for l in lines if "BREAKING:" in l), *(l for l in lines if "BREAKING:" not in l)]))
    return "\n\n".join(out)


def fetch_tags():
    try:
        subprocess.run(["git", "-C", str(REPO), "fetch", "--tags", "--quiet"], capture_output=True, timeout=15,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.TimeoutExpired):
        pass


def cmd_changelog(a):
    """Changelog entries newer than --since (default: the running version), read from the newest fetched tag."""
    fetch_tags()
    tags = [t[1:] for t in git(REPO, "tag", "--list", "v*").split() if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    newest = max(tags, key=vtuple) if tags else None
    text = git(REPO, "show", f"v{newest}:CHANGELOG.md") if newest and vtuple(newest) > vtuple(VERSION) else ""
    if not text and (REPO / "CHANGELOG.md").exists():
        text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    out = render_changelog(text, a.since or VERSION)
    print(out or f"Không có mục nào mới hơn {a.since or VERSION}.")
    return 0


def read_config(repo):
    f = repo / CONFIG_FILE
    return tomllib.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def write_config(repo, cfg):
    order = sorted(cfg, key=lambda k: (k != "schema", k))  # schema đứng đầu
    (repo / CONFIG_FILE).write_text("".join(f"{k} = {json.dumps(cfg[k])}\n" for k in order), encoding="utf-8", newline="\n")


def data_schema(repo):
    """Schema of the data repo. No agentctx.toml: an existing repo is schema 1 (it predates the file), an empty one is current."""
    cfg = read_config(repo)
    if "schema" in cfg:
        return int(cfg["schema"])
    return 1 if (repo / "layers").exists() else SCHEMA


def schema_problem(repo):
    """ERROR when the tool cannot read the data repo, WARN when it can but a migration is pending, else None."""
    s = data_schema(repo)
    if s > SCHEMA:
        return f"ERROR  repo dữ liệu dùng schema {s}, tool này chỉ hiểu tới {SCHEMA}: cập nhật agentctx"
    if s < MIN_SCHEMA:
        return f"ERROR  repo dữ liệu dùng schema {s}, tool này chỉ đọc được từ {MIN_SCHEMA}: dùng bản agentctx cũ hơn để migrate"
    if s < SCHEMA:
        return f"WARN   repo dữ liệu dùng schema {s}, tool dùng {SCHEMA}: chạy `agentctx migrate` (xem docs/MIGRATION.md)"


def source_id(prof, create=False):
    """Opaque id of the data repo that writes generated files. Random (not a hash of the repo URL, which a
    guesser could confirm) and stored in agentctx.toml so all your machines share it. create=False never writes."""
    if prof.get("source"):
        return str(prof["source"])
    cfg = read_config(prof["repo"])
    if cfg.get("source"):
        return str(cfg["source"])
    if not create:
        return "pending"
    cfg["source"] = uuid.uuid4().hex[:12]
    cfg.setdefault("schema", data_schema(prof["repo"]))  # an old repo stays schema 1 until `migrate`
    write_config(prof["repo"], cfg)
    print(f"note   tạo {prof['repo'] / CONFIG_FILE}: commit file này vào repo dữ liệu để các máy khác của bạn dùng cùng nguồn")
    return cfg["source"]


def git(path, *args):
    r = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def norm_remote(url):
    """git@github.com:A/b.git, https://github.com/A/b/ -> github.com/a/b"""
    u = re.sub(r"^[a-z+]+://", "", url.strip().lower())
    u = re.sub(r"^[^@/]*@", "", u).replace(":", "/", 1)
    return u.rstrip("/").removesuffix(".git")


def project_id(path):
    """-> (remote, repo dir name), identical for every clone/worktree of a repo; None if not a repo.
    ponytail: remote = origin only; no remote -> match by the main checkout's dir name."""
    common = git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        return None
    remote = git(path, "remote", "get-url", "origin")
    return norm_remote(remote) if remote else "", Path(common).parent.name


def projects(repo):
    """Registry: layers/{teams,users}/<owner>/projects/<name>/project.toml (`remote = "..."`)."""
    out = []
    for f in sorted(repo.glob("layers/*/*/projects/*/project.toml")):
        meta = tomllib.loads(f.read_text(encoding="utf-8"))
        layer = f.parent.relative_to(repo / "layers").as_posix()
        out.append(dict(layer=layer, owner=layer.split("/projects/")[0], name=f.parent.name,
                        remote=norm_remote(meta["remote"]) if meta.get("remote") else ""))
    return out


def match_project(projs, pid):
    if pid:
        for p in projs:
            if (p["remote"] and p["remote"] == pid[0]) or (not p["remote"] and p["name"] == pid[1]):
                return p


def scan_repos(prof):
    """Git checkouts in cwd + `scan` roots (2 levels deep). Worktrees are skipped unless they're
    the cwd: they get the committed files through git anyway."""
    cwd = Path.cwd()
    cands = [cwd]
    for root in prof["scan"]:
        r = Path(os.path.expanduser(root))
        cands += [g.parent for pat in (".git", "*/.git", "*/*/.git") for g in r.glob(pat)]
    seen = set()
    for c in cands:
        top = git(c, "rev-parse", "--show-toplevel")
        if top and top not in seen and (c == cwd or (Path(top) / ".git").is_dir()):
            seen.add(top)
            yield Path(top)


def checkouts(prof):
    projs = projects(prof["repo"])
    if not projs:
        return []
    return [(p, top) for top in scan_repos(prof) if (p := match_project(projs, project_id(top)))]


def state_path():
    return Path(os.environ.get("AGENTCTX_HOME", HOME / ".agentctx")) / "state.json"


def load_state():
    p = state_path()
    return json.loads(p.read_text()) if p.exists() else {}


def save_state(s):
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(s, indent=1))


def for_agent(meta, agent):
    a = meta.get("agents")
    return not a or agent in a


def layer_instructions(repo, layer, agent):
    items = []
    for f in (f for d in layer_dirs(repo, layer, "instructions") for f in d.glob("*.md")):
        meta, body = parse_md(f)
        if for_agent(meta, agent):
            net = meta.get("network")
            net = f" [network: {', '.join(net) if isinstance(net, list) else net}]" if net else ""
            items.append((int(meta.get("order", 50)), f.name, meta.get("title", f.stem) + net, body))
    return [(t, b) for _, _, t, b in sorted(items)]


def layer_memories(repo, layer):
    out = []
    for f in sorted((repo / "layers" / layer / "memories").glob("*.md")):
        meta, _ = parse_md(f)
        net = meta.get("network")
        net = f"[{', '.join(net) if isinstance(net, list) else net}] " if net else ""
        out.append((meta.get("name", f.stem), net + meta.get("description", ""), f))
    return out


def layer_skills(repo, layer, agent):
    out = {}  # name -> dir; later dir (main repo) overrides shared
    for base in layer_dirs(repo, layer, "skills"):
        for d in sorted(base.glob("*/SKILL.md")):
            meta, _ = parse_md(d)
            if for_agent(meta, agent):
                out[d.parent.name] = d.parent
    return sorted(out.items())

# ---------- rendering ----------

DESC_MAX = 80  # mô tả trong index Shared memories chỉ để nhận diện; chi tiết nằm trong file


def short(desc):
    if len(desc) <= DESC_MAX:
        return desc
    return desc[:DESC_MAX].rsplit(" ", 1)[0].rstrip(",;:—-") + "…"


ENV_RULE = ("IP, đường dẫn và host trong memory thuộc về một máy hoặc một mạng có tên (field `network:`, mô tả `[tên mạng]` trong index, "
            "hoặc layer `machines/`), không mặc định đúng ở đây. Kiểm tra `hostname` và `ipconfig`/`ip route` trước khi dùng; "
            "không ở đúng mạng thì dùng DDNS, VPN hoặc lệnh dò tìm (adb mdns...), đừng đoán. "
            "Đường dẫn dạng `<tên>` là chỗ cần điền: tìm clone theo git remote hoặc hỏi người dùng.")


def env_header(prof):
    """Tells the agent which machine/network it is on, so memories about other machines aren't taken as local truth."""
    osname = {"Darwin": "macOS"}.get(platform.system(), platform.system())
    shell = Path(os.environ.get("SHELL", "")).name  # COMSPEC would say cmd even under PowerShell/bash: leave Windows blank
    lines = [f"- machine: `{prof['machine']}` · os: {osname} {platform.machine()}" + (f" · shell: {shell}" if shell else "")]
    if prof["networks"]:
        lines.append(f"- networks (khai trong profile): {', '.join(prof['networks'])}")
    lines.append(f"- {ENV_RULE}")
    return "## Máy hiện tại\n\n" + "\n".join(lines)


def render_block(repo, layers, agent, rendered_dir, header=None, extras=None):
    """Body of the managed block (write_block wraps it with source/hash). extras: layer -> [(name, desc, filename)]
    of memories in the project repo that this source did not write; they stay indexed."""
    parts, index = ([header] if header else []), []
    for layer in layers:
        for title, body in layer_instructions(repo, layer, agent):
            parts.append(f"## {title}\n\n{body.replace('{{repo}}', repo.as_posix()).replace('{{tool}}', REPO.as_posix())}")
        for name, desc, f in layer_memories(repo, layer):
            index.append(f"- [{name}]({(rendered_dir / layer / f.name).as_posix()}) — {short(desc)}")
        for ename, edesc, efile in (extras or {}).get(layer, ()):
            index.append(f"- [{ename}]({(rendered_dir / layer / efile).as_posix()}) — {short(edesc)} [nguồn khác]")
    if index:
        head = ""
        if rendered_dir.is_absolute():  # ghi base một lần, link còn lại tương đối (đỡ token)
            base = rendered_dir.as_posix() + "/"
            index = [i.replace(f"]({base}", "](") for i in index]
            head = f"Đường dẫn dưới đây tương đối so với `{base}`.\n\n"
        parts.append("## Shared memories\n\n" + head + "\n".join(index))
    return "\n\n".join(parts)


def user_block(repo, layers, agent, rendered, prof):
    """Body cho file user-level, nhưng rỗng khi write_user_level=false (§write_user_level)."""
    return render_block(repo, layers, agent, rendered, env_header(prof)) if prof["write_user_level"] else ""


def copy_memories(repo, layers, rendered_dir, dry):
    if dry:
        return
    for layer in layers:
        dst = rendered_dir / layer
        shutil.rmtree(dst, ignore_errors=True)
        for _, _, f in layer_memories(repo, layer):
            dst.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst / f.name)


def wrap_block(body, source):
    head = f"{BEGIN_TAG} format={FORMAT} source={source} hash={sha(body)} {BEGIN_NOTE}"
    return head + "\n" + (body + "\n" if body else "") + END


def block_info(text):
    """-> dict(source, hash, format, body, raw, span) of the managed block in text, or None. Old blocks have no attrs."""
    m = BLOCK_RE.search(text)
    if not m:
        return None
    raw = m.group(0)
    head, _, rest = raw.partition("\n")
    inner = rest[:len(rest) - len(END)]
    attr = lambda k: (re.search(rf"\b{k}=(\S+)", head) or [None, None])[1]
    return dict(source=attr("source"), hash=attr("hash"), format=int(attr("format") or 0),
                body=inner[:-1] if inner.endswith("\n") else inner, raw=raw, span=m.span())


def block_problem(path, source, state, force, takeover, guard):
    """Why sync must not touch the managed block of this file, or None. Called before anything else is written,
    so a refused project leaves its memories and skills alone too."""
    info = block_info(path.read_text(encoding="utf-8")) if path.exists() else None
    if not info:
        return None
    if info["format"] > FORMAT:
        return f"FORMAT {path} (block do agentctx mới hơn ghi: format {info['format']} > {FORMAT}; cập nhật agentctx)"
    if guard and info["source"] and info["source"] != source and not takeover:
        return (f"OWNER  {path} (block do nguồn {info['source']} ghi, nguồn của bạn là {source}; mỗi project chỉ một người sync. "
                "Người duy trì mới thì chạy sync --takeover)")
    if info["hash"]:
        drift = sha(info["body"]) != info["hash"]  # tự kiểm: không phụ thuộc máy hay người ghi
    else:  # block cũ chưa có hash: dùng hash đã lưu ở máy này
        drift = str(path) in state and sha(info["raw"]) != state[str(path)]
    if drift and not force:
        return f"DRIFT  {path} (block bị sửa tay; chuyển thay đổi vào repo dữ liệu rồi --force)"


def write_block(path, body, source, state, force, takeover, guard, dry, log):
    """Replace the managed block in path. Refuses (see block_problem) instead of overwriting."""
    problem = block_problem(path, source, state, force, takeover, guard)
    if problem:
        log(problem)
        return False
    block = wrap_block(body, source)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    info = block_info(text)
    new = text[:info["span"][0]] + block + text[info["span"][1]:] if info else (text.rstrip("\n") + "\n\n" if text else "") + block + "\n"
    if new == text:
        log(f"ok     {path}")
    else:
        log(f"write  {path}")
        if not dry:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(new, encoding="utf-8", newline="\n")
    state[str(path)] = sha(block)
    return True


def stamp_origin(text, source):
    """Put `origin: <source>` in the frontmatter, leaving every other byte as it was."""
    text = text.replace("\r\n", "\n")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return f"---\norigin: {source}\n---\n" + text
    fm = re.sub(r"(?m)^origin:.*\n?", "", m.group(1)).rstrip("\n")
    return f"---\n{fm}\norigin: {source}\n---\n" + text[m.end():]


def sync_project_memories(repo, layers, root, source, takeover, dry, log):
    """Reconcile <root>/.agentctx/memories with this source's memories without touching anyone else's files.
    Files stamped with our origin are rewritten, or removed once gone from the repo. Files with another origin,
    or none (added by hand / by a teammate's PR), are kept. -> layer -> [(name, desc, filename)] of the kept ones."""
    extras, wrote, removed = {}, 0, 0
    for layer in layers:
        dst = root / PROJ_MEM / layer
        mine = {f.name: f for _, _, f in layer_memories(repo, layer)}
        for f in sorted(dst.glob("*.md")) if dst.is_dir() else []:
            if f.name in mine:
                continue
            meta, _ = parse_md(f)
            if meta.get("origin") == source:
                removed += 1
                if not dry:
                    f.unlink()
            else:
                extras.setdefault(layer, []).append((meta.get("name", f.stem), meta.get("description", ""), f.name))
        for fname, src in mine.items():
            d = dst / fname
            if d.exists():
                meta, _ = parse_md(d)
                if meta.get("origin") and meta["origin"] != source and not takeover:
                    log(f"CONFLICT {d} (của nguồn {meta['origin']}, giữ bản đó; --takeover để ghi đè)")
                    extras.setdefault(layer, []).append((meta.get("name", d.stem), meta.get("description", ""), fname))
                    continue
            text = stamp_origin(src.read_text(encoding="utf-8"), source)
            if not d.exists() or d.read_text(encoding="utf-8").replace("\r\n", "\n") != text:
                wrote += 1
                if not dry:
                    d.parent.mkdir(parents=True, exist_ok=True)
                    d.write_text(text, encoding="utf-8", newline="\n")
    if wrote or removed:
        log(f"memory {root / PROJ_MEM}: {wrote} ghi, {removed} xoá")
    return extras


def foreign_skill(d, source, takeover):
    """Marker of a skill dir written by another source (and we are not taking over)."""
    try:
        msrc = json.loads((d / MARK).read_text()).get("source")
    except (OSError, ValueError):
        return False
    return bool(msrc and source and msrc != source and not takeover)


def sync_skills(skills, dest, label, dry, log, source=None, takeover=False):
    """Copy skills into dest, tagging each with a marker (layer, hash, source); remove stale tagged ones; never
    touch unmarked ones or ones tagged by another source."""
    want = {}
    for name, src, layer in skills:
        want[name] = (src, layer)  # later layer wins
    mark = lambda layer, h: json.dumps({"layer": layer, "hash": h, "source": source})
    for name, (src, layer) in want.items():
        d = dest / name
        h = dir_hash(src)
        if d.is_symlink():  # user linked it to some other source on purpose
            log(f"skip   {d} (symlink)")
            continue
        if d.exists() and not (d / MARK).exists():
            if dir_hash(d) == h:  # identical hand-installed copy: adopt it
                log(f"adopt  {d}")
                if not dry:
                    (d / MARK).write_text(mark(layer, h))
            else:
                log(f"skip   {d} (không do agentctx quản lý)")
            continue
        if (d / MARK).exists() and foreign_skill(d, source, takeover):
            log(f"skip   {d} (của nguồn khác; --takeover để ghi đè)")
            continue
        if (d / MARK).exists() and json.loads((d / MARK).read_text()).get("hash") == h:
            continue
        log(f"skill  {d}")
        if not dry:
            shutil.rmtree(d, ignore_errors=True)
            shutil.copytree(src, d)
            (d / MARK).write_text(mark(layer, h))
    if dest.exists():
        for d in dest.iterdir():
            if not d.is_symlink() and (d / MARK).exists() and d.name not in want and not foreign_skill(d, source, takeover):
                if git(d, "ls-files", "."):  # committed in some repo: that copy is the source, never delete
                    log(f"unmanage {d} (git track, chỉ gỡ marker)")
                    if not dry:
                        (d / MARK).unlink()
                    continue
                log(f"remove {d}")
                if not dry:
                    shutil.rmtree(d)


def project_layers(pr):
    return ([pr["owner"]] if pr["owner"].startswith("teams/") else []) + [pr["layer"]]


def has_content(repo, layers):
    """Anything sync would write into the project repo (team skills stay user-level, so only the last)."""
    return bool(layer_skills(repo, layers[-1], "claude")) or any(
        layer_instructions(repo, l, "codex") or layer_memories(repo, l) for l in layers)


def has_block(path):
    return path.exists() and BEGIN_TAG in path.read_text(encoding="utf-8")


def cmd_sync(a):
    prof, state = load_profile(), load_state()
    repo = prof["repo"]
    sp = schema_problem(repo)
    errs = [i for i in [sp, *lint_issues(repo)] if i and i.startswith("ERROR")]
    if errs:
        print("\n".join(errs) + "\nsync dừng vì lint/schema lỗi", file=sys.stderr)
        return 1
    log = print if not a.dry_run else lambda m: print("[dry] " + m)
    if sp:
        log(sp)
    if w := machine_warning(prof):
        log(w)
    rendered = Path(os.environ.get("AGENTCTX_HOME", HOME / ".agentctx")) / "rendered/memories"
    layers = prof["layers"]
    src = source_id(prof, create=not a.dry_run)
    copy_memories(repo, layers, rendered, a.dry_run)
    rc = 0
    for agent in prof["agents"]:
        if a.agent and agent != a.agent:
            continue
        ad = ADAPTERS[agent]
        body = user_block(repo, layers, agent, rendered, prof)
        size = len(wrap_block(body, src).encode())
        if ad["limit"] and size > ad["limit"]:
            log(f"ERROR  {agent}: block {size}B vượt giới hạn {ad['limit']}B")
            rc = 1
            continue
        rc |= not write_block(ad["instr"](), body, src, state, a.force, getattr(a, "takeover", False), False, a.dry_run, log)
        skills = [(n, p, l) for l in prof["skill_layers"] for n, p in layer_skills(repo, l, agent)]
        sync_skills(skills, ad["skills"](), agent, a.dry_run, log, src, getattr(a, "takeover", False))
        if ad.get("settings") and prof["hooks"] and prof["write_user_level"]:
            rc |= not sync_hooks(repo, layers, ad["settings"](), state, a.dry_run, log)
        if agent == "codex" and prof["write_user_level"]:
            rc |= not sync_codex_hook(codex_home() / "hooks.json", prof["codex_hooks"], state, a.dry_run, log)
        if "legacy_skills" in ad:  # migrate: drop our tagged copies from the old location (unmarked ones stay)
            sync_skills([], ad["legacy_skills"](), agent, a.dry_run, log, src, getattr(a, "takeover", False))
    # Project scope: owning team + project go into the (committed) project files, memories
    # copied into the repo and linked relatively so they resolve on any clone/machine.
    for pr, root in checkouts(prof):
        players = project_layers(pr)
        if not has_content(repo, players) and not has_block(root / "AGENTS.md"):
            log(f"empty  {root} (chưa có nội dung cho {pr['layer']})")
            continue
        problem = block_problem(root / "AGENTS.md", src, state, a.force, getattr(a, "takeover", False), True)
        if problem:  # decide before writing anything: a refused project keeps its memories and skills as they are
            log(problem)
            rc = 1
            continue
        extras = sync_project_memories(repo, players, root, src, getattr(a, "takeover", False), a.dry_run, log)
        write_viz(root, repo, players, a.dry_run)
        body = render_block(repo, players, "codex", PROJ_MEM, "## Môi trường\n\n- " + ENV_RULE, extras)  # agent-neutral content
        rc |= not write_block(root / "AGENTS.md", body, src, state, a.force, getattr(a, "takeover", False), True, a.dry_run, log)
        cl = root / "CLAUDE.md"
        text = cl.read_text(encoding="utf-8") if cl.exists() else ""
        if "@AGENTS.md" not in text:
            log(f"write  {cl} (+@AGENTS.md)")
            if not a.dry_run:
                cl.write_text((text.rstrip("\n") + "\n\n" if text.strip() else "") + "@AGENTS.md\n",
                              encoding="utf-8", newline="\n")
        for agent, ad in ADAPTERS.items():
            if ad["proj_skills"] and agent in prof["agents"]:
                sk = [(n, p, pr["layer"]) for n, p in layer_skills(repo, pr["layer"], agent)]
                sync_skills(sk, root / ad["proj_skills"], agent, a.dry_run, log, src, getattr(a, "takeover", False))
    if note := update_notice(prof, state):
        print(note)
    if not a.dry_run:
        save_state(state)
    return rc


# ---------- hooks: layers/<layer>/hooks/*.json -> ~/.claude/settings.json ----------

def layer_hooks(repo, layers):
    """{event: [entry]} from every hooks/*.json of the user-level layers (global, user, machine; never team/project)."""
    out = {}
    for l in layers:
        for d in layer_dirs(repo, l, "hooks"):
            for f in sorted(d.glob("*.json")) if d.is_dir() else []:
                for event, entries in json.loads(f.read_text(encoding="utf-8")).items():
                    out.setdefault(event, []).extend(entries)
    return out


def hook_cmds(entries):
    return {h["command"] for e in entries for h in e.get("hooks", []) if "command" in h}


def sync_hooks(repo, layers, path, state, dry, log):
    """Idempotent merge. Adds a handler only when no entry already runs the same command, never touches other hooks,
    and removes only handlers it added earlier (state['hooks'] keeps their sha) that left the layers. Returns False on refusal."""
    want = layer_hooks(repo, layers)
    managed = state.get("hooks", {})  # sha(command) -> event
    if not want and not managed:
        return True
    try:
        cfg = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        log(f"ERROR  {path} không phải JSON hợp lệ: không động vào hook")
        return False
    hooks = cfg.setdefault("hooks", {})
    before = json.dumps(cfg, sort_keys=True)
    now = {}
    for event, entries in want.items():
        have = hook_cmds(hooks.get(event, []))
        for e in entries:
            fresh = [h for h in e.get("hooks", []) if h.get("command") not in have]
            if fresh:
                hooks.setdefault(event, []).append({**e, "hooks": fresh})
                have |= hook_cmds([{"hooks": fresh}])
        for c in hook_cmds(entries):
            now[sha(c)] = event
    for h, event in managed.items():  # we added it once, the layers no longer ask for it
        if h not in now and event in hooks:
            for e in hooks[event]:
                e["hooks"] = [x for x in e.get("hooks", []) if sha(x.get("command", "")) != h]
            hooks[event] = [e for e in hooks[event] if e.get("hooks")]
    for event in [k for k, v in hooks.items() if not v]:
        del hooks[event]
    if not hooks:
        cfg.pop("hooks")
    if json.dumps(cfg, sort_keys=True) != before:
        log(f"write  {path} (hooks: {', '.join(sorted(set(now.values()))) or 'gỡ'})")
        if not dry:
            bak = path.with_name(path.name + ".agentctx.bak")
            if path.exists() and not bak.exists():
                shutil.copy2(path, bak)
            tmp = path.with_name(path.name + ".agentctx.tmp")
            tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            os.replace(tmp, path)
    if not dry:
        state["hooks"] = now
    return True

CODEX_MEMORY_REMINDER = (
    "For a registered agent-context project, follow Remember via agent-context in AGENTS.md. "
    "After compaction, check whether a durable, authorized fact still needs to be saved. "
    "Use the narrowest validated layer and do not re-save facts already recorded. "
    "If scope is unclear, ask; the hook by itself does not authorize writing."
)


def codex_reminder_entry():
    # Codex PreCompact only surfaces systemMessage as a warning. A SessionStart
    # hook with source=compact can inject additionalContext into the next request.
    payload = json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart", "additionalContext": CODEX_MEMORY_REMINDER,
    }}, separators=(",", ":"))
    return {"matcher": "startup|resume|compact", "hooks": [{
        "type": "command", "command": f"printf '%s\\n' '{payload}'",
        "commandWindows": f"Write-Output '{payload}'", "timeout": 5,
    }]}


def sync_codex_hook(path, enabled, state, dry, log):
    """Manage only the exact hook group we installed, by absolute config path."""
    records = state.get("codex_hook_entries", {})
    # Canonicalize the parent (CODEX_HOME may be a symlink), but never replace
    # a symlink at hooks.json itself: atomic replace would unlink it.
    key = (path.parent.resolve() / path.name).as_posix()
    previous = records.get(key)
    if not enabled and not previous:
        return True
    if path.is_symlink():
        log(f"ERROR  {path}: hooks.json là symlink; giữ nguyên")
        return False
    try:
        cfg = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if not isinstance(cfg, dict) or not isinstance(cfg.get("hooks", {}), dict):
            raise ValueError
        hooks = cfg.get("hooks", {})
        entries = hooks.get("SessionStart", [])
        if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
            raise ValueError
    except (OSError, ValueError):
        log(f"ERROR  {path}: cấu hình hook Codex không hợp lệ; giữ nguyên")
        return False
    before = json.dumps(cfg, sort_keys=True)
    want = codex_reminder_entry() if enabled else None
    owned = None
    if previous and previous in entries:
        if previous == want:
            owned = previous
        else:
            entries.remove(previous)
    if want and want not in entries:
        # If a user kept our command but adjusted its matcher/timeout, do not
        # add a duplicate or claim ownership of their edited entry.
        command = want["hooks"][0]["command"]
        already_configured = any(
            isinstance(entry.get("hooks"), list) and any(
                isinstance(handler, dict) and handler.get("command") == command
                for handler in entry["hooks"]
            ) for entry in entries
        )
        if not already_configured:
            entries.append(want)
            owned = want
    if entries:
        hooks["SessionStart"] = entries
    else:
        hooks.pop("SessionStart", None)
    if hooks:
        cfg["hooks"] = hooks
    elif before != json.dumps(cfg, sort_keys=True):
        cfg.pop("hooks", None)
    if json.dumps(cfg, sort_keys=True) != before:
        log(f"write  {path} (hook nhắc memory Codex: {'bật' if enabled else 'gỡ'})")
        if not dry:
            path.parent.mkdir(parents=True, exist_ok=True)
            backup = path.with_name(path.name + ".agentctx.bak")
            if path.exists() and not backup.exists():
                shutil.copy2(path, backup)
            fd, name = tempfile.mkstemp(dir=path.parent)
            tmp = Path(name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as out:
                    out.write(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
    if not dry and (owned or previous):
        state.setdefault("codex_hook_entries", {})
        if owned:
            state["codex_hook_entries"][key] = owned
        else:
            state["codex_hook_entries"].pop(key, None)
    return True


# ---------- lint ----------

def machine_warning(prof):
    """The machine layer silently vanishes when `machine` (default: hostname) matches no layer directory."""
    base = prof["repo"] / "layers" / "users" / prof["user"] / "machines"
    names = sorted(d.name for d in base.iterdir() if d.is_dir()) if base.is_dir() else []
    if names and prof["machine"] not in names:
        hint = "" if prof["machine_explicit"] else " (đang dùng hostname vì profile không đặt `machine`)"
        return f"WARN   machine '{prof['machine']}'{hint} không khớp layer nào trong machines/: {', '.join(names)}; đặt `machine = \"...\"` trong profile"


def env_zone(parts):
    """Where a layers/... file ends up. machine: only this machine's user-level file; user: user-level files of all
    the user's machines; shared: global/team/project, i.e. committed into repos or read by others."""
    p = parts[1:] if parts[:1] == ("layers",) else parts
    if p[:1] == ("users",) and p[2:3] == ("machines",):
        return "machine"
    if p[:1] == ("users",) and p[2:3] != ("projects",):
        return "user"
    return "shared"


def env_issues(text, meta, zone):
    """[(severity, message)] for text that names a machine or network without saying which."""
    if zone == "machine":
        return []
    sev = "ERROR" if zone == "shared" and ENV_STRICT[0] else "WARN"
    where = "chuyển sang layers/users/<u>/machines/<máy>/ hoặc viết rõ tên máy" if zone == "shared" else "ghi rõ tên máy"
    out = []
    if m := DEICTIC_RE.search(text):
        out.append((sev, f"'{m.group(0)}' không nói máy nào; {where}"))
    if m := HOME_PATH_RE.search(text):
        out.append((sev, f"đường dẫn theo máy/người dùng '{m.group(0)}'; {where}, hoặc dùng đường dẫn tương đối trong repo"))
    if (m := PRIVATE_IP_RE.search(text)) and not meta.get("network"):
        out.append(("WARN", f"IP riêng '{m.group(0)}' mà thiếu field `network:` (tên mạng, ví dụ home, office)"))
    return out


def localize(text, machine):
    """'this Mac' -> the machine's real name, so the memory stays true when read from another machine."""
    text = re.sub(r"\b(?:this|my) (?:mac|macbook|laptop|machine|pc)\b", f'machine "{machine}"', text, flags=re.I)
    text = re.sub(r"\bon the mac\b", f'on machine "{machine}"', text, flags=re.I)
    return re.sub(r"\b(?:máy|mac) này\b", f'máy "{machine}"', text, flags=re.I)


def lint_issues(repo):
    out, seen = [], {}
    files = [f for f in repo.rglob("*.md") if ".git" not in f.parts and f.name not in ("PLAN.md", "README.md")]
    for f in files:
        rel = f.relative_to(repo)
        text = f.read_text(encoding="utf-8", errors="replace")
        if rel.parts[0] == "layers":
            out += [f"{sev:7}{rel}: {msg}" for sev, msg in env_issues(text, parse_md(f)[0], env_zone(rel.parts))]
        if any(SECRET_RE.search(l) for l in text.splitlines() if "$(" not in l):  # ponytail: lines with $(...) are shell lookups, not literals
            out.append(f"ERROR  {rel}: nghi có secret")
        parts = rel.parts
        if parts[0] == "inbox" or "memories" in parts:
            meta, _ = parse_md(f)
            for k in ("name", "description", "type"):
                if not meta.get(k):
                    out.append(f"ERROR  {rel}: thiếu '{k}'")
            if parts[0] == "inbox" and not (meta.get("proposed_layer") and meta.get("scope_reason")):
                out.append(f"ERROR  {rel}: inbox thiếu proposed_layer/scope_reason")
            if parts[0] != "inbox":
                seen.setdefault(meta.get("name"), []).append(str(rel))
                if meta.get("review_by", "9999") < date.today().isoformat():
                    out.append(f"WARN   {rel}: quá review_by {meta['review_by']}")
        elif f.name == "SKILL.md":
            meta, _ = parse_md(f)
            for k in ("name", "description"):
                if not meta.get(k):
                    out.append(f"ERROR  {rel}: thiếu '{k}'")
    for name, paths in seen.items():
        if len(paths) > 1:
            out.append(f"WARN   memory trùng '{name}': {', '.join(paths)}")
    return out


def size_issues(repo):
    """Block-size check needs a profile (which layers/agents apply); skip quietly if none."""
    try:
        prof = load_profile()
    except SystemExit:
        return []
    layers = prof["layers"]
    out = []
    for agent in prof["agents"]:
        ad = ADAPTERS[agent]
        if not ad["limit"]:
            continue
        size = len(wrap_block(render_block(repo, layers, agent, Path("rendered/memories"), env_header(prof)), "0" * 12).encode())
        if size > ad["limit"]:
            out.append(f"ERROR  {agent}: block {size}B vượt giới hạn {ad['limit']}B")
    return out


def cmd_lint(a):
    prof = load_profile()
    issues = [i for r in dict.fromkeys([prof["repo"], *SHARED]) for i in lint_issues(r)] + size_issues(prof["repo"])
    issues += [w] if (w := machine_warning(prof)) else []
    issues += [w] if (w := schema_problem(prof["repo"])) else []
    print("\n".join(issues) or "lint ok")
    return any(i.startswith("ERROR") for i in issues)

# ---------- status ----------

def cmd_status(a):
    prof, state = load_profile(), load_state()
    repo = prof["repo"]
    print(f"agentctx {VERSION} · schema repo dữ liệu {data_schema(prof['repo'])}/{SCHEMA} · format {FORMAT}")
    mode = "ghi" if prof["write_user_level"] else "CHỈ ĐỌC (write_user_level=false)"
    print(f"user-level: {' + '.join(prof['layers'])}  (skills: {' + '.join(prof['skill_layers'])})  [{mode}]")
    rendered = Path(os.environ.get("AGENTCTX_HOME", HOME / ".agentctx")) / "rendered/memories"
    src = source_id(prof)
    files = [(ADAPTERS[g]["instr"](), user_block(repo, prof["layers"], g, rendered, prof), False) for g in prof["agents"]]
    files += [(root / "AGENTS.md", render_block(repo, project_layers(pr), "codex", PROJ_MEM,
                                                "## Môi trường\n\n- " + ENV_RULE,  # extras như sync: memory nguồn khác vẫn nằm trong index
                                                sync_project_memories(repo, project_layers(pr), root, src, False, True, lambda *_: None)), True)
              for pr, root in checkouts(prof)
              if has_content(repo, project_layers(pr)) or has_block(root / "AGENTS.md")]
    for path, want, guard in files:
        info = block_info(path.read_text(encoding="utf-8")) if path.exists() else None
        problem = block_problem(path, src, state, False, False, guard) if info else None
        if not info:
            print(f"missing {path}")
        elif problem:
            print(problem)
        elif info["body"] != want:
            print(f"stale   {path} (repo đã đổi, cần sync)")
        else:
            print(f"ok      {path}")
    if sp := schema_problem(repo):
        print(sp)
    inbox = list((repo / "inbox").glob("*.md"))
    print(f"inbox: {len(inbox)} memory chờ duyệt")
    cached = dict(state.get("_update") or {})
    if note := update_notice(prof, state):
        print(note)
    if state.get("_update") != cached:
        save_state(state)
    for s, src in claudeai_custom_skills():
        matches = list(repo.glob(f"layers/**/skills/{s['name']}"))
        for m in matches:
            if dir_hash(m) != dir_hash(src):
                print(f"skill-drift {m} khác bản trên claude.ai (sửa trong repo? upload lại tay)")
    return 0

# ---------- memory: propose / harvest / review ----------

def find_memory(repo, name):
    """Approved memory có `name:` này -> (path, layer), hoặc (None, None)."""
    for f in (repo / "layers").glob("**/memories/*.md"):
        if parse_md(f)[0].get("name", f.stem) == name:
            return f, f.parent.parent.relative_to(repo / "layers").as_posix()
    return None, None


def words(text):
    return set(re.findall(r"[a-z0-9]{3,}", fold(text)))


def similar(repo, text, skip=None, n=3, floor=0.1):
    """Memory gần giống nhất -> [(score, name, where)]. Jaccard có trọng số IDF trên từ đã bỏ dấu,
    để từ phổ biến (the, dùng, project...) không kéo điểm các cặp không liên quan lên."""
    # ponytail: quét O(n) mọi memory mỗi lần propose, đổi sang index khi layers lên hàng nghìn file
    docs = []
    for f in list(repo.glob("inbox/*.md")) + list(repo.glob("layers/**/memories/*.md")):
        meta, body = parse_md(f)
        where = "inbox" if f.parent.name == "inbox" else f.parent.parent.relative_to(repo / "layers").as_posix()
        docs.append((meta.get("name", f.stem), where, words(f"{meta.get('description', '')} {body}")))
    df = {}
    for _, _, ws in docs:
        for x in ws:
            df[x] = df.get(x, 0) + 1
    idf = lambda x: math.log((len(docs) + 1) / (df.get(x, 0) + 1)) + 0.1
    mine, out = words(text), []
    for name, where, theirs in docs:
        if name != skip and mine and theirs:
            score = sum(map(idf, mine & theirs)) / sum(map(idf, mine | theirs))
            if score >= floor:
                out.append((round(score, 2), name, where))
    return sorted(out, reverse=True)[:n]


def cmd_propose(a):
    propose(a, load_profile())
    return 0


def validate_memory_layer(prof, layer):
    registered = projects(prof["repo"])
    owners = {p["owner"] for p in registered if p["owner"].startswith("teams/")}
    active = set(prof["layers"]) | owners | {f"teams/{t}" for t in prof["teams"]}
    active |= {p["layer"] for p in registered}
    if not isinstance(layer, str) or layer not in active:
        sys.exit(f"layer memory không hợp lệ: {layer!r}. Dùng global, users/{prof['user']}, "
                 f"{prof['machine_layer']}, team trong profile hoặc project đã đăng ký "
                 "(xem agentctx project list --registered). Chưa ghi memory.")
    root = prof["repo"] / "layers"
    dest = root / layer / "memories"
    try:
        resolved = dest.resolve()
    except (OSError, RuntimeError):
        resolved = None
    if resolved != dest:  # a link must not silently route memory to another layer
        sys.exit(f"đường dẫn layer memory không hợp lệ hoặc có symlink: {layer!r}. Chưa ghi memory.")


def propose(a, prof):
    repo = prof["repo"]
    old, old_layer = find_memory(repo, a.name) if a.name else (None, None)
    layer = a.to or old_layer
    if not layer:
        sys.exit("thiếu --to (chỉ được bỏ khi --name trỏ tới memory đã có)")
    validate_memory_layer(prof, layer)
    a.text = localize(a.text, prof["machine"])
    bad = [m for s, m in env_issues(a.text, {}, env_zone(("layers", *layer.split("/")))) if s == "ERROR"]
    if bad:  # fail before commit: otherwise sync would stop on lint right after
        sys.exit(f"{layer} là layer dùng chung nhưng nội dung gắn với một máy: {'; '.join(bad)}.\n"
                 f"Thử lại với --to {prof['machine_layer']}")
    slug = a.name or slugify(a.text, existing_slugs(repo))
    created = parse_md(old)[0].get("created") if old else None
    meta = dict(name=slug, description=a.text.splitlines()[0][:120], type=a.type, author=prof["user"],
                created=created or date.today().isoformat(), updated=date.today().isoformat(),
                proposed_layer=layer, scope_reason=a.reason)
    dst = repo / "inbox" / f"{slug}.md"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(dump_md(meta, a.text), encoding="utf-8", newline="\n")
    print(f"update {slug} ({old_layer}) -> {dst}" if old else f"propose {dst}")
    for score, name, where in similar(repo, a.text, skip=slug):
        print(f"similar: {name} ({score}, {where})")
    return slug, layer


MERGE_SCORE = 0.3  # từ dữ liệu thật: cặp cùng fact 0.33–0.41, cặp liên quan/nhiễu ≤ 0.17


LOCK_WAIT, LOCK_STALE = 15, 300  # giây: chờ khoá tối đa / khoá cũ hơn thì coi là của tiến trình đã chết


def cmd_remember(a):
    """Một remember tại một thời điểm (propose+approve+git+sync đụng chung inbox/, index git, ~/.claude).
    Ai chiếm khoá (O_EXCL, chạy được cả Windows) thì làm; kẻ đến sau chờ ≤ LOCK_WAIT rồi exit 3."""
    repo = load_profile()["repo"]
    lock = repo / ".remember.lock"
    end = time.monotonic() + LOCK_WAIT
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > LOCK_STALE:
                    lock.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > end:
                print(f"BUSY   remember khác đang chạy ({lock}) quá {LOCK_WAIT}s; chưa ghi gì. "
                      "Đợi vài giây chạy lại đúng lệnh này một lần; vẫn BUSY thì đừng lặp: làm việc khác rồi báo người dùng, "
                      "hoặc nhờ họ tự chạy.", file=sys.stderr)
                return 3
            time.sleep(0.5)
    try:
        return _remember(a)
    finally:
        lock.unlink(missing_ok=True)


def _remember(a):
    prof = load_profile()
    repo = prof["repo"]
    if SECRET_RE.search(a.text):
        sys.exit("text trông như chứa secret, thay bằng tham chiếu (uvx keyring get ..., tên biến .env)")
    dup = [s for s in similar(repo, a.text) if s[0] >= MERGE_SCORE]
    if dup and not a.name and not a.new:
        for score, name, where in dup:
            print(f"similar: {name} ({score}, {where})")
        print(f"gần trùng memory đã có: viết lại bản gộp rồi chạy lại với --name {dup[0][1]}, "
              "hoặc --new nếu thật sự là fact khác (liên quan nhưng khác: giữ riêng, thêm [[<slug>]] vào fact)", file=sys.stderr)
        return 2
    slug, layer = propose(a, prof)
    paths = approve(repo, slug, layer)
    if git(repo, "rev-parse", "--git-dir"):
        rel = [p.relative_to(repo).as_posix() for p in paths
               if p.exists() or git(repo, "ls-files", p.relative_to(repo).as_posix())]
        verb = "update" if len(paths) > 1 or git(repo, "ls-files", rel[0]) else "add"
        subprocess.run(["git", "-C", str(repo), "add", "-A", "--", *rel], check=True)
        # `commit -- paths` = --only: chỉ commit file memory này, không cuốn theo thứ người dùng đang stage
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", f"memory: {verb} {slug} -> {layer}\n\n{a.reason}",
                        "--", *rel], check=True)
        print(f"commit memory: {verb} {slug}")
    else:
        print(f"WARN   {repo} không phải git repo, không commit được", file=sys.stderr)
    # agent chỉ cần biết sync có lỗi không: bỏ các dòng "ok" (mỗi project một dòng, tốn token)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cmd_sync(argparse.Namespace(dry_run=False, agent=None, force=False))
    lines = buf.getvalue().splitlines()
    print("\n".join(l for l in lines if not l.startswith("ok")))
    print(f"sync ok: {sum(l.startswith('ok') for l in lines)} file không đổi" if rc == 0 else
          "sync LỖI: memory đã commit và sẽ ship ở lần sync sau; báo người dùng nội dung lỗi ở trên")
    return rc


def cmd_project(a):
    prof = load_profile()
    if a.sub == "list":
        projs = projects(prof["repo"])
        for top in scan_repos(prof):
            pid = project_id(top)
            p = match_project(projs, pid)
            cl = top / "CLAUDE.md"
            files = ("C@" if "@AGENTS.md" in cl.read_text(encoding="utf-8") else "C ") if cl.exists() else "- "
            files += "A" if (top / "AGENTS.md").exists() else "-"
            if p or not a.registered:
                print(f"{p['layer'] if p else '-':45} {files}  {top}  {pid[0] or '(no remote)'}")
        return 0
    if not re.fullmatch(r"(teams|users)/[^/]+", a.owner):
        sys.exit("--owner phải là teams/<team> hoặc users/<user>")
    rc = 0
    for path in a.paths:
        pid = project_id(Path(path).expanduser())
        hit = pid and match_project(projects(prof["repo"]), pid)
        if not pid or hit:
            print(f"skip    {path}: " + (f"đã đăng ký layers/{hit['layer']}" if hit else "không phải git repo"))
            rc = 1
            continue
        d = prof["repo"] / "layers" / a.owner / "projects" / pid[1]
        d.mkdir(parents=True, exist_ok=True)
        (d / "project.toml").write_text(
            f'remote = "{pid[0]}"\n' if pid[0] else "# không có remote: nhận diện bằng tên thư mục repo\n",
            encoding="utf-8", newline="\n")
        print(f"project {d.relative_to(prof['repo']).as_posix()}")
    return rc


def decode_project_dir(enc, base=Path("/")):
    """Claude names ~/.claude/projects/<enc> by replacing every non-alphanumeric char of the cwd with
    '-', so `App Scripts` and `App-Scripts` collide. Walk the filesystem for a dir that encodes to enc.
    ponytail: POSIX paths only; Windows drive prefixes fall back to None."""
    if not enc:
        return base
    try:
        children = sorted(c for c in base.iterdir() if c.is_dir())
    except OSError:
        return None
    for c in children:
        e = "-" + re.sub(r"[^A-Za-z0-9]", "-", c.name)
        if enc == e or enc.startswith(e + "-"):
            hit = decode_project_dir(enc[len(e):], c)
            if hit:
                return hit


def native_cwd(proj_dir, cache={}):
    """Claude's encoded project dir -> the real cwd, read from a session transcript
    (or decoded from the dir name when no transcript is left)."""
    if proj_dir not in cache:
        cache[proj_dir] = None
        for j in proj_dir.glob("*.jsonl"):
            with j.open(encoding="utf-8", errors="replace") as fh:
                m = next((m for line in fh if (m := re.search(r'"cwd":\s*("(?:[^"\\]|\\.)*")', line))), None)
            if m:
                cache[proj_dir] = Path(json.loads(m.group(1)))
                break
        else:
            cache[proj_dir] = decode_project_dir(proj_dir.name)
    return cache[proj_dir]


def native_memories():
    for f in (HOME / ".claude/projects").glob("*/memory/*.md"):
        if f.name != "MEMORY.md":
            yield f


def project_tag(src):
    """Encoded Claude-project dirname -> short disambiguator, e.g.
    -Users-me-Desktop-acme-app -> acme-app."""
    enc = src.parent.parent.name
    return re.sub(r"^-Users-[^-]+-(Desktop-|Downloads-)?", "", enc).lower()


def cmd_harvest(a):
    prof = load_profile()
    repo = prof["repo"]
    known = existing_slugs(repo) | rejected(repo)
    batch_slugs, n, projs = set(), 0, projects(repo)
    for src in native_memories():
        meta, body = parse_md(src)
        name = meta.get("name", src.stem)
        if name in known or f"{name}--{project_tag(src)}" in known:
            continue  # already proposed/approved/rejected under this canonical name
        slug = name
        if slug in batch_slugs:  # two different projects independently used the same name
            slug = f"{name}--{project_tag(src)}"
            if slug in batch_slugs:
                slug = slugify(slug, batch_slugs)
        batch_slugs.add(slug)
        mtype = re.search(r"\n\s*type:\s*(\S+)", src.read_text(encoding="utf-8"))
        mtype = (mtype.group(1) if mtype else "project").rstrip(",")
        # native memory belongs to THIS machine: pin "this Mac" to its name before it travels
        about_machine = bool(DEICTIC_RE.search(f"{body} {meta.get('description', '')}"))
        body = localize(body, prof["machine"])
        new = dict(name=slug, description=localize(meta.get("description", ""), prof["machine"]), type=mtype,
                   author=prof["user"], created=date.today().isoformat(), updated=date.today().isoformat())
        cwd = native_cwd(src.parent.parent)
        pr = mtype != "user" and cwd and cwd.exists() and match_project(projs, project_id(cwd))
        new["proposed_layer"] = pr["layer"] if pr else suggest_scope(new, body, prof)
        new["scope_reason"] = (f"harvest từ session trong {cwd} (project đã đăng ký)" if pr else
                               "harvest từ native memory của Claude, người duyệt xác nhận lại scope")
        zone = env_zone(("layers", *new["proposed_layer"].split("/")))
        if about_machine and zone == "shared":
            new["proposed_layer"] = prof["machine_layer"]
            new["scope_reason"] = f"nói về chính máy {prof['machine']}; " + new["scope_reason"]
        elif zone == "shared" and any(s == "ERROR" for s, _ in env_issues(body, {}, zone)):
            new["scope_reason"] = ("chứa đường dẫn riêng của máy: viết lại bằng đường dẫn tương đối/placeholder trước khi approve "
                                   f"(approve vào layer dùng chung sẽ bị lint chặn), hoặc --to {prof['machine_layer']}; ") + new["scope_reason"]
        dst = repo / "inbox" / f"{slug}.md"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(dump_md(new, body), encoding="utf-8", newline="\n")
        print(f"harvest {src} -> inbox/{slug}.md")
        n += 1
    print(f"{n} memory mới trong inbox")
    return 0


def rejected(repo):
    """inbox/.rejected: one slug per line, so harvest doesn't bring rejected memories back."""
    p = repo / "inbox/.rejected"
    return set(p.read_text(encoding="utf-8").split()) if p.exists() else set()


def approve(repo, s, layer):
    """inbox/<s>.md -> layers/<layer>/memories/. -> các path đã đổi (để commit)."""
    src = repo / "inbox" / f"{s}.md"
    meta, body = parse_md(src)
    meta.pop("proposed_layer", None); meta.pop("scope_reason", None)
    meta["updated"] = date.today().isoformat()
    dst = repo / "layers" / layer / "memories" / f"{s}.md"
    old, _ = find_memory(repo, s)
    if old and old != dst:  # same name = same memory: moved layer or renamed file, don't keep two
        old.unlink()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(dump_md(meta, body), encoding="utf-8", newline="\n")
    src.unlink()
    print(f"approve {s} -> layers/{layer}")
    return [dst] + ([old] if old and old != dst else [])


def cmd_review(a):
    prof = load_profile()
    repo = prof["repo"]
    if a.action in ("approve", "reject"):
        slugs = [f.stem for f in sorted(repo.glob("inbox/*.md"))] if a.all else list(dict.fromkeys(a.slugs))
        if not slugs:
            sys.exit("thiếu slug (hoặc --all)")
        missing = [s for s in slugs if not (repo / "inbox" / f"{s}.md").exists()]
        if missing:
            sys.exit(f"không thấy trong inbox: {', '.join(missing)}")
        if a.action == "reject":
            with open(repo / "inbox/.rejected", "a", encoding="utf-8", newline="\n") as fh:
                fh.writelines(f"{s}\n" for s in slugs)
            for s in slugs:
                (repo / "inbox" / f"{s}.md").unlink()
                print(f"reject {s}")
            return 0
        targets = []
        for s in slugs:
            layer = a.to or parse_md(repo / "inbox" / f"{s}.md")[0].get("proposed_layer")
            if not layer:
                sys.exit(f"{s}: thiếu layer đích (--to hoặc proposed_layer)")
            validate_memory_layer(prof, layer)
            targets.append((s, layer))
        for s, layer in targets:
            approve(repo, s, layer)
        return 0
    for f in sorted(repo.glob("inbox/*.md")):
        meta, body = parse_md(f)
        suggested = suggest_scope(meta, body, prof)
        flag = " ⚠ scope?" if meta.get("proposed_layer") != suggested else ""
        print(f"{meta.get('name', f.stem):30} proposed={meta.get('proposed_layer', '?'):20} suggested={suggested}{flag}")
        print(f"  {meta.get('scope_reason', '')}")
    return 0

# ---------- claude.ai skills ----------

def claudeai_manifest_entries():
    for mf in (HOME / ".claude/skills/synced").glob("*/manifest.json"):
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            continue
        for s in data.get("skills", []):
            yield s, mf.parent / s["name"]


def installed_plugin_ids():
    ids = set()
    for mf in (HOME / ".claude/plugins/synced").glob("*/manifest.json"):
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            continue
        ids.update(p["pluginId"] for p in data.get("plugins", []))
    return ids


def claudeai_custom_skills():
    """source=custom, or source=plugin backed by a private plugin (not in installed_plugins.json
    i.e. not from any marketplace) — claude.ai buckets some self-made skills as 'plugin' too."""
    known = installed_plugin_ids()
    for s, src in claudeai_manifest_entries():
        is_custom = s.get("source") == "custom"
        is_private_plugin = s.get("source") == "plugin" and s.get("backingPluginId") not in known
        if (is_custom or is_private_plugin) and (src / "SKILL.md").exists():
            yield s, src


def migrate_1_to_2(repo, dry, log):
    """schema 2 adds the machine layer, `network:`, `origin` and agentctx.toml. Nothing existing is rewritten: lint
    lists what should change (machine/path wording, untagged IPs)."""
    log("schema 1 -> 2: thêm layer máy (users/<u>/machines/<m>), field network:, origin; không sửa nội dung có sẵn. "
        "Chạy `agentctx lint` để xem chỗ cần chỉnh.")


MIGRATIONS = {1: migrate_1_to_2}  # N: bước từ schema N lên N+1


def cmd_migrate(a):
    repo = load_profile()["repo"]
    s0 = s = data_schema(repo)
    if s > SCHEMA:
        sys.exit(f"repo dữ liệu dùng schema {s}, tool này chỉ hiểu tới {SCHEMA}: cập nhật agentctx")
    log = print if not a.dry_run else lambda m: print("[dry] " + m)
    while s < SCHEMA:
        MIGRATIONS[s](repo, a.dry_run, log)
        s += 1
    if s0 == SCHEMA:
        print(f"schema {SCHEMA}: không cần migrate")
        return 0
    if not a.dry_run:
        write_config(repo, {**read_config(repo), "schema": SCHEMA})
    log(f"schema {s0} -> {SCHEMA}; commit {CONFIG_FILE} vào repo dữ liệu")
    return 0


def cmd_import(a):
    """Pull memories that nobody stamped (added by hand or by a teammate's PR) from a project repo's
    .agentctx/memories into the inbox; review/approve them into your data repo, the next sync stamps them."""
    prof = load_profile()
    repo = prof["repo"]
    root = Path(a.path).resolve()
    pr = match_project(projects(repo), project_id(root))
    if not pr:
        sys.exit(f"{root} chưa đăng ký (agentctx project add {root} --owner ...)")
    known = existing_slugs(repo) | rejected(repo)
    base, n = root / PROJ_MEM, 0
    for f in sorted(base.rglob("*.md")) if base.is_dir() else []:
        meta, body = parse_md(f)
        name = meta.get("name", f.stem)
        if meta.get("origin") or name in known:
            continue
        layer = f.parent.relative_to(base).as_posix()
        new = dict(name=name, description=meta.get("description") or name, type=meta.get("type") or "project",
                   author=meta.get("author", prof["user"]), created=meta.get("created", date.today().isoformat()),
                   updated=date.today().isoformat(), proposed_layer=layer,
                   scope_reason=f"import từ {root.name}/{PROJ_MEM.as_posix()} (file không có origin: thêm tay hoặc qua PR)")
        dst = repo / "inbox" / f"{name}.md"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(dump_md(new, body), encoding="utf-8", newline="\n")
        print(f"import {f} -> inbox/{name}.md")
        n += 1
    print(f"{n} memory mới trong inbox")
    return 0


def cmd_import_claudeai(a):
    prof = load_profile()
    dest_root = prof["repo"] / "layers" / (a.to or f"users/{prof['user']}") / "skills"
    n = 0
    for s, src in claudeai_custom_skills():
        dst = dest_root / s["name"]
        print(f"import {s['name']} -> {dst}")
        shutil.rmtree(dst, ignore_errors=True)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dst)
        n += 1
    print(f"{n} skill đã import, nhớ commit (sửa trong repo thì phải upload lại tay lên claude.ai).")
    return 0

# ---------- mcp list ----------

# ---------- init: máy mới ----------

def shim_files(bindir):
    """Windows gets a .cmd (cmd/PowerShell) plus an extensionless sh script (Git Bash); POSIX just the script."""
    tool = str(REPO / "agentctx.py")
    runner = ["uv", "run"] if shutil.which("uv") else [sys.executable]
    sh = "#!/bin/sh\n# agentctx-shim (sinh bởi agentctx init)\nPYTHONUTF8=1 exec " + " ".join(runner) + f' "{Path(tool).as_posix()}" "$@"\n'
    files = {bindir / "agentctx": sh}
    if os.name == "nt":
        files[bindir / "agentctx.cmd"] = "@echo off\r\nREM agentctx-shim (sinh bởi agentctx init)\r\nset PYTHONUTF8=1\r\n" + " ".join(runner) + f' "{tool}" %*\r\n'
    return files


def install_shim(dry, log):
    bindir = HOME / ".local/bin"
    for f, text in shim_files(bindir).items():
        if f.exists() and "agentctx-shim" not in f.read_text(encoding="utf-8", errors="replace"):
            log(f"skip   {f} đã có và không phải shim của agentctx")
            continue
        if f.exists() and f.read_text(encoding="utf-8") == text:
            continue
        log(f"write  {f}")
        if not dry:
            bindir.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8", newline="")
            f.chmod(0o755)
    onpath = [os.path.normcase(os.path.normpath(p)) for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    if os.path.normcase(os.path.normpath(str(bindir))) not in onpath:
        log(f"WARN   {bindir} chưa nằm trong PATH: tự thêm vào PATH (init không sửa rc/registry)")


def cmd_init(a):
    log = print if not a.dry_run else lambda m: print("[dry] " + m)
    for tool in ("git", "uv"):
        if not shutil.which(tool):
            log(f"WARN   thiếu `{tool}` trong PATH")
    if not a.repo:
        print("init cần biết repo dữ liệu (riêng tư) của bạn. Chọn một:\n"
              "  --repo <đường dẫn>            repo dữ liệu đã có trên máy\n"
              "  --repo <git-url>              clone về ~/code/<tên>\n"
              "  --repo <đường dẫn> --create   chưa có: tạo thư mục + git init\n"
              "  thêm --gh-create <tên>        tạo luôn repo GitHub private và push (cần gh)", file=sys.stderr)
        return 2
    url = "://" in a.repo or a.repo.startswith("git@")
    repo = Path(os.path.expanduser(a.repo))
    if url:
        repo = HOME / "code" / re.sub(r"\.git$", "", a.repo.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1])
    repo = repo.resolve()
    if repo == REPO:
        print("repo dữ liệu không được là repo công cụ (public)", file=sys.stderr)
        return 2
    if not repo.exists() and not url and not a.create:
        print(f"{repo} chưa có: thêm --create để tạo, hoặc trỏ --repo tới repo có sẵn", file=sys.stderr)
        return 2
    pp = profile_path()
    if pp.exists() and not a.force:
        print(f"{pp} đã có: máy này đã init. Chạy `agentctx sync`, hoặc --force để ghi đè profile", file=sys.stderr)
        return 2
    user = a.user or re.sub(r"[^a-z0-9._-]+", "-", getpass.getuser().lower())
    machine = a.machine or default_machine()
    agents = [x for x in ("claude", "codex") if shutil.which(x)] or ["claude"]
    if a.agents:
        agents = a.agents.split(",")
    old = tomllib.loads(pp.read_text(encoding="utf-8")) if pp.exists() else {}  # --force keeps keys init does not own (scan, strict_env, write_user_level...)
    fields = dict(user=user, machine=machine, networks=a.network, repo=repo.as_posix(),
                  shared=[REPO.as_posix()], agents=agents, teams=a.team, hooks=bool(a.hooks) or old.get("hooks", False),
                  codex_hooks=bool(getattr(a, "codex_hooks", False)) or old.get("codex_hooks", False))
    prof_text = "".join(f"{k} = {json.dumps(v)}\n" for k, v in {**{k: v for k, v in old.items() if k not in fields}, **fields}.items())
    mdir = repo / "layers/users" / user / "machines" / machine
    keep = not mdir.exists()  # .gitkeep only so git tracks a brand-new empty machine layer
    log(f"plan   repo dữ liệu {repo} ({'clone' if url else 'tạo mới' if not repo.exists() else 'đã có'}); user={user} machine={machine} agents={','.join(agents)}")
    if keep:
        log(f"write  {mdir}/memories/.gitkeep")
    log(f"write  {pp}")
    if a.dry_run:
        install_shim(True, log)
        enabled_hooks = [name for name, key in (("Claude", "hooks"), ("Codex", "codex_hooks")) if fields[key]]
        log("sync   sẽ chạy sync; " + ("bật hook: " + ", ".join(enabled_hooks) if enabled_hooks else "không bật hook"))
        if a.gh_create:
            log(f"gh     gh repo create {a.gh_create} --private --source {repo} --push")
        return 0
    if url:
        if not repo.exists():
            r = subprocess.run(["git", "clone", a.repo, str(repo)])
            if r.returncode:
                return r.returncode
    elif not repo.exists():
        repo.mkdir(parents=True)
        git(repo, "init", "-q")
    (mdir / "memories").mkdir(parents=True, exist_ok=True)
    if keep:
        (mdir / "memories/.gitkeep").touch()
    pp.parent.mkdir(parents=True, exist_ok=True)
    pp.write_text(prof_text, encoding="utf-8", newline="\n")
    if a.gh_create:
        if not shutil.which("gh"):
            print(f"thiếu gh: tự chạy `gh repo create {a.gh_create} --private --source {repo} --push` sau khi commit", file=sys.stderr)
        else:  # commit first so --push has something; always --private
            git(repo, "add", "-A")
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init agentctx data repo"])
            subprocess.run(["gh", "repo", "create", a.gh_create, "--private", "--source", str(repo), "--push"])
    if not a.no_shim:
        install_shim(False, log)
    rc = cmd_sync(argparse.Namespace(dry_run=False, agent=None, force=False, takeover=False))
    print(f"\nxong. Việc còn lại: commit + push repo dữ liệu ({repo}) để máy khác dùng chung; "
          "hook tuỳ chọn: hooks = true cho Claude, codex_hooks = true cho Codex; "
          "MCP chưa sync được (dùng `agentctx mcp list`).")
    return rc


def mask_url(u):
    return re.sub(r"([?&][^=&]*(?:key|token|secret|auth)[^=&]*=)[^&]*", r"\1***", re.sub(r"//[^/@]*@", "//***@", u), flags=re.I)


def mcp_rows(servers, agent, scope, src):
    for name, c in (servers or {}).items():
        cmd = c.get("url") and mask_url(c["url"]) or " ".join([c.get("command", ""), *map(str, c.get("args", []))]).strip()
        extra = [f"{k}[{','.join(c[k])}]=***" for k in ("env", "headers", "http_headers", "env_http_headers") if c.get(k)]
        transport = c.get("type") or ("http" if c.get("url") else "stdio")
        yield dict(agent=agent, scope=scope, name=name, transport=transport,
                   target=" ".join([cmd, *extra]), source=str(src))


def managed_mcp_path():
    if sys.platform == "darwin":
        return Path("/Library/Application Support/ClaudeCode/managed-mcp.json")
    if sys.platform == "win32":
        return Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "ClaudeCode/managed-mcp.json"
    return Path("/etc/claude-code/managed-mcp.json")


def claude_cli_rows():
    """plugin + claude.ai connector scopes: shell out to `claude mcp list` (already resolves
    plugin-provided servers and connector health without printing secrets); skip if CLI missing."""
    exe = shutil.which("claude")
    if not exe:
        return
    try:
        out = subprocess.run([exe, "mcp", "list"], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return
    for line in out.splitlines():
        name, sep, rest = line.partition(": ")
        if not sep:
            continue
        scope = "claude.ai connector" if name.startswith("claude.ai ") else "plugin" if name.startswith("plugin:") else None
        if not scope:
            continue
        target = rest.rsplit(" - ", 1)[0].strip()
        yield dict(agent="claude", scope=scope, name=name, transport="-", target=mask_url(target), source="claude mcp list")


def cmd_mcp(a):
    rows, projects = [], [Path(a.project).expanduser()] if a.project else [Path.cwd()]
    try:
        projects += [root for _, root in checkouts(load_profile())]
    except SystemExit:
        pass

    def read(path, loader):
        try:
            return loader(path) if path.exists() else None
        except Exception as e:  # ponytail: warn + continue, as planned
            print(f"warn: không đọc được {path}: {e}", file=sys.stderr)

    jl = lambda p: json.loads(p.read_text(encoding="utf-8"))
    tl = lambda p: tomllib.loads(p.read_text(encoding="utf-8"))
    cj = read(HOME / ".claude.json", jl) or {}
    rows += mcp_rows(cj.get("mcpServers"), "claude", "user", HOME / ".claude.json")
    for pp, v in cj.get("projects", {}).items():
        if Path(pp) in projects:
            rows += mcp_rows(v.get("mcpServers"), "claude", "local", HOME / ".claude.json")
    for pr in projects:
        j = read(pr / ".mcp.json", jl) or {}
        rows += mcp_rows(j.get("mcpServers"), "claude", "project", pr / ".mcp.json")
        t = read(pr / ".codex/config.toml", tl) or {}
        rows += mcp_rows(t.get("mcp_servers"), "codex", "project", pr / ".codex/config.toml")
    t = read(codex_home() / "config.toml", tl) or {}
    rows += mcp_rows(t.get("mcp_servers"), "codex", "user", codex_home() / "config.toml")
    mp = managed_mcp_path()
    if mp.exists():
        j = read(mp, jl) or {}
        rows += mcp_rows(j.get("mcpServers"), "claude", "managed", mp)
    rows += claude_cli_rows()
    rows = [r for r in rows if not a.agent or r["agent"] == a.agent]
    if a.json:
        print(json.dumps(rows, indent=1))
    else:
        for r in rows:
            print(" | ".join(r[k] for k in ("agent", "scope", "name", "transport", "target", "source")))
    return 0

def viz_html(repo, files, stamp=True):
    """viz.html template + memory files as JSON -> one self-contained HTML string."""
    mems = []
    for f in sorted(files):
        meta, body = parse_md(f)
        rel = f.relative_to(repo)
        layer = "inbox" if rel.parts[0] == "inbox" else f.parent.parent.relative_to(repo / "layers").as_posix()
        mems.append({**{k: v if isinstance(v, str) else ", ".join(v) for k, v in meta.items()},
                     "name": meta.get("name", f.stem), "layer": layer, "file": rel.as_posix(), "body": body})
    layers = sorted({m["layer"] for m in mems})
    data = json.dumps(dict(memories=mems, layers=layers, generated=time.strftime("%Y-%m-%d %H:%M") if stamp else ""), ensure_ascii=False)
    return (REPO / "templates/viz.html").read_text(encoding="utf-8").replace("/*DATA*/null", data.replace("</", "<\\/"))


def write_viz(root, repo, players, dry):
    """Project copy for humans: .agentctx/viz.html. Not linked from AGENTS.md, and hidden from rg/Grep
    via .agentctx/.ignore, so agents never spend tokens on it."""
    if dry:
        return
    (root / PROJ_MEM.parent).mkdir(parents=True, exist_ok=True)
    (root / PROJ_MEM.parent / "viz.html").write_text(
        viz_html(repo, [f for l in players for _, _, f in layer_memories(repo, l)], stamp=False), encoding="utf-8", newline="\n")
    (root / PROJ_MEM.parent / ".ignore").write_text("viz.html\n", encoding="utf-8", newline="\n")


def cmd_viz(a):
    repo = load_profile()["repo"]
    html = viz_html(repo, [*(repo / "layers").glob("**/memories/*.md"), *(repo / "inbox").glob("*.md")])
    out = Path(a.out) if a.out else Path(os.environ.get("AGENTCTX_HOME", HOME / ".agentctx")) / "viz.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"-> {out}")
    if a.open:
        import webbrowser
        webbrowser.open(out.as_uri())

# ---------- main ----------

def main(argv=None):
    for st in (sys.stdout, sys.stderr):  # Windows cp1252 làm --help và tiếng Việt lỗi
        with contextlib.suppress(Exception):
            st.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="agentctx")
    p.add_argument("--version", action="version", version=f"agentctx {VERSION} (schema {SCHEMA}, format {FORMAT})")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--agent")
    s.add_argument("--force", action="store_true")
    s.add_argument("--takeover", action="store_true", help="ghi đè block/memory/skill do nguồn khác ghi (người duy trì mới)")
    s.set_defaults(fn=cmd_sync)
    ini = sub.add_parser("init", help="thiết lập máy mới: profile, repo dữ liệu, layer máy, shim PATH, sync (không hỏi, chỉ flag)")
    ini.add_argument("--repo", help="đường dẫn / git-url repo dữ liệu riêng tư")
    ini.add_argument("--create", action="store_true", help="tạo thư mục + git init nếu --repo chưa có")
    ini.add_argument("--gh-create", metavar="NAME", help="tạo repo GitHub private NAME và push (cần gh)")
    ini.add_argument("--user")
    ini.add_argument("--machine", help="mặc định: hostname")
    ini.add_argument("--network", action="append", default=[], help="tên mạng máy này hay ở (lặp lại được)")
    ini.add_argument("--team", action="append", default=[])
    ini.add_argument("--agents", help="vd claude,codex (mặc định: cái nào có trong PATH)")
    ini.add_argument("--hooks", action="store_true", help="bật hooks = true: sync merge hook của layer vào ~/.claude/settings.json")
    ini.add_argument("--codex-hooks", action="store_true", help="bật codex_hooks = true: cài hook nhắc memory cho Codex")
    ini.add_argument("--no-shim", action="store_true")
    ini.add_argument("--force", action="store_true", help="ghi đè profile.toml đã có")
    ini.add_argument("--dry-run", action="store_true")
    ini.set_defaults(fn=cmd_init)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    sub.add_parser("lint").set_defaults(fn=cmd_lint)
    pr = sub.add_parser("propose")
    pr.add_argument("text")
    pr.add_argument("--to", help="bắt buộc, trừ khi --name trỏ tới memory đã có (mặc định layer của nó)")
    pr.add_argument("--type", required=True, choices=["user", "feedback", "project", "reference"])
    pr.add_argument("--reason", required=True)
    pr.add_argument("--name")
    pr.set_defaults(fn=cmd_propose)
    rm = sub.add_parser("remember", help="propose + approve + commit + sync, không hỏi")
    rm.add_argument("text")
    rm.add_argument("--to")
    rm.add_argument("--type", required=True, choices=["user", "feedback", "project", "reference"])
    rm.add_argument("--reason", required=True)
    rm.add_argument("--name", help="slug memory đã có: ghi đè (gộp)")
    rm.add_argument("--new", action="store_true", help="vẫn tạo mới dù gần trùng")
    rm.set_defaults(fn=cmd_remember)
    pj = sub.add_parser("project")
    pjs = pj.add_subparsers(dest="sub", required=True)
    pa = pjs.add_parser("add")
    pa.add_argument("paths", nargs="*", default=["."])
    pa.add_argument("--owner", required=True)
    pa.set_defaults(fn=cmd_project)
    pl = pjs.add_parser("list")
    pl.add_argument("--registered", action="store_true")
    pl.set_defaults(fn=cmd_project)
    sub.add_parser("harvest").set_defaults(fn=cmd_harvest)
    rv = sub.add_parser("review")
    rvs = rv.add_subparsers(dest="action")
    for name in ("approve", "reject"):
        x = rvs.add_parser(name)
        x.add_argument("slugs", nargs="*")
        x.add_argument("--all", action="store_true", help="mọi memory trong inbox (approve: theo proposed_layer)")
        if name == "approve":
            x.add_argument("--to")
    rv.set_defaults(fn=cmd_review)
    cl = sub.add_parser("changelog", help="thay đổi mới hơn phiên bản đang chạy (đọc từ tag mới nhất)")
    cl.add_argument("--since", help="phiên bản bắt đầu (mặc định: đang chạy)")
    cl.set_defaults(fn=cmd_changelog)
    mg = sub.add_parser("migrate", help="nâng repo dữ liệu lên schema hiện tại của tool")
    mg.add_argument("--dry-run", action="store_true")
    mg.set_defaults(fn=cmd_migrate)
    im = sub.add_parser("import", help="kéo memory không có origin từ .agentctx/memories của một repo project vào inbox")
    im.add_argument("path", nargs="?", default=".")
    im.set_defaults(fn=cmd_import)
    ic = sub.add_parser("import-claudeai")
    ic.add_argument("--to")
    ic.set_defaults(fn=cmd_import_claudeai)
    m = sub.add_parser("mcp")
    ms = m.add_subparsers(dest="sub", required=True)
    ml = ms.add_parser("list")
    ml.add_argument("--agent")
    ml.add_argument("--project")
    ml.add_argument("--json", action="store_true")
    ml.set_defaults(fn=cmd_mcp)
    v = sub.add_parser("viz", help="build memory thành 1 file HTML để xem")
    v.add_argument("-o", "--out")
    v.add_argument("--open", action="store_true")
    v.set_defaults(fn=cmd_viz)
    a = p.parse_args(argv)
    t0, rc = time.time(), 1
    try:
        rc = int(a.fn(a) or 0)
        return rc
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 1
        raise
    finally:
        log_call(a, rc, t0)


def log_call(a, rc, t0):
    """Một dòng JSON mỗi lần gọi, để phân tích sau. Không ghi nội dung text (có thể lẫn secret), chỉ độ dài."""
    try:
        d = {k: v for k, v in vars(a).items() if k != "fn" and v not in (None, False)}
        if "text" in d:
            d["text"] = len(d["text"])
        row = dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S"), cwd=os.getcwd(), rc=rc, ms=int((time.time() - t0) * 1000), args=d)
        f = Path(os.environ.get("AGENTCTX_HOME", HOME / ".agentctx")) / "log.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")  # ponytail: không xoay file; cắt tay khi to
    except Exception:
        pass  # log hỏng không được làm hỏng lệnh


if __name__ == "__main__":
    sys.exit(main())
