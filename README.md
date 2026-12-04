# agent-context

Kho instructions / skills / memories dùng chung cho Claude Code và Codex. Script `agentctx.py` (chỉ dùng stdlib, chạy bằng `uv run`) render nội dung đó ra định dạng riêng của từng agent.

## Mục đích và mô hình chia sẻ

**Mục đích**: viết tri thức cho agent (quy tắc làm việc, skill, memory) một lần, ở một nơi, để Claude Code và Codex trên mọi máy, và agent chạy trên cloud, đều có cùng context. `agentctx` chỉ render nội dung đó ra định dạng riêng của từng agent; nó không phải dịch vụ chạy nền và không có máy chủ.

**Cái gì của ai**

| | Repo công cụ (`agent-context`, công khai) | Repo dữ liệu (của riêng mỗi người, nên để private) |
| --- | --- | --- |
| Chứa | `agentctx.py`, `layers/global` (instructions và skill dùng chung) | `layers/users/<tôi>`, `layers/teams/<team>`, đăng ký project, `inbox/`, memories |
| Ai thấy | Mọi người | Chỉ chủ repo. Riêng layer team và project được xuất ra repo project khi sync, nên ai đọc được repo project đều đọc được phần đó |
| Nguồn của memory (`propose`/`remember` ghi vào) | Không bao giờ | Có, đây là nguồn duy nhất. Bản sinh ra thì `sync` ghi thêm vào `~/.agentctx/rendered` và vào repo project |

**Nội dung đi tới đâu**

- **Máy của bạn**: block trong `~/.claude/CLAUDE.md` (và `~/.codex/AGENTS.md`) gồm global + user + layer máy; skill vào `~/.claude/skills`, `~/.agents/skills`.
- **Repo project**: `AGENTS.md` (block sinh ra), `CLAUDE.md` (`@AGENTS.md`), `.agentctx/memories/`, `.claude/skills`. Instructions và memories của layer team (owner của project) và layer project đi vào đây; `.claude/skills` chỉ nhận skill của layer project. Layer global, user và máy thì không (trừ quy tắc "Môi trường", là văn bản chung do tool chèn). Các file này **được commit**.
- **Đồng nghiệp** nhận instructions và memories của team qua repo project bằng git, không cần cài `agentctx`. Skill của layer team không vào repo project: chỉ người chạy `agentctx` có `teams = [...]` trong profile mới có chúng ở `~/.claude/skills`; Codex không nhận skill project. Người cài `agentctx` còn có global và layer của chính họ.

**Giả định quan trọng: mỗi project có một nguồn sự thật.** Block trong `AGENTS.md` và thư mục `.agentctx/memories/` là file sinh ra từ repo dữ liệu của *người chạy sync*, và bị ghi đè toàn bộ ở mỗi lần sync. Hệ quả:

- Memories của nhiều người **không tự gộp**. Hai người có repo dữ liệu khác nhau cùng sync vào một repo project thì người sync sau xoá phần của người trước khỏi `AGENTS.md` và `.agentctx/memories/`. Người trước, ở lần sync kế, gặp `DRIFT` vì block đã bị ghi lại sau lần ghi cuối của máy mình (`sync` so block với hash lưu ở máy mình). Điều này xảy ra với bất kỳ ai hoặc máy nào khác ghi block, kể cả chính bạn dùng hai máy (Mac và Windows) cùng sync một project. Đã kiểm chứng bằng mô phỏng hai người, ngày 2026-12-04.
- Khuyến nghị: mỗi project (hoặc team) có **một người duy trì** chạy sync vào repo project. Người khác muốn thêm memory cho team thì gửi cho người duy trì (PR hoặc yêu cầu) để họ thêm vào repo dữ liệu của họ, không tự sync vào repo project.
- `shared` trong profile chỉ cho thêm instructions và skill chỉ đọc. Memories không dùng chung qua `shared`, nên chưa có cách để nhiều người cùng ghi memory team vào một kho chung.
- Những người cùng sync vào một repo project nên dùng cùng phiên bản `agentctx`, vì phiên bản khác nhau render block khác nhau và tạo diff qua lại.

**Giới hạn đã biết**: khi `sync` gặp `DRIFT` ở file project, thư mục `.agentctx/memories/` vẫn bị ghi lại trước khi block bị từ chối cập nhật, nên hai thứ có thể lệch nhau cho tới khi chạy `sync --force`.

