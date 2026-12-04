"""Regenerate docs/img/*.svg (English and Vietnamese). Usage: python tools/gen_diagrams.py [out_dir]"""
import sys
from pathlib import Path
from xml.sax.saxutils import escape as e
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "docs/img"
INK, MUTE, LINE, BG = "#1f2937", "#6b7280", "#d1d5db", "#ffffff"
ACC, ACC_BG = "#2563eb", "#eff6ff"
GRN, GRN_BG = "#059669", "#ecfdf5"
AMB, AMB_BG = "#b45309", "#fffbeb"
FONT = "font-family=\"-apple-system,Segoe UI,Helvetica,Arial,sans-serif\""

def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{e(title)}" {FONT}>\n'
            f'<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{MUTE}"/></marker></defs>\n'
            f'<rect width="{w}" height="{h}" fill="{BG}"/>\n{body}</svg>\n')

def box(x, y, w, h, title, sub=None, fill=BG, stroke=LINE, tc=INK, r=10, mono=False, sw=1.5):
    s = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
    fam = ' font-family="Consolas,Menlo,monospace"' if mono else ""
    if sub:
        s += f'<text x="{x+w/2}" y="{y+h/2-3}" text-anchor="middle" font-size="14" font-weight="600" fill="{tc}"{fam}>{e(title)}</text>'
        s += f'<text x="{x+w/2}" y="{y+h/2+15}" text-anchor="middle" font-size="12" fill="{MUTE}">{e(sub)}</text>'
    else:
        s += f'<text x="{x+w/2}" y="{y+h/2+5}" text-anchor="middle" font-size="14" font-weight="600" fill="{tc}"{fam}>{e(title)}</text>'
    return s

def text(x, y, t, size=12, fill=MUTE, anchor="start", weight="400"):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{fill}">{e(t)}</text>'

def arrow(x1, y1, x2, y2, dash=False):
    d = ' stroke-dasharray="5 4"' if dash else ""
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{MUTE}" stroke-width="1.6" marker-end="url(#a)"{d}/>'

def elbow(x1, y1, x2, y2):
    mx = (x1 + x2) / 2
    return f'<path d="M{x1} {y1}H{mx}V{y2}H{x2}" fill="none" stroke="{MUTE}" stroke-width="1.6" marker-end="url(#a)"/>'

def group(x, y, w, h, label, stroke=LINE, tc=MUTE):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="none" stroke="{stroke}" stroke-width="1.5" stroke-dasharray="6 5"/>'
            + text(x + 16, y + 24, label, 12, tc, weight="700"))

