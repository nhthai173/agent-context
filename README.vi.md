# agent-context

Viết quy tắc, skill và memory cho coding agent một lần, bằng Markdown thuần, rồi render ra Claude Code và Codex trên mọi máy và vào các repo project của bạn.

[English](README.md) | **Tiếng Việt**

`agentctx` là một script Python duy nhất (chỉ dùng thư viện chuẩn). Không có máy chủ, không có tiến trình chạy nền: bạn chạy `agentctx sync` và nó ghi các file mà mỗi agent đọc.

## Cách hoạt động

Nội dung của bạn nằm trong các **layer**, tức các thư mục chứa file Markdown. `sync` gộp các layer áp dụng được rồi render theo định dạng riêng của từng agent.

![agentctx sync gộp các layer thành file trên máy của bạn và trong repo project](docs/img/layers-flow.vi.svg)

```
layers/
  global/                 mặc định dùng chung (đi kèm repo này)
  teams/<team>/           quy tắc và memory của một team
  users/<bạn>/            của riêng bạn
  users/<bạn>/machines/<máy>/       chỉ cho một máy
  teams/<team>/projects/<repo>/     một project
```

Mỗi layer có thể chứa `instructions/`, `skills/`, `memories/` và (với layer cấp người dùng) `hooks/`. Khi các layer mâu thuẫn, layer hẹp hơn thắng: máy hơn user hơn team hơn global.

| Đầu ra | Nhận |
| --- | --- |
| `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md` (một block sinh ra) | layer global + user + máy |
| `~/.claude/skills`, `~/.agents/skills` | skill của global, các team của bạn, user và máy |
| `AGENTS.md`, `.agentctx/memories/`, `.claude/skills` của một project | layer team và layer project. Các file này được thiết kế để commit, nên đồng nghiệp nhận qua git mà không cần cài gì |

### Hai repo

![Repo công cụ công khai và repo dữ liệu private của bạn; agentctx đọc cả hai và chỉ ghi vào repo dữ liệu](docs/img/two-repos.vi.svg)

| | Repo công cụ (repo này, công khai) | Repo dữ liệu (của bạn, nên để private) |
| --- | --- | --- |
| Chứa | `agentctx.py` và `layers/global` | layer user, team, project của bạn và inbox memory |
| `agentctx` ghi vào | không bao giờ | luôn luôn |

**Đừng bỏ qua repo dữ liệu.** Nếu profile không khai `repo`, memory bị ghi vào chính bản clone công khai của repo này.

## Yêu cầu