## Hai repo: công cụ (repo này) và dữ liệu của bạn

Repo này chỉ chứa công cụ và `layers/global` (skill + instructions dùng chung). **Memories, instructions cá nhân và project của bạn nằm ở một repo riêng** (nên để private). Đừng bỏ qua bước này: nếu không khai `repo` trong profile, `agentctx` mặc định ghi memory vào chính bản clone này, tức vào repo public.

## Cài đặt

```bash
git clone https://github.com/nhthai173/agent-context.git ~/code/agent-context   # công cụ (repo này)
mkdir ~/code/my-context-data && git -C ~/code/my-context-data init              # dữ liệu riêng của bạn
```

Tạo `~/.agentctx/profile.toml`, rồi xem trước và chạy sync:

```bash
uv run ~/code/agent-context/agentctx.py sync --dry-run
uv run ~/code/agent-context/agentctx.py sync
```

## Dùng

1. `~/.agentctx/profile.toml` (không commit):
   ```toml
   user = "me"
   repo = "~/code/my-context-data"          # repo riêng của bạn: memories, inbox, users/, teams/ (nơi duy nhất được ghi)
   shared = ["~/code/agent-context"]        # repo công cụ này: layers/global dùng chung, chỉ đọc
   agents = ["claude", "codex"]
   teams = ["acme"]          # skill của team này được cài ở user-level
   scan = ["~/Desktop"]          # tìm checkout của project đã đăng ký (sâu 2 cấp)
   write_user_level = true       # false = sync chỉ đọc, không ghi ~/.claude/CLAUDE.md hay ~/.codex/AGENTS.md
   machine = "me-laptop"         # tên máy này (mặc định: hostname); chọn layer users/<user>/machines/<machine>/
   networks = ["home", "acme-office"]   # mạng máy này hay ở, chỉ hiện trong mục "Máy hiện tại"
   # strict_env = false           # tạm thời: lỗi máy/đường dẫn của lint chỉ cảnh báo (xem MIGRATION.md)
   ```
2. Đăng ký project (nhận diện bằng git remote, mọi clone/worktree đều khớp):
   `uv run agentctx.py project add ~/Desktop/acme/app --owner teams/acme`
3. Thêm nội dung vào `layers/<layer>/{instructions,skills,memories}/` (repo dữ liệu riêng chứa layer của bạn; repo này chỉ giữ `layers/global`).
4. `uv run agentctx.py sync --dry-run`, rồi `uv run agentctx.py sync`. Commit file sinh ra trong repo project.

| Lệnh | Việc |
| --- | --- |
| `sync [--dry-run] [--agent X] [--force]` | Ghi managed block + skills + memories. Dừng nếu lint lỗi hoặc block bị sửa tay (`--force` để ghi đè) |
| `status` | Block nào drift, inbox có bao nhiêu memory, skill `custom` nào lệch so với claude.ai |
| `lint` | Frontmatter, secret, memory trùng, `review_by` quá hạn, nội dung gắn với một máy/mạng mà không nói rõ (xem "Máy và mạng") |
| `project add [path...] --owner teams/T\|users/U` | Đăng ký repo vào `layers/<owner>/projects/<repo>/project.toml` |
| `project list [--registered]` | Repo git trong `scan`: layer đã đăng ký, có `CLAUDE.md`(`C@` = đã import AGENTS.md)/`AGENTS.md` chưa |
| `propose --to L --type T --reason R "text"` | Tạo memory trong `inbox/` |
| `remember --to L --type T --reason R "text" [--name slug \| --new]` | Agent tự ghi: approve + commit riêng file memory + `sync`, không hỏi. Gần trùng (≥0.3) thì exit 2 kèm `similar:`, gộp bằng `--name`. Review qua `git log`. Một lần chỉ một `remember` (khoá `.remember.lock`); kẻ đến sau chờ ≤15s rồi exit 3 (`BUSY`, chưa ghi gì) |
| `harvest` | Copy memory native của Claude (`~/.claude/projects/*/memory/*.md`) chưa có trong repo vào `inbox/` |
| `review` | Liệt kê inbox kèm scope gợi ý (`⚠ scope?` khi lệch với `proposed_layer`) |
| `review approve <slug>... [--to L]` / `review reject <slug>...` (hoặc `--all`) | Duyệt (chuyển sang `layers/<L>/memories/`, `--all` theo `proposed_layer`) hoặc xoá; slug bị reject ghi vào `inbox/.rejected` để `harvest` không kéo lại |
| `import-claudeai [--to L]` | Copy skill `custom` từ `~/.claude/skills/synced/` vào repo (mặc định `users/<user>`) |
| `mcp list [--agent X] [--project P] [--json]` | Liệt kê MCP server (env/header/token che thành `***`) |