T = {
 "en": dict(
  flow_title="How agentctx turns layers into agent files", layers="LAYERS (Markdown)", narrow="narrower wins",
  l=["global", "team", "user", "machine", "project"],
  l_sub=["shared defaults", "a team's rules", "yours", "one computer", "one repo"],
  sync="agentctx sync", sync_sub="merge, lint, render",
  mach="YOUR MACHINE", proj="PROJECT REPO (commit these)",
  m_files=[("~/.claude/CLAUDE.md", "block: global + user + machine"), ("~/.codex/AGENTS.md", "same block for Codex"), ("~/.claude/skills  ~/.agents/skills", "skills")],
  p_files=[("AGENTS.md", "generated block: team + project"), (".agentctx/memories/", "memories with origin"), (".claude/skills", "project skills")],
  mate="Teammates get these through git, no install needed",
  two_title="Two repositories", tool="TOOL REPO", tool_vis="public", data="DATA REPO", data_vis="yours, keep private",
  tool_items=["agentctx.py", "layers/global/"], data_items=["layers/users/<you>/", "layers/teams/<team>/", "layers/.../projects/", "inbox/ (memories to review)"],
  reads="reads", writes="writes", prof="profile.toml", prof_sub="repo = <data repo>",
  warn="No `repo` in the profile? Memories land in the public clone.",
  init_title="agentctx init on a new machine",
  steps=[("1", "Data repo", "create, clone or reuse"), ("2", "Profile", "profile.toml + machine layer"), ("3", "Shim", "agentctx in ~/.local/bin"), ("4", "Sync", "skills + instructions"), ("5", "Hooks", "optional, --hooks")],
  you="You", you_sub="commit and push the data repo so your other machines share it", never="init never commits for you",
 ),
 "vi": dict(
  flow_title="agentctx biến layer thành file cho agent như thế nào", layers="LAYER (Markdown)", narrow="hẹp hơn thắng",
  l=["global", "team", "user", "máy", "project"],
  l_sub=["mặc định dùng chung", "quy tắc của team", "của bạn", "một máy", "một repo"],
  sync="agentctx sync", sync_sub="gộp, lint, render",
  mach="MÁY CỦA BẠN", proj="REPO PROJECT (commit các file này)",
  m_files=[("~/.claude/CLAUDE.md", "block: global + user + máy"), ("~/.codex/AGENTS.md", "cùng block cho Codex"), ("~/.claude/skills  ~/.agents/skills", "skill")],
  p_files=[("AGENTS.md", "block sinh ra: team + project"), (".agentctx/memories/", "memory có origin"), (".claude/skills", "skill của project")],
  mate="Đồng nghiệp nhận qua git, không cần cài gì",
  two_title="Hai repo", tool="REPO CÔNG CỤ", tool_vis="công khai", data="REPO DỮ LIỆU", data_vis="của bạn, nên để private",
  tool_items=["agentctx.py", "layers/global/"], data_items=["layers/users/<bạn>/", "layers/teams/<team>/", "layers/.../projects/", "inbox/ (memory chờ duyệt)"],
  reads="đọc", writes="ghi", prof="profile.toml", prof_sub="repo = <repo dữ liệu>",
  warn="Profile không khai `repo`? Memory bị ghi vào bản clone công khai.",
  init_title="agentctx init trên máy mới",
  steps=[("1", "Repo dữ liệu", "tạo, clone hoặc dùng lại"), ("2", "Profile", "profile.toml + layer máy"), ("3", "Shim", "agentctx trong ~/.local/bin"), ("4", "Sync", "skill + instructions"), ("5", "Hook", "tùy chọn, --hooks")],
  you="Bạn", you_sub="commit và push repo dữ liệu để các máy khác dùng chung", never="init không bao giờ commit thay bạn",
 ),
}

def flow(t):
    W, H = 980, 520
    b = text(32, 40, t["flow_title"], 18, INK, weight="700")
    # layers column
    b += text(32, 80, t["layers"], 11, MUTE, weight="700")
    cols = [("#f3f4f6", LINE), ("#eff6ff", "#bfdbfe"), ("#eff6ff", "#bfdbfe"), ("#ecfdf5", "#a7f3d0"), ("#fffbeb", "#fde68a")]
    for i in range(5):
        y = 92 + i * 66
        b += box(32, y, 200, 54, t["l"][i], t["l_sub"][i], cols[i][0], cols[i][1], mono=True)
    b += text(132, 436, "▼ " + t["narrow"], 12, MUTE, "middle", "600")
    # sync
    b += box(330, 200, 170, 80, t["sync"], t["sync_sub"], ACC_BG, ACC, ACC, mono=True, sw=2)
    for i in range(5):
        b += f'<path d="M232 {119+i*66}H281V240H330" fill="none" stroke="{LINE}" stroke-width="1.5"/>'
    b = b.replace('marker-end="url(#a)"/>', 'marker-end="url(#a)"/>', 1)
    # outputs
    b += group(580, 70, 372, 190, t["mach"])
    for i, (f, d) in enumerate(t["m_files"]):
        y = 100 + i * 52
        b += box(596, y, 340, 44, f, d, BG, LINE, mono=True, r=8)
    b += group(580, 290, 372, 190, t["proj"], GRN, GRN)
    for i, (f, d) in enumerate(t["p_files"]):
        y = 320 + i * 52
        b += box(596, y, 340, 44, f, d, BG, "#a7f3d0", mono=True, r=8)
    b += elbow(500, 240, 580, 165) + elbow(500, 240, 580, 385)
    b += text(766, 502, t["mate"], 12, GRN, "middle", "600")
    return svg(W, H, b, t["flow_title"])

