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

**Giả định quan trọng: mỗi project có một nguồn sự thật (một người duy trì).** Block trong `AGENTS.md` và `.agentctx/memories/` là file sinh ra từ repo dữ liệu của *người chạy sync*. Mỗi repo dữ liệu có một id nguồn ngẫu nhiên trong file `agentctx.toml` (sync tạo lần đầu; **commit file này** để mọi máy của bạn dùng chung một nguồn). Block ghi `format`, `source` và `hash` của chính nó, và `sync` làm theo các quy tắc sau:

- **Chủ block**: block do nguồn khác ghi bị từ chối (`OWNER`) và project được giữ nguyên, kể cả memories và skills. Người duy trì mới chạy `sync --takeover`.
- **DRIFT tự kiểm**: block bị coi là sửa tay khi nội dung không khớp hash của chính nó. Không còn phụ thuộc máy hay người ghi, nên bạn dùng hai máy (Mac và Windows) cùng sync một project không bị báo nhầm. Kiểm tra này chạy trước mọi thao tác ghi: project đang `DRIFT` thì memories và skills của nó cũng không bị đụng.
- **Memory có xuất xứ**: mỗi file sinh ra trong `.agentctx/memories/` mang `origin: <source>`. `sync` chỉ ghi lại hoặc xoá file có origin của mình. File không có origin (đồng nghiệp thêm tay hoặc qua PR) hoặc của nguồn khác được giữ lại và vẫn hiện trong index với nhãn `[nguồn khác]`. File trùng tên với origin khác báo `CONFLICT` và giữ bản kia (`--takeover` để ghi đè). File không có origin mà trùng tên với memory của bạn được coi là bản cũ của chính bạn và được thay.
- **Đồng nghiệp đóng góp memory**: thêm một file `.md` vào `.agentctx/memories/<layer>/` bằng PR trong repo project. Người duy trì chạy `agentctx import <đường dẫn project>` để đưa các file không có origin vào `inbox/`, rồi `review approve`. Lần `sync` sau gắn `origin` cho nó.
- **Skill** trong `.claude/skills` có marker ghi nguồn; skill do nguồn khác ghi không bị ghi đè hay xoá (trừ `--takeover`).
- **Format**: block có `format` cao hơn tool đang chạy hiểu thì không bị ghi đè (`FORMAT`, hãy cập nhật tool). Cùng `format` thì sinh ra cùng byte, không có ngày giờ, nên mỗi lần sync lại không tạo diff.

Vẫn **không** có gộp nội dung: hai nguồn cùng ghi một memory thì giữ bản của nguồn đầu tiên. `shared` trong profile chỉ cho thêm instructions và skill chỉ đọc, memories không dùng chung qua `shared`.

## Phiên bản: ba thứ khác nhau

| Thứ | Nằm ở đâu | Cho biết gì | Khi nào đổi |
| --- | --- | --- | --- |
| **Schema** | `agentctx.toml` trong repo dữ liệu (`schema = N`) | Cấu trúc repo dữ liệu: layer, field frontmatter (`network`, `review_by`, `origin`...), `project.toml` | Khi cách tổ chức repo dữ liệu đổi |
| **Format** | Dòng đầu của block sinh ra (`format=N`) | Hình dạng file sinh ra trong repo project (block, `.agentctx/memories`) | Khi file sinh ra đổi hình dạng |
| **Phiên bản tool** | `VERSION` trong `agentctx.py`, tag `vX.Y.Z` | Mã `agentctx.py` đang chạy (`agentctx --version`) | Mỗi lần phát hành; trước 1.0, tăng minor là có thay đổi gây gián đoạn |

Schema hiện tại là **2** (schema 1: repo dữ liệu chưa có `agentctx.toml`; schema 2 thêm layer máy, `network:`, `origin`). Quy tắc:

