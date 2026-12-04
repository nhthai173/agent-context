# Chuyển sang cấu trúc có trục môi trường (máy, mạng)

Thay đổi này có hai nhóm người đọc. Xem mục của bạn.

- [Bạn dùng `agentctx` với repo dữ liệu riêng](#bạn-dùng-agentctx-với-repo-dữ-liệu-riêng): cần làm vài bước sau khi cập nhật công cụ.
- [Bạn chỉ làm việc trong repo project](#bạn-chỉ-làm-việc-trong-repo-project): không phải làm gì, chỉ cần biết diff mới trong `AGENTS.md` là gì.

## Có gì mới

1. **Mục "Máy hiện tại"** ở đầu block user-level (`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`): tên máy, hệ điều hành, mạng khai trong profile, và quy tắc "IP và đường dẫn trong memory thuộc về một máy hoặc mạng có tên, kiểm tra `hostname`, `ipconfig`/`ip route` trước khi dùng".
2. **Layer máy** `layers/users/<user>/machines/<machine>/{instructions,skills,memories}`: chỉ nạp vào file user-level của đúng máy đó, không bao giờ vào file project. Dành cho thứ chỉ đúng với một máy (đường dẫn, công cụ cài trên máy, instance đang chạy).
3. **Lint** bắt nội dung gắn với một máy hoặc mạng mà không nói rõ: `this Mac`, `/Users/<tên>`, `~/Desktop`, IP riêng thiếu `network:`. Chi tiết: README mục "Máy và mạng".
4. File project (`AGENTS.md`) có thêm mục **"Môi trường"** với cùng quy tắc kiểm tra. Mục này không chứa dữ kiện của máy nào.

## Bạn dùng `agentctx` với repo dữ liệu riêng

Lint chạy trên repo dữ liệu của bạn. Memory cũ có "this Mac" hay đường dẫn `/Users/...` ở layer dùng chung (global, team, `users/<u>/projects/`) sẽ khiến `sync` dừng, nên bạn cần sửa trước hoặc dùng công tắc chuyển tiếp bên dưới.

1. Cập nhật công cụ: `git pull` trong clone `agent-context`.
2. Thêm vào `~/.agentctx/profile.toml` (không bắt buộc, nhưng nên có):
   ```toml
   machine = "ten-may"                 # mặc định là hostname; đặt cho ổn định
   networks = ["home", "office"]       # mạng máy này hay ở, chỉ để hiện trong "Máy hiện tại"
   ```
3. Xem lint nói gì: `uv run agentctx.py lint`. Sửa các dòng `ERROR` theo bảng dưới. Dòng `WARN` thì nên sửa nhưng không chặn.
4. Xem trước: `uv run agentctx.py sync --dry-run`. Sẽ thấy `write` cho file user-level và cho `AGENTS.md` của từng project đã đăng ký (mục "Môi trường" mới).
5. `uv run agentctx.py sync`, rồi commit các file sinh ra trong repo project như mọi lần.

### Bảng quy đổi

| Lint báo | Làm gì |
| --- | --- |
| `'this Mac'`, `'máy này'`, `'on the Mac'`... | Viết tên máy thật (`máy "ten-may"`), hoặc chuyển memory sang `layers/users/<u>/machines/<machine>/memories/` nếu nó chỉ nói về chính máy đó |
| Đường dẫn `/Users/<tên>`, `C:\Users\`, `~/Desktop`, `~/Documents`, `~/Downloads` | Trong nội dung team/project: mô tả theo tên repo ("clone `edgelink`, tìm theo git remote"). Trong layer cá nhân: dùng placeholder (`<workspace>`) và ghi nghĩa của nó trong một memory ở layer máy |
| `IP riêng '...' mà thiếu field network:` | Thêm `network: <tên mạng>` vào frontmatter (ví dụ `network: office`). Cùng một dải IP có thể trùng ở nhiều nơi, nên nên có một memory liệt kê các mạng |
| `machine '...' không khớp layer nào` | Đặt `machine = "..."` trong profile cho khớp tên thư mục trong `machines/`, hoặc đổi tên thư mục |

Đường dẫn `/home/<user>` của server từ xa không bị tính.

### Chưa kịp sửa: công tắc chuyển tiếp

Thêm vào profile:

```toml
strict_env = false
```

Lỗi `ERROR` ở trên thành `WARN`, `sync` không dừng. Dùng tạm trong lúc sửa dần, rồi bỏ dòng này đi. Công tắc chỉ áp cho nhóm lỗi máy/đường dẫn này, không tắt kiểm tra secret hay frontmatter.

### Ghi memory mới

`propose` và `remember` đổi `this Mac` thành tên máy trong profile. Nếu nội dung có đường dẫn riêng của máy mà `--to` là layer dùng chung, lệnh dừng và gợi ý `--to users/<user>/machines/<machine>`. `harvest` làm tương tự và đề xuất layer máy khi memory nói về chính máy đó.

## Bạn chỉ làm việc trong repo project

Không cần cài hay làm gì. Lần sync tới của người đang duy trì repo sẽ tạo diff trong:

- `AGENTS.md`: thêm mục `## Môi trường` (quy tắc kiểm tra IP, đường dẫn trước khi dùng) và một số memory được viết lại cho độc lập với máy cụ thể (ví dụ nói "clone `edgelink`" thay vì một đường dẫn trên một máy).
- `.agentctx/memories/...`: nội dung tương ứng.

Hai thứ này được sinh ra, đừng sửa tay: sửa trong repo dữ liệu của người duy trì rồi sync lại.
Memory của một máy cá nhân (layer máy) và dữ kiện như tên máy không bao giờ vào repo project.
