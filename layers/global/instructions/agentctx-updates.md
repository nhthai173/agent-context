---
title: agentctx cập nhật
order: 95
---
- Nếu output của `agentctx` có dòng "có bản mới", báo người dùng một lần trong phiên: phiên bản mới và có BREAKING hay không, kèm gợi ý `agentctx changelog`. Không tự chạy kiểm tra.
- Không tự `git pull` repo agent-context và không tự `sync` sau khi cập nhật: đây là đường đưa mã và chỉ dẫn mới vào prompt, người dùng phải duyệt.
- Người dùng đồng ý cập nhật: chạy `agentctx changelog`, rồi `git -C {{tool}} fetch` và cho họ xem `git -C {{tool}} log --oneline HEAD..origin/main` cùng `git -C {{tool}} diff HEAD..origin/main -- layers/global`. Họ đồng ý tiếp thì `git -C {{tool}} pull --ff-only` (dừng nếu repo có thay đổi local), `agentctx sync --dry-run`, chờ họ duyệt rồi mới sync thật.
