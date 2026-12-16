# T16-QA-2R.2A · Xác định khung hình bị gián đoạn ở đâu

Dành cho dự án thử đồ webcam đang mở bằng VS Code. Mục tiêu là tìm vị trí đầu tiên khiến kết quả ngừng cập nhật hoặc trở về camera gốc. Lần chạy này giữ nguyên cách dựng áo, model, ngưỡng và bộ lọc.

## Bắt đầu trong VS Code

1. Giải nén thư mục `T16-QA-2R2A` vào gốc dự án. Mở **cả thư mục dự án** trong VS Code. Kiểm tra Explorer thấy `T16-QA-2R2A/README.md` bên cạnh các thư mục dự án. Không cần chuyển dự án lên Colab.
2. Giữ bản hiện tại để so sánh. Nếu dùng Git, xem `git status --short` và bảo toàn thay đổi đang làm. Chưa cần cài thêm gói. Nếu máy có Node hỗ trợ `node --test`, có thể chạy `node --test .\T16-QA-2R2A\frame-trace.test.mjs` trong PowerShell. Bảy ca kiểm thử giả lập chỉ kiểm tra bộ ghi.
3. Chép đoạn dưới vào Codex ở cửa sổ đang mở mã nguồn. Nếu đã tích hợp công cụ cũ, yêu cầu tái sử dụng. Việc giải nén và chạy kiểm thử chưa tự nối bộ ghi vào ứng dụng.

### Lệnh cho Codex trong VS Code

```text
Thực hiện T16-QA-2R.2A theo toàn bộ T16-QA-2R2A/README.md. Đọc frame-trace.mjs, tìm entry point webcam đang chạy và tích hợp phép đo vào chính dự án. Hãy sửa mã và chạy kiểm thử, đừng chỉ viết kế hoạch.

Tìm luồng lấy ảnh, gửi, xử lý, nhận, giải mã và hiển thị, bao gồm mọi nhánh fallback, timeout, skip, giữ ảnh cũ, trả ảnh gốc và reset. Nếu xử lý ngay trên trình duyệt, đo đúng các bước hiện có. Thêm công tắc debug mặc định tắt, nút Bắt đầu đo, Đánh dấu lỗi và Dừng & xuất JSON. Hiện ID ảnh chụp, ID ảnh đang hiển thị, trạng thái và lý do bằng lớp chữ riêng. Dùng video gốc cho bộ đo, không lấy video đầu ra. Không tự bật camera, không lưu ảnh hay gửi log ra ngoài. Mỗi lần đo có ID phiên nội bộ riêng để bỏ qua dữ liệu từ phiên khác trong log. Dùng lại phép đo sẵn có nếu tương đương, không nhân đôi vòng camera hoặc inference.

Khi tắt debug phải giữ nguyên luồng hiện có. Chưa đổi cách xử lý timeout, điều kiện bỏ khung, bộ lọc, hình học, mask, model hoặc các guard. Kiểm tra bằng nguồn giả lập nếu có thể, đặc biệt khi mất 1 phản hồi, khi backend trả skipped và khi ảnh cũ về muộn. Báo rõ nếu không có môi trường thực. Trả tên file, hàm, lệnh khởi động backend và frontend đúng dự án trên PowerShell, cách bật/tắt, cách xuất JSON, các điểm chưa đo được và kết quả test. Không tự khẳng định nguyên nhân từ video.
```

## Một lượt thử 30 giây

Chọn áo khoác kem dài tay. Đặt camera đủ xa để hai cổ tay còn trong ảnh khi dang ngang. Giữ tab hoạt động. Sau khi website có kết quả đầu tiên, bấm **Bắt đầu đo**. Nhờ người khác bấm **Đánh dấu lỗi** hoặc đánh dấu ngay sau khi lỗi xảy ra nếu thuận tiện. Ghi các mốc tính từ đầu lượt thử.

