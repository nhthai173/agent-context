# Khái niệm

[English](concepts.md) | **Tiếng Việt**

Quay lại [README](../README.vi.md).

## Mô hình chia sẻ: một nguồn cho mỗi project

Block sinh ra trong `AGENTS.md` của project và các file trong `.agentctx/memories/` lấy từ repo dữ liệu của người chạy `sync`. Mỗi repo dữ liệu có một id nguồn ngẫu nhiên trong `agentctx.toml`. `sync` tạo nó lần đầu; **hãy commit file này** để mọi máy của bạn dùng chung một nguồn. Block ghi `format`, `source` và `hash` của chính nó, và `sync` làm theo các quy tắc sau:

- **Chủ block.** Block do nguồn khác ghi bị từ chối (`OWNER`) và cả project được giữ nguyên, kể cả memory và skill. Người duy trì mới chạy `sync --takeover`.
- **DRIFT tự kiểm.** Block bị coi là sửa tay khi nội dung không khớp hash của chính nó. Việc này không phụ thuộc máy hay người ghi, nên hai máy cùng sync một project không bị báo nhầm. Kiểm tra chạy trước mọi thao tác ghi: project đang `DRIFT` thì memory và skill của nó cũng không bị đụng.
- **Memory có xuất xứ.** Mỗi file sinh ra trong `.agentctx/memories/` mang `origin: <source>`. `sync` chỉ ghi lại hoặc xoá file có origin của mình. File không có origin (đồng nghiệp thêm tay hoặc qua PR) hoặc của nguồn khác được giữ lại và vẫn hiện trong index với nhãn nguồn khác. File trùng tên mà origin khác báo `CONFLICT` và giữ bản kia (`--takeover` để ghi đè). File không có origin mà trùng tên với memory của bạn được coi là bản cũ của chính bạn và được thay.
- **Đồng nghiệp đóng góp memory.** Thêm một file `.md` vào `.agentctx/memories/<layer>/` bằng pull request trong repo project. Người duy trì chạy `agentctx import <đường dẫn project>` để đưa các file không có origin vào `inbox/`, rồi `review approve`. Lần `sync` sau gắn `origin` cho nó.
- **Skill.** Skill trong `.claude/skills` có marker ghi nguồn. Skill do nguồn khác ghi không bị ghi đè hay xoá, trừ khi dùng `--takeover`.
- **Format.** Block có `format` cao hơn tool đang chạy hiểu thì không bị ghi đè (`FORMAT`: hãy cập nhật tool). Cùng `format` thì sinh ra cùng byte và không có ngày giờ, nên mỗi lần sync lại không tạo diff.

Nội dung không bao giờ được gộp: hai nguồn cùng ghi một memory thì giữ bản của nguồn đầu tiên. `shared` trong profile chỉ thêm instructions và skill chỉ đọc; memory không dùng chung qua `shared`.

### Ai nhận gì

- **Máy của bạn:** block trong `~/.claude/CLAUDE.md` (và `~/.codex/AGENTS.md`) gồm layer global + user + máy. Skill vào `~/.claude/skills` và `~/.agents/skills`.
- **Repo project:** `AGENTS.md` (block sinh ra), `CLAUDE.md` (`@AGENTS.md`), `.agentctx/memories/`, `.agentctx/viz.html` (bản xem HTML cho người, bị ẩn khỏi tìm kiếm qua `.agentctx/.ignore`) và `.claude/skills`. Instructions và memory của layer team sở hữu project và layer project đi vào đây; `.claude/skills` chỉ nhận skill của layer project. Layer global, user và máy thì không (trừ quy tắc "Môi trường", là văn bản chung do tool chèn). Các file này được thiết kế để commit.
- **Đồng nghiệp** nhận instructions và memory của team qua repo project bằng git, không cần cài `agentctx`. Skill của layer team không vào repo project: chỉ người chạy `agentctx` có `teams = [...]` trong profile mới có chúng ở `~/.claude/skills`. Codex không nhận skill project.

## Phiên bản

Ba thứ khác nhau mang số phiên bản.

| Thứ | Nằm ở đâu | Cho biết gì | Khi nào đổi |
| --- | --- | --- | --- |
| **Schema** | `schema = N` trong `agentctx.toml` của repo dữ liệu | Cấu trúc repo dữ liệu: layer, field frontmatter (`network`, `review_by`, `origin`...), `project.toml` | Khi cách tổ chức repo dữ liệu đổi |
| **Format** | Dòng đầu của block sinh ra (`format=N`) | Hình dạng file sinh ra trong repo project | Khi file sinh ra đổi hình dạng |
| **Phiên bản tool** | `VERSION` trong `agentctx.py`, tag `vX.Y.Z` | Mã đang chạy (`agentctx --version`) | Mỗi lần phát hành. Trước 1.0, tăng minor là có thay đổi gây gián đoạn |

