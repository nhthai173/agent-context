# agent-context: làm việc trong repo này

Cách dùng: [README.md](README.md). Mô hình chia sẻ (đọc [docs/concepts.vi.md](docs/concepts.vi.md) mục "Mô hình chia sẻ" trước khi suy đoán):

- Repo này (công khai) là công cụ + `layers/global`. Memories, layer user/team và đăng ký project nằm ở **repo dữ liệu riêng của từng người**, không dùng chung giữa các người.
- Đồng nghiệp nhận nội dung team qua file sinh ra **commit trong repo project** (`AGENTS.md`, `.agentctx/memories/`), không qua repo dữ liệu và không cần cài `agentctx`.
- Mỗi project có một nguồn (người duy trì). Block ghi `source`/`format`/`hash`; memory sinh ra mang `origin`. `sync` từ chối block của nguồn khác (`OWNER`, `--takeover` để nhận quyền), chỉ xoá/ghi lại file có origin của mình, giữ file không origin hoặc của nguồn khác (nhãn `[nguồn khác]`), và `import <path>` đưa file không origin vào inbox. Nội dung của hai nguồn không tự gộp.
- Ba loại phiên bản khác nhau ([docs/concepts.vi.md](docs/concepts.vi.md#phiên-bản)): schema repo dữ liệu (`agentctx.toml`, `agentctx migrate`), format file sinh ra (`format=` trong block), phiên bản tool. Đừng nhầm.
- Layer máy (`users/<u>/machines/<m>`) và layer user không bao giờ vào repo project.
- Chưa chắc người dùng dùng mô hình nào (repo dữ liệu chung hay riêng, ai là người duy trì): hỏi, đừng đoán.

## Dùng CLI, đừng viết shell ad-hoc

| Muốn biết / làm | Lệnh |
| --- | --- |
| Repo nào trên máy đã/chưa đăng ký, có `CLAUDE.md`/`AGENTS.md` chưa | `uv run agentctx.py project list [--registered]` |
| Đăng ký repo (nhiều path một lúc) | `uv run agentctx.py project add <path>... --owner teams/<t>\|users/<u>` |
| Layer nào đang có hiệu lực, file nào drift, inbox còn bao nhiêu | `uv run agentctx.py status` |
| Nội dung có lỗi / secret không | `uv run agentctx.py lint` |
| Sẽ ghi gì ra máy | `uv run agentctx.py sync --dry-run` |

- Chạy file bằng `uv run agentctx.py` hoặc `uv run tests/test_agentctx.py` (script header ép Python ≥3.11).
  `uv run python -c "import agentctx"` sẽ lấy Python hệ thống và lỗi `tomllib`.
- Thiếu lệnh cho việc đang làm tay lần thứ hai thì thêm subcommand vào `agentctx.py` kèm assert trong
  `tests/test_agentctx.py`, đừng lặp lại shell.
- `sync` không dry-run ghi vào `~/.claude`, `~/.codex` và các repo project: hỏi người dùng trước. Ngoại lệ: `remember` tự
  approve + commit file memory + `sync` không hỏi (giống native memory của harness), người dùng review qua `git log`.

## Test

`uv run tests/test_agentctx.py` — chạy trong HOME sandbox, an toàn. Mọi thay đổi logic phải có assert ở đây.

`uv run tools/bench_remember.py [reps] [arms] [base_ref]` — A/B chi phí ghi memory (native vs `remember`) bằng `claude -p` trong sandbox; chạy lại khi sửa block `propose-memory.md` hoặc output của `remember`. Tốn token thật (~$0.06/run).

## Secrets

- Không bao giờ in giá trị secret ra output. `uvx keyring get` ghi giá trị ra stdout; muốn kiểm tra thì so sánh
  (`[ "$(uvx keyring get s u)" = "$(…)" ] && echo ok`) hoặc đếm độ dài, đừng redirect stderr/stdout lung tung.
- Ghi vào keyring (`uvx keyring set`) là việc của người dùng.
- `lint` báo secret thì thay giá trị bằng tham chiếu (`uvx keyring get <service> <user>`, tên biến trong `.env`).
  Báo nhầm thì sửa `SECRET_RE` và thêm assert, đừng tắt lint.

## Hook watermarks-remover

Hook này báo nhầm các file memory (`scope_reason`, `author` là field bắt buộc của schema). Không chạy
`clean_file.py` lên `inbox/` hay `layers/`, vì sẽ làm hỏng frontmatter.