| Thời gian | Động tác | Cần phân biệt |
|---|---|---|
| 0–5 s | Hạ tay chéo và đứng chính diện | Hình bình thường để đối chiếu |
| 5–13 s | Dang ngang, mở rồi khép bàn tay vài lần | Tư thế gần như tĩnh và ngừng cập nhật thật |
| 13–18 s | Giơ chữ V, vẫn thấy hai cổ tay | Giới hạn góc và hướng ống tay |
| 18–21 s | Đưa tay ra khỏi mép trên rồi trở lại | Bỏ khung do mất điểm, hiển thị ảnh gốc, hồi phục |
| 21–26 s | Dang ngang rồi hạ chéo | Tay nào cụt hoặc gập ngược, khung nào bắt đầu sai |
| 26–30 s | Chống tay vào hông, bước gần hơn | Lỗ trên ngực, vùng tay che thân |

Bấm **Dừng & xuất JSON** ở cuối lượt. Trình duyệt tải về `t16-trace.json`. Nếu không thể tái hiện, giữ lại một lượt bình thường và lặp lại lượt có sự cố để so sánh. Có thể đổi tên tệp cho từng lượt. Dùng camera thật hoặc bản ghi **đầu vào gốc** phù hợp khi phát lại. Video màn hình có áo ảo chỉ dùng làm đối chiếu.

Các mốc ở bản ghi 14 giờ 40 phút 50 giây là 5,58–13,60 s (ảnh gần như đứng yên), 30,93–31,10 s (áo ảo biến mất), 35,57 s (ống tay bên phải màn hình gập lên) và 59 s (lộ áo gốc ở giữa ngực). Không dùng chúng như ID hoặc thời gian trong lần đo mới.

## Cách tích hợp cho người viết mã

`frame-trace.mjs` là mô-đun ES chạy trên trình duyệt. Dự án có thể đặt nó trong thư mục nguồn được trình đóng gói hỗ trợ và sửa đường dẫn import. Nếu frontend dùng TypeScript chặt, khai báo kiểu cục bộ theo API thật. Giữ mã này ngoài đường chạy chính khi tắt. Dùng một bộ ghi trên mỗi phiên, một đồng hồ `performance.now()` phía trình duyệt. Chỉ giữ tham chiếu bộ ghi của chính phiên đã nhận khung đó. Khi unmount hoặc dừng, gọi `trace.stop()` rồi bỏ tham chiếu.

Đây là các dòng ở **những vị trí khác nhau**. Thay tên biến minh họa bằng biến của dự án. Không dán nối tiếp các sự kiện vào một hàm.

```js
import {createFrameTrace} from "./frame-trace.mjs";
// Người dùng bấm bắt đầu, rawVideo là thẻ video của camera đang chạy.
const trace = createFrameTrace({video: rawVideo});
// Lấy được ảnh thật cho lần xử lý này.
trace.event("capture", id);
// Ngay lúc chuyển yêu cầu đi nếu có.
trace.event("send", id);
// Có phản hồi đầy đủ, trước giải mã ảnh nếu giao thức cho phép.
trace.event("receive", responseId, {status, reason, server_ms, compute_ms});
// Sau khi vẽ ảnh thật lên canvas hoặc commit ảnh hiển thị tương đương.
trace.event("display", requestId, {status: shownStatus, reason, source_id: shownId});
// Chỉ ghi một trong các sự kiện sau khi nó thực sự xảy ra.
trace.event("drop", id, {status:"skipped",reason:"busy"});
trace.event("error", id, {status:"error",reason:"timeout"});
trace.event("mark"); // nút đánh dấu thời điểm
// Nút dừng và tải tệp.
trace.download();
```