Schema hiện tại là **2** (schema 1: repo dữ liệu chưa có `agentctx.toml`; schema 2 thêm layer máy, `network:` và `origin`).

- Repo dữ liệu có schema **mới hơn** tool hiểu: `sync` từ chối và nhắc cập nhật tool. Không ghi gì.
- Schema **cũ hơn**: `sync`, `lint`, `status` cảnh báo; chạy `agentctx migrate` (nên `--dry-run` trước). Migrate không sửa nội dung của bạn: nó chạy từng bước từ schema hiện tại lên schema của tool rồi ghi `schema` mới vào `agentctx.toml`. `lint` cho biết chỗ nên chỉnh.
- Repo dữ liệu mới, chưa có thư mục `layers/`, bắt đầu ở schema hiện tại. Repo đã có `layers/` mà chưa có `agentctx.toml` được coi là schema 1.

### Thông báo bản mới

`sync` và `status` in một dòng khi repo công cụ có tag mới hơn, ví dụ `agentctx 0.3.0 có bản mới (đang dùng 0.2.0, có BREAKING): xem agentctx changelog`.

- Chạy tối đa một lần một ngày (kết quả lưu trong `~/.agentctx/state.json`) bằng `git ls-remote --tags` với giới hạn ba giây. Offline thì im lặng. Tắt bằng `update_check = false` trong profile hoặc `AGENTCTX_NO_UPDATE_CHECK=1`.
- `agentctx changelog [--since V]` hiện các mục CHANGELOG mới hơn, dòng `BREAKING:` đứng đầu.
- Không gì tự cập nhật: không tự pull, không tự chạy mã mới, không tự sync. Bản mới đổi cả mã lẫn `layers/global`, thứ đi thẳng vào prompt của agent, nên hãy xem `git log` và `git diff -- layers/global` trước khi `git pull --ff-only`, rồi `sync --dry-run`.
- Agent đọc được dòng thông báo trong output và báo lại cho bạn nhờ `layers/global/instructions/agentctx-updates.md`. Agent không tự kiểm tra và không tự cập nhật.

## Máy và mạng

Layer chia theo *ai và cái gì* (global, team, user, project). Trục thứ hai là *môi trường chạy*: máy nào, mạng nào. Có ba cơ chế:

- **Header "Máy hiện tại"** ở đầu block cấp user: tên máy, hệ điều hành, shell, các mạng khai trong profile, kèm quy tắc IP và đường dẫn trong memory thuộc về một máy hoặc mạng có tên, nên agent phải kiểm tra `hostname`, `ipconfig`/`ip route` trước khi dùng.
- **Layer máy** `layers/users/<user>/machines/<machine>/{instructions,skills,memories}`: chỉ nạp vào file cấp user của máy có `machine = "<machine>"` trong profile. Nó có ưu tiên cao nhất và không bao giờ vào file project, nên không bị commit chung. Đặt ở đây những thứ như công cụ cài trên máy, instance đang chạy, sự cố của riêng máy.
- **Lint:**
  - Ở layer dùng chung (global, team, `users/<u>/projects/`), `this Mac`, `on the Mac`, `máy này`, `my machine`, `this PC` hoặc đường dẫn như `/Users/<tên>`, `C:\Users\`, `~/Desktop|Documents|Downloads` là ERROR và `sync` dừng. Ở layer `users/<u>` thường là WARN. Layer máy không bị kiểm tra.
  - IP riêng (`192.168.x.x`, `10.x`, `172.16-31.x`) mà thiếu field `network: <tên mạng>` trong frontmatter là WARN.
  - Đường dẫn `/home/<user>` của server từ xa không bị tính. Nội dung team và project nên mô tả clone theo tên repo ("clone `my-repo`"), không dùng placeholder mà đồng nghiệp hoặc cloud agent không hiểu.
  - `network:` hiện trong index memory (`[tên mạng] mô tả`) và trên tiêu đề instruction để agent thấy. File project (`AGENTS.md`) có mục "Môi trường" với cùng quy tắc kiểm tra và không chứa dữ kiện của máy nào.
  - `lint` và `sync` cảnh báo khi `machine` (mặc định hostname) không khớp thư mục nào trong `machines/`: layer máy khi đó không được nạp.

`propose` và `remember` thay `this Mac` bằng tên máy và từ chối ghi nội dung gắn với máy vào layer dùng chung (gợi ý `--to users/<user>/machines/<machine>`). `harvest` làm tương tự và đề xuất layer máy.
