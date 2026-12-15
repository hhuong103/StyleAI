# VTON CPU webcam trên Windows

## Website chạy bằng Docker Desktop

Chạy từ thư mục gốc sau khi bật Docker Desktop. Lệnh này dựng lại giao diện từ mã hiện tại, mở web qua proxy và khởi động VTON nếu chưa chạy.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start-vton-cpu.ps1 -WithWeb
```

Mở địa chỉ mà lệnh in ra. Khi VTON báo sẵn sàng, có thể đóng terminal. Cổng web lấy từ `WEB_PORT` trong `.env`. Docker và dịch vụ Python trên Windows khởi động độc lập. Nếu web đã chạy sau khi khởi động lại máy, mở dịch vụ thử đồ từ thư mục gốc rồi bấm **Thử lại**.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start-vton-cpu.ps1 -Background
```

Kiểm tra Emerald Long Dress bằng camera mô phỏng với `node --env-file=.env scripts/benchmark-vton-web.cjs --emerald`. Khi dịch vụ không khởi động được, xem `.local/vton-8765.err`.

Kiểm tra áo Rose Bouclé bằng camera mô phỏng trên cổng cấu hình trong `.env` với `node --env-file=.env scripts/benchmark-vton-web.cjs --rose`.

## Website chạy bằng Next.js bên ngoài Docker

Từ thư mục gốc, chạy dịch vụ CPU trong terminal riêng:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start-vton-cpu.ps1
```

Lần đầu cần Python 3.12 (script dùng môi trường `apps/api/.venv` nếu có). Có thể truyền `-Python C:/path/to/python.exe`. Nếu cài thư viện bị gián đoạn, chạy lại với `-Install`. Môi trường riêng ở `.local/vton-cpu`; không sửa requirements hay checksum của bundle gốc.

Chạy website trong terminal thứ hai:

```powershell
cd apps/web
npm run dev
```

Mở http://127.0.0.1:3000/try-on → chọn sản phẩm → **Try it on** hoặc **Try On Now** và cho phép camera. Đứng chính diện, để vai, hông và tay trong hình. Khi pose không hợp lệ, màn hình hiển thị camera gốc cùng hướng dẫn căn tư thế.

Nút Tắt camera, dấu × hoặc phím Esc sẽ dừng camera và hủy yêu cầu đang chờ. Ctrl+C trong terminal dịch vụ sẽ dừng bộ xử lý.

## Phạm vi

- Mỗi yêu cầu POST /frame/hanging-<id> chọn ảnh tương ứng trong apps/web/public/images/try-on/hanging. Dịch vụ tách thân và hai tay áo, căn theo vai, hông, khuỷu tay và cổ tay. Mô phỏng 2D dùng ảnh mặt trước nên góc nghiêng lớn, quay lưng, che khớp hoặc quần trùng màu áo có thể cho kết quả sai. GET /health liệt kê mã áo hỗ trợ. POST /frame giữ nguyên mẫu tham chiếu.
- Model khởi tạo một lần; trình duyệt gửi tuần tự JPEG tối đa 512 px đến `127.0.0.1:8765`, không tạo hàng đợi frame trên frontend. Đây là cầu nối HTTP cho website, không phải benchmark OpenCV không JPEG của script gốc.
- Chỉ xử lý trên máy đang mở trình duyệt. Không gửi webcam đến dịch vụ AI ngoài. Không lưu ảnh webcam trong bridge.
- Chỉ cho phép origin localhost/127.0.0.1 cổng 3000 và 3002 mặc định. Có thể chạy `web_server.py --origin <origin>` để chỉ định origin khác. Chưa triển khai tích hợp này lên website cloud.
- Không khẳng định real-time hoặc chất lượng render chỉ từ health check. `X-VTON-Rendered` phân biệt ảnh ghép thật với camera gốc khi guard từ chối.

## Kiểm tra

Chạy `node scripts/benchmark-vton-web.cjs` từ thư mục gốc khi website và dịch vụ CPU đang chạy. Cần Chromium của Playwright. Bài đo dùng ảnh mẫu có chuyển động ngang trên canvas 640 × 480, bỏ 5 kết quả đầu và đo 20 kết quả tiếp theo. Độ trễ tính từ lúc lấy hình video đến khi vẽ lên canvas, chưa tính thời gian cảm biến và màn hình. Chỉ mở một phiên thử khi đo.

Trình duyệt chỉ gửi hình mới khi tab đang hiển thị và yêu cầu trước đã xong. Cạnh dài giảm dần từ 512 xuống 448 rồi 384 px sau mỗi 4 lần ghép liên tiếp trên 140 ms. Sau 12 lần dưới 75 ms, độ phân giải tăng một mức. Sau 3 lần không ghép được, hệ thống trở lại 512 px để nhận diện lại. Độ chi tiết có thể giảm khi máy bận.

MediaPipe theo dõi toàn khung hình. Máy chủ phân đoạn vùng chứa thân và cánh tay. Bộ lọc chuyển động dùng `X-Vton-Session` và mã áo để đặt lại khi đổi phiên hoặc đổi áo. Mỗi máy chủ dùng một bộ theo dõi và phù hợp cho một phiên camera. Yêu cầu đồng thời khi bộ xử lý bận nhận HTTP 429, trình duyệt đợi 100 ms rồi lấy hình mới. Với `Accept: image/jpeg`, HTTP 204 báo không ghép được áo và trình duyệt hiển thị video gốc.

Chỉ số cạnh nút Tắt camera đếm số ảnh ghép được vẽ mỗi giây và độ trễ trung vị từ lúc lấy hình đến khi vẽ. Mỗi lần đo kéo dài ít nhất 1,5 giây và tính cả thời gian chờ giữa các ảnh.

```powershell
.local/vton-cpu/Scripts/python.exe -m pip check
.local/vton-cpu/Scripts/python.exe VTON_CPU_T14_2A/test_articulated.py
.local/vton-cpu/Scripts/python.exe VTON_CPU_T14_2A/T14_2_portable_cpu.py --check
.local/vton-cpu/Scripts/python.exe VTON_CPU_T14_2A/T14_2_portable_cpu.py --self-test
Invoke-RestMethod http://127.0.0.1:8765/health
```