Secret: không ghi vào repo; lưu bằng `uvx keyring set <service> <user>` (Keychain / Windows Credential Manager / Secret Service), tham chiếu bằng `uvx keyring get <service> <user>`.

Test: `uv run test_agentctx.py`. Chưa làm: xác minh path skills Codex, chạy thử trên Windows/Linux, sync MCP.

Hook PreCompact nhắc agent chạy `remember` trước khi context bị nén: `layers/global/hooks/precompact-propose-memory.json` có snippet, merge key `PreCompact` vào `~/.claude/settings.json` `hooks`. `sync` không tự áp (hook chưa phải loại nội dung của layer).

## Máy và mạng

Đang cập nhật từ bản cũ? Xem [MIGRATION.md](MIGRATION.md).

Layer chia theo *ai/cái gì* (global, team, user, project). Trục thứ hai là *môi trường chạy*: máy nào, mạng nào. Có ba cơ chế:

- **Header "Máy hiện tại"** ở đầu block user-level: tên máy, hệ điều hành, shell, mạng khai trong profile, kèm quy tắc "IP/đường dẫn trong memory thuộc về một máy hoặc mạng có tên; kiểm tra `hostname`, `ipconfig`/`ip route` trước khi dùng, không ở đúng mạng thì dùng DDNS hoặc lệnh dò tìm".
- **Layer máy** `layers/users/<user>/machines/<machine>/{instructions,skills,memories}`: chỉ nạp vào file user-level của máy có `machine = "<machine>"` trong profile, ưu tiên cao nhất, và không bao giờ vào file project (không bị commit chung). Đặt ở đây những thứ như phiên bản công cụ cài trên máy, instance đang chạy, sự cố của riêng máy.
- **Lint**:
  - Ở layer dùng chung (global, team, `users/<u>/projects/`), `this Mac`/`on the Mac`/`máy này`/`my machine`/`this PC` hoặc đường dẫn `/Users/<tên>`, `C:\Users\`, `~/Desktop|Documents|Downloads` là ERROR (sync dừng). Ở layer `users/<u>` thường là WARN. Layer máy không bị kiểm tra.
  - IP riêng (`192.168.x.x`, `10.x`, `172.16-31.x`) mà thiếu field `network: <tên mạng>` trong frontmatter là WARN.
  - Đường dẫn `/home/<user>` của server từ xa không bị tính. Nội dung team/project nên mô tả clone theo tên repo ("clone `edgelink`"), không dùng placeholder mà teammate hoặc cloud agent không biết nghĩa.
  - `network:` hiện trong index memory (`[tên mạng] mô tả`) và trên tiêu đề instruction, để agent thấy. File project (AGENTS.md) có mục "Môi trường" với cùng quy tắc kiểm tra, không chứa dữ kiện của máy nào.
  - `lint`/`sync` cảnh báo khi `machine` (mặc định hostname) không khớp thư mục nào trong `machines/`: layer máy khi đó không được nạp.

`propose`/`remember` thay `this Mac` bằng tên máy và từ chối ghi vào layer dùng chung nếu nội dung gắn với máy (gợi ý `--to users/<user>/machines/<machine>`). `harvest` làm tương tự và đề xuất layer máy.

## Windows

Đã chạy `test_agentctx.py` trên Windows 11 (Python 3.13, Git for Windows) và pass. Lưu ý:

- Trong `profile.toml` viết đường dẫn bằng dấu `/` hoặc dấu nháy đơn (`'C:\Users\me\data'`). Dấu `\` trong nháy kép bị TOML hiểu là escape và báo lỗi.
- Nhập memory gốc của Claude (`import`) chưa hỗ trợ đường dẫn có ổ đĩa; các lệnh còn lại không bị ảnh hưởng.
- Chưa có `uv` thì chạy thẳng `python agentctx.py ...` (chỉ cần Python >= 3.11).