- Repo dữ liệu có schema **mới hơn** tool hiểu: `sync` từ chối và nhắc cập nhật tool. Không ghi gì.
- Schema **cũ hơn**: `sync`, `lint`, `status` cảnh báo; chạy `agentctx migrate` để nâng (có `--dry-run`). Migrate không sửa nội dung có sẵn của bạn: nó chạy từng bước từ schema hiện tại lên schema của tool rồi ghi `schema` mới vào `agentctx.toml`. `lint` cho biết chỗ nên chỉnh.
- Repo dữ liệu mới, chưa có thư mục `layers/`, bắt đầu ở schema hiện tại. Repo đã có `layers/` mà chưa có `agentctx.toml` được coi là schema 1.
- Một file sinh ra có `format` cao hơn tool hiểu thì không bị ghi đè (`FORMAT`).

### Biết khi có bản mới

`sync` và `status` in một dòng khi repo công cụ có tag mới hơn, ví dụ `agentctx 0.3.0 có bản mới (đang dùng 0.2.0, có BREAKING): xem agentctx changelog`. Chi tiết:

- Tối đa một lần một ngày (kết quả lưu trong `~/.agentctx/state.json`), bằng `git ls-remote --tags` với giới hạn 3 giây; offline thì im lặng. Tắt bằng `update_check = false` trong profile hoặc biến môi trường `AGENTCTX_NO_UPDATE_CHECK=1`.
- `agentctx changelog [--since V]` hiện các mục CHANGELOG mới hơn, dòng `BREAKING:` đứng đầu.
- Không có gì tự cập nhật: không tự pull, không tự chạy mã mới, không tự sync. Cập nhật đổi cả mã lẫn `layers/global` (nội dung đi thẳng vào prompt của agent), nên bạn duyệt `git log` và `git diff -- layers/global` trước khi `git pull --ff-only`, rồi `sync --dry-run`.
- Agent đọc được dòng thông báo trong output và báo lại cho bạn nhờ `layers/global/instructions/agentctx-updates.md`; agent không tự kiểm tra và không tự cập nhật.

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
   # update_check = false       # tắt thông báo bản mới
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
| `sync [--dry-run] [--agent X] [--force] [--takeover]` | Ghi managed block + skills + memories. Dừng nếu lint lỗi. Một project bị bỏ qua khi block bị sửa tay (`--force` để ghi đè), do nguồn khác ghi (`--takeover`) hoặc có format mới hơn |
| `status` | Block nào drift, inbox có bao nhiêu memory, skill `custom` nào lệch so với claude.ai |
| `lint` | Frontmatter, secret, memory trùng, `review_by` quá hạn, nội dung gắn với một máy/mạng mà không nói rõ (xem "Máy và mạng") |
| `project add [path...] --owner teams/T\|users/U` | Đăng ký repo vào `layers/<owner>/projects/<repo>/project.toml` |
| `project list [--registered]` | Repo git trong `scan`: layer đã đăng ký, có `CLAUDE.md`(`C@` = đã import AGENTS.md)/`AGENTS.md` chưa |
| `propose --to L --type T --reason R "text"` | Tạo memory trong `inbox/` |
| `remember --to L --type T --reason R "text" [--name slug \| --new]` | Agent tự ghi: approve + commit riêng file memory + `sync`, không hỏi. Gần trùng (≥0.3) thì exit 2 kèm `similar:`, gộp bằng `--name`. Review qua `git log`. Một lần chỉ một `remember` (khoá `.remember.lock`); kẻ đến sau chờ ≤15s rồi exit 3 (`BUSY`, chưa ghi gì) |
| `harvest` | Copy memory native của Claude (`~/.claude/projects/*/memory/*.md`) chưa có trong repo vào `inbox/` |
| `review` | Liệt kê inbox kèm scope gợi ý (`⚠ scope?` khi lệch với `proposed_layer`) |
| `review approve <slug>... [--to L]` / `review reject <slug>...` (hoặc `--all`) | Duyệt (chuyển sang `layers/<L>/memories/`, `--all` theo `proposed_layer`) hoặc xoá; slug bị reject ghi vào `inbox/.rejected` để `harvest` không kéo lại |
| `changelog [--since V]` | Các mục CHANGELOG mới hơn phiên bản đang chạy (đọc từ tag mới nhất), `BREAKING:` đứng đầu |
| `migrate [--dry-run]` | Nâng repo dữ liệu lên schema hiện tại của tool |
| `import [path]` | Kéo memory không có `origin` trong `.agentctx/memories/` của một repo project (đồng nghiệp thêm tay) vào `inbox/` |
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