- ID khung là số nguyên an toàn không âm, tăng dần trong phiên. Tạo một lần khi lấy ảnh. Không đánh lại số ở backend hay lúc trả về. Dùng ID do phản hồi trả lại, hoặc ràng buộc ID theo từng yêu cầu nếu giao thức bảo đảm ghép đúng. Tránh suy ID từ thứ tự nhận phản hồi, biến ID mới nhất hoặc giá trị giả. Chỉ bổ sung metadata giao thức trong nhánh debug tương thích hai đầu. Nếu luồng không có ID đáng tin, ghi rõ chỗ thiếu.
- `requestId` chỉ khung đang xử lý. `shownId` chỉ khung thực sự dùng làm ảnh đầu ra. Ví dụ, yêu cầu 42 hiển thị lại ảnh 41 thì ghi `display` cho 42 với `status: "held", source_id: 41`. Khi không có lần vẽ mới, ghi `drop` nếu có loại bỏ, không tạo sự kiện display giả. Nếu giữ một lớp áo cũ trên ảnh mới, lưu thêm ID lớp ở log ứng dụng.
- Các trạng thái là `rendered`, `raw`, `held`, `skipped`, `error`, `unknown`. Trạng thái backend có thể là skipped trong khi UI hiển thị raw. Phân biệt rõ hai trạng thái này. Ghi đúng lý do theo mã có sẵn trong `reasons` của mô-đun. Mã ngoài danh sách được rút thành `other`. Có thể mở rộng danh sách bằng các mã cố định của dự án trước khi chạy. Không ghi đường dẫn, nội dung lỗi tự do, URL, token hay hình ảnh.
- Ghi các mốc backend vào log cục bộ dạng số nếu có backend. Dùng cùng mã phiên và ID khung, đánh dấu nhận yêu cầu, bắt đầu xử lý, kết thúc và gửi kết quả, kể cả nhánh thoát sớm và lỗi. Tính `server_ms` từ khi nhận đến khi hoàn thành xử lý phản hồi và `compute_ms` của riêng bộ dựng bằng đồng hồ đơn điệu **trên cùng máy**. Giữ null nếu thiếu. Không trừ thời gian máy chủ cho đồng hồ trình duyệt. Khi không nhận được phản hồi, cần xem log máy chủ độc lập.
- `heartbeat` là nhịp hoạt động giao diện, `video` là callback khung video nguồn trình duyệt quan sát được. Hai tín hiệu này đều có thể dừng khi luồng giao diện bị chặn hay tab bị ẩn. Nếu không có video gốc hoặc API phù hợp, để `video_callback_attached=false`. Callback không đo trực tiếp cảm biến. `display` đánh dấu lúc ứng dụng cập nhật ảnh, không đo lúc màn hình vật lý phát sáng.
- Giữ vòng lấy ảnh, thứ tự xử lý và số yêu cầu đồng thời như cũ. Không chạy thêm lần suy luận nào. Đợt đầu tiên chỉ đo thời gian. Nếu đã có chẩn đoán tay áo, chỉ bật ảnh trung gian ở lượt riêng để tránh gây ảnh hưởng tới thời gian.

## Đọc kết quả và chọn đúng chỗ sửa

Mở JSON trong VS Code, dùng Format Document. Kiểm tra `overflow_events` và `invalid_events` bằng 0. Nếu có tràn bộ đệm, giảm thời gian đo. Kiểm tra sự kiện visibility, đủ các bước thực tế và ID khớp. `summary.stages` cho số sự kiện, thời gian xuất hiện đầu tiên, khoảng cách lớn nhất giữa hai sự kiện liên tiếp và thời gian từ sự kiện cuối đến khi dừng. Một khoảng dài có thể nằm ở đầu hoặc cuối lượt. Thiếu hoặc chỉ có một mẫu cho kết quả khoảng cách null.

Tìm khoảng nghi lỗi ở `display` và `rendered_display`, đối chiếu các sự kiện **trong chính khoảng đó**. Hai giá trị lớn nhất của hai bước có thể rơi ở hai thời điểm khác nhau. `summary.timing` ghép theo ID và dùng lần đầu từng bước. `capture_without_display` có thể gồm khung đang xử lý khi dừng hoặc khung được chủ động bỏ. `different_source_ids` ghi cả các lần giữ ảnh có chủ ý. Không tự kết luận lỗi từ các con số tổng hợp.