- Python 3.11 trở lên và `git`
- [`uv`](https://docs.astral.sh/uv/) không bắt buộc. Không có thì chạy `python agentctx.py ...` thay cho `uv run agentctx.py ...`.
- Claude Code và/hoặc Codex. Hiện chỉ hỗ trợ hai agent này.

## Bắt đầu nhanh

Trên một máy mới:

```bash
git clone https://github.com/nhthai173/agent-context.git ~/code/agent-context
uv run ~/code/agent-context/agentctx.py init --repo ~/code/my-context-data --create --user me --machine my-pc --dry-run
```

![Năm bước của agentctx init](docs/img/init-flow.vi.svg)

Bỏ `--dry-run` để chạy thật. `init` làm các việc sau:

1. Tạo repo dữ liệu (`--create`), clone một repo (`--repo <git-url>`) hoặc dùng thư mục có sẵn. `--gh-create <tên>` tạo thêm repo GitHub private và push.
2. Ghi `~/.agentctx/profile.toml` và layer máy của bạn.
3. Cài shim `agentctx` vào `~/.local/bin`. Nó cảnh báo nếu thư mục đó chưa nằm trong `PATH`, và không bao giờ sửa shell hay registry của bạn.
4. Chạy `sync`.
5. Với `--hooks`, bật việc merge hook (xem [Hook](#hook)).

`init` không commit gì. Hãy commit và push repo dữ liệu để các máy khác dùng chung. Nếu dùng Claude Code, bạn chỉ cần nói "cài agent-context": skill `agentctx-install` đi kèm sẽ hỏi các giá trị và chạy `init` giúp.

Sau `init` đã có shim nên gõ được `agentctx ...`. `uv run <đường dẫn>/agentctx.py ...` là cùng một việc.

## Dùng hằng ngày

```bash
agentctx project add ~/work/app --owner teams/acme   # đăng ký project theo git remote
# thêm Markdown vào layers/<layer>/{instructions,skills,memories}/ trong repo dữ liệu
agentctx sync --dry-run
agentctx sync
```

Rồi commit các file `sync` đã ghi trong repo project. Project được nhận diện bằng git remote nên mọi clone và worktree đều khớp.

Agent tự lưu được điều học được: `agentctx remember --to <layer> --type <user|feedback|project|reference> --reason "<lý do>" "<fact>"` ghi một memory, commit vào repo dữ liệu và sync, không hỏi lại. Dùng `propose` nếu muốn đưa vào `inbox/` để duyệt.

Memory mới từ `remember` hoặc `propose` cần chỉ rõ `--to`; tool không tự đoán từ thư mục đang làm. Với `--name` đã tồn tại, bỏ `--to` thì giữ layer cũ. Đích hợp lệ là global, user/máy hiện tại, team trong profile hoặc có project đã đăng ký, hoặc một project đã đăng ký. Layer sai bị từ chối trước khi ghi hay commit. Memory project chỉ hiện trong checkout được tìm thấy khi sync.

## Lệnh

| Lệnh | Việc |
| --- | --- |
| `init` | Thiết lập máy mới: profile, layer máy, shim, sync. Flag: `--repo`, `--create`, `--gh-create`, `--user`, `--machine`, `--network`, `--team`, `--agents`, `--hooks`, `--codex-hooks`, `--no-shim`, `--force`, `--dry-run` |
| `sync [--dry-run] [--agent X] [--force] [--takeover]` | Render layer ra file agent, skill và file project. Dừng khi lint lỗi. Bỏ qua project có block bị sửa tay (`--force`), do nguồn khác ghi (`--takeover`) hoặc có format mới hơn |
| `status` | Block sinh ra nào bị drift, inbox đang chờ bao nhiêu memory |
| `lint` | Kiểm tra frontmatter, secret, memory trùng, `review_by` quá hạn, nội dung gắn với một máy hoặc mạng |
| `project add <path>... --owner teams/T\|users/U`, `project list` | Đăng ký repo; liệt kê repo tìm thấy trong `scan` |
| `propose`, `remember` | Thêm memory vào inbox, hoặc lưu thẳng |
| `review`, `review approve <slug>... [--to L]`, `review reject <slug>...` | Xử lý inbox |
| `harvest` | Copy memory native của Claude chưa có trong repo dữ liệu vào inbox |
| `import [path]` | Kéo các file memory đồng nghiệp thêm tay vào `.agentctx/memories/` của project vào inbox |
| `import-claudeai [--to L]` | Copy skill custom từ `~/.claude/skills/synced/` vào repo dữ liệu |
| `mcp list [--agent X] [--project P] [--json]` | Liệt kê MCP server, che giá trị env, header, token. MCP chỉ đọc: sync không quản lý MCP |
| `viz [-o FILE] [--open]` | Build mọi memory thành một trang HTML |
| `migrate [--dry-run]` | Nâng repo dữ liệu lên schema của tool |
| `changelog [--since V]` | Thay đổi mới hơn phiên bản đang chạy, `BREAKING:` đứng đầu |

Mỗi lần gọi được ghi vào `~/.agentctx/log.jsonl` (đối số và độ dài, không bao giờ ghi nội dung memory).

## Cấu hình

`~/.agentctx/profile.toml` là file cục bộ của máy, không commit.

```toml
user = "me"
repo = "~/code/my-context-data"            # repo dữ liệu của bạn: nơi duy nhất agentctx ghi
shared = ["~/code/agent-context"]          # repo chỉ đọc cung cấp thêm layer (repo này cấp layers/global)
agents = ["claude", "codex"]
teams = ["acme"]                           # skill của team được cài ở cấp user
machine = "my-pc"                          # chọn layers/users/<user>/machines/<machine>/; mặc định: hostname
networks = ["home", "office"]              # các mạng máy này hay ở; chỉ hiện trong header sinh ra
scan = ["~/work"]                          # nơi tìm checkout của project đã đăng ký (sâu 2 cấp)
hooks = false                              # true: sync merge hook của layer vào ~/.claude/settings.json
codex_hooks = false                        # true: bật hook nhắc memory riêng của Codex
write_user_level = true                    # false: sync không bao giờ đụng ~/.claude hay ~/.codex
# update_check = false                     # tắt thông báo bản mới
# strict_env = false                       # tạm hạ lỗi lint máy/đường dẫn xuống cảnh báo
```

Secret không bao giờ nằm trong repo dữ liệu. Giữ chúng trong keyring của hệ điều hành (`uvx keyring set <service> <user>`, `uvx keyring get <service> <user>`) và tham chiếu bằng tên.

## Hook

Một layer có thể mang hook của Claude Code dưới dạng `hooks/*.json` (chỉ layer cấp người dùng: global, user, máy). Khi `hooks = true`, `sync` merge chúng vào `~/.claude/settings.json`: thêm handler chưa có, giữ hook của bạn, lưu bản backup `settings.json.agentctx.bak`, từ chối đụng vào file không phải JSON hợp lệ, và chỉ gỡ handler do nó thêm khi layer bỏ hook.

Mặc định tắt vì hook chạy lệnh tự động. Chỉ bật cho những repo bạn tin. File `precompact-propose-memory.json` đi kèm nhắc agent chạy `remember` trước khi context bị nén.

Với Codex local, bật riêng `codex_hooks = true` trong profile (hoặc `init --codex-hooks` trên máy mới). Xem trước bằng `agentctx sync --agent codex --dry-run`, sau đó sync và dùng `/hooks` trong Codex để duyệt và trust hook. Lời nhắc được merge vào `$CODEX_HOME/hooks.json` (mặc định `~/.codex/hooks.json`). Hook khác được giữ nguyên và file cũ được backup một lần. Nếu `hooks.json` là symlink, sync báo lỗi và giữ nguyên cả link lẫn file đích. Đặt `codex_hooks = false` rồi sync để gỡ đúng mục do agentctx thêm. Profile có `hooks = true` không tự bật hook Codex khi nâng cấp.

Hook Codex chạy ở `SessionStart` lúc mở, nối lại hoặc sau khi compact. Khác với `PreCompact` của Claude, lời nhắc được đưa vào lượt gọi model tiếp theo; hook không tự chạy `remember`, ghi memory hay commit. Chỉ áp dụng cho phiên local, không áp dụng cho tác vụ do cloud điều phối.

## Khái niệm

Đây là bản ngắn, quy tắc đầy đủ ở [docs/concepts.vi.md](docs/concepts.vi.md).

- **Một nguồn cho mỗi project.** Block sinh ra trong `AGENTS.md` của project lấy từ repo dữ liệu của người chạy `sync`. Block của nguồn khác bị từ chối (`OWNER`) trừ khi người duy trì mới chạy `sync --takeover`. Block bị sửa tay được báo là `DRIFT`.
- **Memory và inbox.** Memory là file Markdown có frontmatter. Memory mới vào `inbox/` và chuyển sang một layer khi bạn duyệt. Bản sinh ra mang `origin` để `sync` chỉ ghi lại phần của mình.
- **Máy và mạng.** Layer chia theo ai và cái gì; trục thứ hai là nơi bạn chạy. Block cấp user sinh ra bắt đầu bằng header "máy hiện tại". Layer máy chứa dữ kiện của một máy. Lint từ chối `this Mac`, đường dẫn thư mục home và IP riêng thiếu field `network:` ở layer dùng chung.
- **Ba loại phiên bản.** Repo dữ liệu có `schema`, file sinh ra có `format`, tool có phiên bản. Ba thứ đổi độc lập. Xem [docs/concepts.vi.md](docs/concepts.vi.md#phiên-bản).

## Cập nhật

`sync` và `status` in một dòng khi repo này có tag mới hơn. Việc kiểm tra chạy tối đa một lần một ngày, hết hạn sau ba giây, im lặng khi offline và tắt được (`update_check = false` hoặc `AGENTCTX_NO_UPDATE_CHECK=1`). Không gì tự cập nhật: bản mới đổi cả mã lẫn `layers/global`, thứ đi thẳng vào prompt của agent. Đọc `agentctx changelog`, rồi `git log` và `git diff -- layers/global`, rồi `git pull --ff-only` và `agentctx sync --dry-run`. Nâng từ bản cũ: [docs/MIGRATION.md](docs/MIGRATION.md).

## Lưu ý theo nền tảng

- Bộ test chạy pass trên Windows 11 (Python 3.13, Git for Windows). Linux và macOS chưa chạy qua bộ test.
- Trong `profile.toml` viết đường dẫn Windows bằng `/` hoặc trong nháy đơn (`'C:\Users\me\data'`). Dấu `\` trong nháy kép là escape của TOML.
- `harvest` chưa giải mã được đường dẫn project bắt đầu bằng ký tự ổ đĩa. Các lệnh khác không bị ảnh hưởng.
- Tiêu đề, nhãn và thông báo của CLI sinh ra hiện đều bằng tiếng Việt.

## Xử lý sự cố

- **`sync` dừng vì lỗi lint.** Chạy `agentctx lint`. Nội dung gắn với một máy hay đường dẫn ở layer dùng chung là lỗi: chuyển sang layer máy của bạn.
- **Layer máy không được nạp.** `machine` (mặc định: hostname) phải khớp một thư mục trong `machines/`. `lint` cảnh báo khi không khớp.
- **Một project bị bỏ qua.** `DRIFT`: block bị sửa tay (`--force` để ghi đè). `OWNER`: nguồn khác đã ghi (`--takeover`). `FORMAT`: do tool mới hơn ghi, hãy cập nhật.
- **`remember` thoát mã 3 (`BUSY`).** Một `remember` khác đang giữ khoá; chưa ghi gì, thử lại.

## Đóng góp

Chạy `uv run tests/test_agentctx.py` (dùng thư mục home sandbox). Thay đổi người dùng thấy được cần một mục trong [CHANGELOG.md](CHANGELOG.md); thay đổi làm hỏng cấu hình cũ cần thêm một bước trong [docs/MIGRATION.md](docs/MIGRATION.md). Đừng đưa tên người, host hay đường dẫn cá nhân vào `layers/global` hoặc test. Các hình trong `docs/img/` được sinh tự động: sửa `tools/gen_diagrams.py` rồi chạy `python tools/gen_diagrams.py`.

## Giấy phép

[MIT](LICENSE)
