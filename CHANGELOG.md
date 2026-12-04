# Changelog

Mỗi phiên bản một mục `## X.Y.Z — ngày`. Trước 1.0, tăng minor nghĩa là có thay đổi gây gián đoạn. Dòng `BREAKING:` luôn trỏ tới hướng dẫn trong [MIGRATION.md](MIGRATION.md). Xem phiên bản đang chạy bằng `agentctx --version`, xem thay đổi mới bằng `agentctx changelog`.

## 0.2.0 — 2026-12-04

- BREAKING: `sync` dừng khi layer dùng chung (global, team, project) chứa `this Mac`, đường dẫn riêng của máy (`/Users/<tên>`, `~/Desktop`...) hoặc khi block do nguồn khác ghi. Tạm tắt phần máy/đường dẫn bằng `strict_env = false`. Xem [MIGRATION.md](MIGRATION.md#v0.2).
- BREAKING: file sinh ra trong repo project đổi hình dạng (block có `format`, `source`, `hash`; mỗi memory có `origin`; mục "Môi trường"). Lần sync đầu tạo diff một lần trong mọi repo project. Xem [MIGRATION.md](MIGRATION.md#v0.2).
- BREAKING: repo dữ liệu có `agentctx.toml` (schema 2). Chạy `agentctx migrate`. Xem [MIGRATION.md](MIGRATION.md#v0.2).
- Thêm trục môi trường: mục "Máy hiện tại" trong block user-level, layer máy `users/<u>/machines/<m>`, field `network:`, lint cho tên máy/đường dẫn/IP.
- Thêm mô hình một nguồn cho mỗi project: owner guard (`--takeover`), `DRIFT` tự kiểm theo hash, memory có `origin`, `agentctx import`, marker nguồn cho skill.
- Thêm `agentctx migrate`, `agentctx changelog`, `agentctx --version`, và thông báo bản mới (kiểm tra tối đa một lần một ngày qua `git ls-remote --tags`, tắt bằng `update_check = false`).
- Sửa: sync lặp lại không còn tạo diff (bỏ ngày giờ khỏi `viz.html`); `DRIFT` không còn báo nhầm giữa hai máy của cùng một người.

## 0.1.0 — trước khi có CHANGELOG

- Bản đầu: layers, sync ra Claude Code và Codex, memories với inbox, skills, project scope.