def two(t):
    W, H = 980, 400
    b = text(32, 40, t["two_title"], 18, INK, weight="700")
    b += group(32, 70, 310, 220, "")
    b += text(48, 96, t["tool"], 12, INK, weight="700") + text(48, 114, t["tool_vis"], 12, MUTE)
    for i, s_ in enumerate(t["tool_items"]):
        b += box(52, 132 + i * 56, 270, 44, s_, None, BG, LINE, mono=True, r=8)
    b += group(638, 70, 310, 220, "")
    b += text(654, 96, t["data"], 12, GRN, weight="700") + text(654, 114, t["data_vis"], 12, MUTE)
    for i, s_ in enumerate(t["data_items"]):
        b += box(658, 124 + i * 40, 270, 32, s_, None, BG, "#a7f3d0", mono=True, r=8)
    b += box(400, 78, 180, 64, t["prof"], t["prof_sub"], AMB_BG, "#fde68a", AMB, mono=True)
    b += box(400, 190, 180, 56, "agentctx", None, ACC_BG, ACC, ACC, mono=True, sw=2)
    b += f'<line x1="490" y1="142" x2="490" y2="190" stroke="{MUTE}" stroke-width="1.4" stroke-dasharray="4 3" marker-end="url(#a)"/>'
    b += arrow(342, 218, 398, 218)
    b += f'<line x1="638" y1="218" x2="582" y2="218" stroke="{GRN}" stroke-width="2" marker-end="url(#a)" marker-start="url(#a)"/>'
    b += f'<line x1="582" y1="218" x2="618" y2="218" stroke="none"/>'
    b += text(370, 208, t["reads"], 11, MUTE, "middle")
    b += text(610, 208, t["reads"] + " / " + t["writes"], 11, GRN, "middle", "700")
    b += f'<rect x="32" y="320" width="916" height="44" rx="10" fill="{AMB_BG}" stroke="#fde68a"/>'
    b += text(490, 347, t["warn"].replace("`", ""), 13, AMB, "middle", "600")
    return svg(W, H, b, t["two_title"])

def init(t):
    W, H = 980, 330
    b = text(32, 40, t["init_title"], 18, INK, weight="700")
    n = len(t["steps"]); w = 168; gap = 19
    for i, (num, head, sub) in enumerate(t["steps"]):
        x = 32 + i * (w + gap)
        opt = i == n - 1
        b += f'<rect x="{x}" y="86" width="{w}" height="120" rx="12" fill="{BG if opt else ACC_BG}" stroke="{LINE if opt else ACC}" stroke-width="1.5"{" stroke-dasharray=\"6 5\"" if opt else ""}/>'
        b += f'<circle cx="{x+26}" cy="116" r="14" fill="{MUTE if opt else ACC}"/><text x="{x+26}" y="121" text-anchor="middle" font-size="14" font-weight="700" fill="#fff">{num}</text>'
        b += text(x + 16, 156, head, 15, INK, weight="700")
        for j, line in enumerate(sub.split(" + ") if len(sub) > 22 else [sub]):
            b += text(x + 16, 178 + j * 16, line, 12, MUTE)
        if i < n - 1:
            b += arrow(x + w + 1, 146, x + w + gap - 1, 146)
    b += f'<rect x="32" y="240" width="916" height="58" rx="12" fill="{GRN_BG}" stroke="#a7f3d0"/>'
    b += text(56, 266, t["you"], 14, GRN, weight="700") + text(56, 286, t["you_sub"], 13, INK)
    b += text(924, 276, t["never"], 12, MUTE, "end")
    return svg(W, H, b, t["init_title"])

for lang, t in T.items():
    suf = "" if lang == "en" else ".vi"
    (OUT / f"layers-flow{suf}.svg").write_text(flow(t), encoding="utf-8", newline="\n")
    (OUT / f"two-repos{suf}.svg").write_text(two(t), encoding="utf-8", newline="\n")
    (OUT / f"init-flow{suf}.svg").write_text(init(t), encoding="utf-8", newline="\n")
print("ok")
