# Hướng dẫn chuyển phiên bản

Mỗi mục là một lần chuyển. Xem `agentctx --version` để biết bạn đang ở phiên bản nào, [CHANGELOG.md](../CHANGELOG.md) để biết thay đổi.

<a id="v0.2"></a>
## 0.1 → 0.2: trục môi trường, một nguồn cho mỗi project, schema

Thay đổi này có hai nhóm người đọc. Xem mục của bạn.

- [Bạn dùng `agentctx` với repo dữ liệu riêng](#bạn-dùng-agentctx-với-repo-dữ-liệu-riêng): cần làm vài bước sau khi cập nhật công cụ.
- [Bạn chỉ làm việc trong repo project](#bạn-chỉ-làm-việc-trong-repo-project): không phải làm gì, chỉ cần biết diff mới trong `AGENTS.md` là gì.

### Có gì mới

1. **Mục "Máy hiện tại"** ở đầu block user-level (`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`): tên máy, hệ điều hành, mạng khai trong profile, và quy tắc "IP và đường dẫn trong memory thuộc về một máy hoặc mạng có tên, kiểm tra `hostname`, `ipconfig`/`ip route` trước khi dùng".
2. **Layer máy** `layers/users/<user>/machines/<machine>/{instructions,skills,memories}`: chỉ nạp vào file user-level của đúng máy đó, không bao giờ vào file project. Dành cho thứ chỉ đúng với một máy (đường dẫn, công cụ cài trên máy, instance đang chạy).
3. **Lint** bắt nội dung gắn với một máy hoặc mạng mà không nói rõ: `this Mac`, `/Users/<tên>`, `~/Desktop`, IP riêng thiếu `network:`. Chi tiết: [docs/concepts.vi.md](concepts.vi.md#máy-và-mạng).
4. File project (`AGENTS.md`) có thêm mục **"Môi trường"** với cùng quy tắc kiểm tra. Mục này không chứa dữ kiện của máy nào.
5. **Một nguồn cho mỗi project**: block trong file sinh ra ghi `format`, `source` và `hash`; mỗi memory trong `.agentctx/memories/` mang `origin`. `sync` từ chối ghi đè block của nguồn khác (`sync --takeover` khi đổi người duy trì), không còn xoá memory của người khác, và `DRIFT` tự kiểm theo hash nên hai máy của cùng một người không báo nhầm. Chi tiết: [docs/concepts.vi.md](concepts.vi.md#mô-hình-chia-sẻ-một-nguồn-cho-mỗi-project).

### Bạn dùng `agentctx` với repo dữ liệu riêng

Lint chạy trên repo dữ liệu của bạn. Memory cũ có "this Mac" hay đường dẫn `/Users/...` ở layer dùng chung (global, team, `users/<u>/projects/`) sẽ khiến `sync` dừng, nên bạn cần sửa trước hoặc dùng công tắc chuyển tiếp bên dưới.

1. Cập nhật công cụ: `git pull` trong clone `agent-context`.
2. Thêm vào `~/.agentctx/profile.toml` (không bắt buộc, nhưng nên có):
   ```toml
   machine = "ten-may"                 # mặc định là hostname; đặt cho ổn định
   networks = ["home", "office"]       # mạng máy này hay ở, chỉ để hiện trong "Máy hiện tại"
   ```
3. Xem lint nói gì: `uv run agentctx.py lint`. Sửa các dòng `ERROR` theo bảng dưới. Dòng `WARN` thì nên sửa nhưng không chặn.
4. `uv run agentctx.py migrate` để nâng repo dữ liệu lên schema 2 (xem [docs/concepts.vi.md](concepts.vi.md#phiên-bản)). Lệnh không sửa nội dung có sẵn, chỉ ghi `agentctx.toml`. Chạy `migrate --dry-run` trước nếu muốn xem.
5. Xem trước: `uv run agentctx.py sync --dry-run`. Sẽ thấy `write` cho file user-level và cho `AGENTS.md` của từng project đã đăng ký (mục "Môi trường" mới).
6. `uv run agentctx.py sync`. Lần đầu sync cũng ghi `source` (id ngẫu nhiên của nguồn) vào `agentctx.toml`. **Commit `agentctx.toml`** vào repo dữ liệu để các máy khác của bạn dùng cùng nguồn.
7. Commit các file sinh ra trong repo project như mọi lần. Lần này diff lớn hơn thường lệ, một lần duy nhất: dòng đầu của block đổi (thêm `format`, `source`, `hash`) và mỗi file trong `.agentctx/memories/` có thêm dòng `origin:`.

#### Nhiều người cùng sync một project

Trước đây người sync sau ghi đè người sync trước mà không báo. Giờ người thứ hai bị từ chối (`OWNER`). Hãy thống nhất ai là người duy trì mỗi project. Những người khác không cần sync vào repo project; họ gửi memory bằng PR vào `.agentctx/memories/<layer>/`, người duy trì chạy `agentctx import <đường dẫn project>` rồi `review approve`.

Nếu trước đây hai người đã cùng sync vào một project, hai bên cần chọn một người duy trì; người còn lại chạy `agentctx import` để giữ lại memory của mình trước khi người kia `sync --takeover`.

#### Bảng quy đổi

| Lint báo | Làm gì |
| --- | --- |
| `'this Mac'`, `'máy này'`, `'on the Mac'`... | Viết tên máy thật (`máy "ten-may"`), hoặc chuyển memory sang `layers/users/<u>/machines/<machine>/memories/` nếu nó chỉ nói về chính máy đó |
| Đường dẫn `/Users/<tên>`, `C:\Users\`, `~/Desktop`, `~/Documents`, `~/Downloads` | Trong nội dung team/project: mô tả theo tên repo ("clone `edgelink`, tìm theo git remote"). Trong layer cá nhân: dùng placeholder (`<workspace>`) và ghi nghĩa của nó trong một memory ở layer máy |
| `IP riêng '...' mà thiếu field network:` | Thêm `network: <tên mạng>` vào frontmatter (ví dụ `network: office`). Cùng một dải IP có thể trùng ở nhiều nơi, nên nên có một memory liệt kê các mạng |
| `machine '...' không khớp layer nào` | Đặt `machine = "..."` trong profile cho khớp tên thư mục trong `machines/`, hoặc đổi tên thư mục |

Đường dẫn `/home/<user>` của server từ xa không bị tính.

#### Chưa kịp sửa: công tắc chuyển tiếp

Thêm vào profile:

```toml
strict_env = false
```

Lỗi `ERROR` ở trên thành `WARN`, `sync` không dừng. Dùng tạm trong lúc sửa dần, rồi bỏ dòng này đi. Công tắc chỉ áp cho nhóm lỗi máy/đường dẫn này, không tắt kiểm tra secret hay frontmatter.

#### Ghi memory mới

`propose` và `remember` đổi `this Mac` thành tên máy trong profile. Nếu nội dung có đường dẫn riêng của máy mà `--to` là layer dùng chung, lệnh dừng và gợi ý `--to users/<user>/machines/<machine>`. `harvest` làm tương tự và đề xuất layer máy khi memory nói về chính máy đó.

### Bạn chỉ làm việc trong repo project

Không cần cài hay làm gì. Lần sync tới của người đang duy trì repo sẽ tạo diff trong:

- `AGENTS.md`: thêm mục `## Môi trường` (quy tắc kiểm tra IP, đường dẫn trước khi dùng), dòng đầu của block có thêm `format`, `source`, `hash`, và một số memory được viết lại cho độc lập với máy cụ thể (ví dụ nói "clone `edgelink`" thay vì một đường dẫn trên một máy).
- `.agentctx/memories/...`: nội dung tương ứng, mỗi file có thêm dòng `origin:` (id của nguồn đã sinh ra nó).

Bạn muốn thêm một memory cho team? Thêm một file `.md` (có `name`, `description`, `type` trong frontmatter, không cần `origin`) vào `.agentctx/memories/<layer>/` bằng PR. Người duy trì sẽ nhập nó vào repo dữ liệu của họ; `sync` không xoá file của bạn trong lúc chờ.

Hai thứ này được sinh ra, đừng sửa tay: sửa trong repo dữ liệu của người duy trì rồi sync lại.
Memory của một máy cá nhân (layer máy) và dữ kiện như tên máy không bao giờ vào repo project.