| Dấu hiệu ở cùng thời điểm | Hành động tiếp theo |
|---|---|
| Cả heartbeat lẫn video đều ngắt | Kiểm tra tab ẩn, công việc chặn luồng giao diện, so với log server và bản ghi độc lập. Chưa suy ra webcam hỏng. |
| Nhịp giao diện và video vẫn tăng, capture dừng | Kiểm tra lịch lấy ảnh. Nếu chỉ cho phép một yêu cầu đang chờ, lần theo yêu cầu cuối. Xem cờ busy có được giải phóng ở mọi nhánh lỗi và hủy. |
| Có send nhưng chưa có receive | Tìm cùng ID ở server. Phân biệt chưa nhận yêu cầu, xếp hàng, xử lý chậm, không gửi trả hoặc mất kết nối. Nếu xác nhận kẹt, xử lý timeout/hủy theo kiến trúc thật, ngăn phản hồi muộn ghi đè khung mới. |
| Receive có kết quả tốt nhưng display ngừng | Kiểm tra giải mã ảnh, ngoại lệ, chờ vẽ và điều kiện bỏ kết quả cũ. Kiểm tra thứ tự theo ID. |
| Receive là skipped hoặc error, display là raw | Chọn đúng nhánh theo reason. Tái hiện bằng mất điểm và khôi phục. Không bỏ bảo vệ, không giữ vô hạn ảnh cũ để che lỗi. |
| Receive là rendered, display là raw | Kiểm tra lựa chọn nguồn ở frontend. Nếu display cũng là rendered mà chỉ thấy ảnh gốc, kiểm tra alpha cuối và bước khôi phục RGB. |
| Các khung có ID mới, cả hai tay trong ảnh, áo cụt hoặc sai hướng | Sang T16-QA-2R.2B. So sánh pose thô, pose đã lọc, bo tay đích, lớp tay sau warp và sau mỗi mask trên cùng ID. Nếu chỉ mất sau mask, chuyển sang 2R.2C. |
| Nhịp cập nhật đều nhưng video quay màn hình trông đứng yên | So sánh dấu thời gian khung nguồn, các ID thực sự hiển thị và chuyển động thử. Kiểm tra nội dung lặp ở nguồn hoặc ở phần ghi màn hình. |

### Lệnh sửa sau khi có dữ liệu

Sao chép JSON của lượt đo vào thư mục cục bộ trong dự án, tránh đưa log vào Git. Mở tệp và dùng yêu cầu sau.

```text
Đọc log t16-trace.json của phiên vừa đo và log backend cùng phiên nếu có. Xác định khoảng gián đoạn dài nhất, mỗi lần raw/held/skip và một khung tay áo lỗi đã đánh dấu. Đối chiếu cùng thời điểm và ID với mã nguồn. Nêu vị trí đầu tiên có bằng chứng sai, tách dấu hiệu khỏi giả thuyết. Nếu xác nhận được một lỗi, viết test tái hiện, sửa tối thiểu lỗi đó sau cờ thử nghiệm, chạy lại cùng test và hồi quy. Báo file/hàm, kết quả trước và sau và cách quay lại bản cũ. Giữ các guard và không sửa nhiều nguồn lỗi cùng lúc. Nếu chỉ còn lỗi tay áo trên khung mới, dùng phép đo T16-QA-2R.1 hiện có hoặc tương đương để tìm điểm đầu tiên sai từ pose đến alpha cuối. Nếu thiếu dữ liệu, nêu chính xác cần thêm sự kiện hoặc lớp nào. Không dùng ảnh đã ghép làm đầu vào và không báo đạt từ test mô phỏng.
```

Khi so sánh A/B, dùng cùng đầu vào gốc và trạng thái ban đầu nếu có. Kiểm tra cả trường hợp tay ngoài khung và quay lại. Giữ riêng kết quả runtime và kết quả hình học. Chỉ chốt bản sửa khi lỗi mục tiêu không tái diễn trong lượt kiểm tra tương đương và các vùng mặt, tóc, tay vẫn được bảo vệ.
