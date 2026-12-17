# Changelog

Mỗi phiên bản một mục `## X.Y.Z — ngày`. Trước 1.0, tăng minor nghĩa là có thay đổi gây gián đoạn. Dòng `BREAKING:` luôn trỏ tới hướng dẫn trong [MIGRATION.md](docs/MIGRATION.md). Xem phiên bản đang chạy bằng `agentctx --version`, xem thay đổi mới bằng `agentctx changelog`.

## 0.2.3 — 2026-12-17

- Thêm hook `SessionStart` tùy chọn cho Codex (`codex_hooks = true`). Hook nhắc về memory khi mở, nối lại hoặc sau khi compact; không tự ghi memory.
- `remember`, `propose` và `review approve` từ chối layer không hợp lệ hoặc trỏ sang layer khác trước khi ghi memory.
- Khi sync hook, giữ nguyên cấu hình hiện có và từ chối ghi đè `hooks.json` nếu là symlink.
- Thêm kiểm thử Windows cho lệnh hook PowerShell, nhận diện hook của Codex và luồng `remember → commit → sync`.

## 0.2.2 — 2026-12-06

- Sửa: `status` không còn báo `stale` nhầm ở repo project có memory của nguồn khác (dựng bản mong muốn giống `sync`).

## 0.2.1 — 2026-12-04

- Thêm `agentctx init`: thiết lập máy mới bằng flag (không hỏi): ghi profile, tạo hoặc clone repo dữ liệu (`--create`, `--gh-create` luôn private), tạo layer máy, cài shim `agentctx` vào `~/.local/bin`, chạy sync. Không commit thay bạn.
- Thêm skill `agentctx-install` (hỏi repo dữ liệu, máy, mạng rồi gọi `init`).
- Thêm layer kind `hooks/*.json`; profile `hooks = true` cho `sync` merge hook vào `~/.claude/settings.json` (idempotent, giữ hook của bạn, có backup, từ chối khi JSON hỏng). Mặc định tắt.
- Sửa: `--help` và tiếng Việt không còn lỗi mã hóa cp1252 trên Windows.
- Tài liệu: README viết lại thành hai bản (`README.md` tiếng Anh, `README.vi.md` tiếng Việt); phần quy tắc chi tiết chuyển sang `docs/concepts.md` và `docs/concepts.vi.md`.

## 0.2.0 — 2026-12-04

- BREAKING: `sync` dừng khi layer dùng chung (global, team, project) chứa `this Mac`, đường dẫn riêng của máy (`/Users/<tên>`, `~/Desktop`...) hoặc khi block do nguồn khác ghi. Tạm tắt phần máy/đường dẫn bằng `strict_env = false`. Xem [docs/MIGRATION.md](docs/MIGRATION.md#v0.2).
- BREAKING: file sinh ra trong repo project đổi hình dạng (block có `format`, `source`, `hash`; mỗi memory có `origin`; mục "Môi trường"). Lần sync đầu tạo diff một lần trong mọi repo project. Xem [docs/MIGRATION.md](docs/MIGRATION.md#v0.2).
- BREAKING: repo dữ liệu có `agentctx.toml` (schema 2). Chạy `agentctx migrate`. Xem [docs/MIGRATION.md](docs/MIGRATION.md#v0.2).
- Thêm trục môi trường: mục "Máy hiện tại" trong block user-level, layer máy `users/<u>/machines/<m>`, field `network:`, lint cho tên máy/đường dẫn/IP.
- Thêm mô hình một nguồn cho mỗi project: owner guard (`--takeover`), `DRIFT` tự kiểm theo hash, memory có `origin`, `agentctx import`, marker nguồn cho skill.
- Thêm `agentctx migrate`, `agentctx changelog`, `agentctx --version`, và thông báo bản mới (kiểm tra tối đa một lần một ngày qua `git ls-remote --tags`, tắt bằng `update_check = false`).
- Sửa: sync lặp lại không còn tạo diff (bỏ ngày giờ khỏi `viz.html`); `DRIFT` không còn báo nhầm giữa hai máy của cùng một người.

## 0.1.0 — trước khi có CHANGELOG

- Bản đầu: layers, sync ra Claude Code và Codex, memories với inbox, skills, project scope.
