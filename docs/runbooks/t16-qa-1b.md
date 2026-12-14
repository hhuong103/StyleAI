# T16-QA-1B · Hình học tay áo

## Luồng đã kiểm tra

Trang `/try-on` dùng `VirtualStore` → `CPUFittingPreview` → JPEG POST
`/frame/hanging-<id>` → `web_server.rack_assets` → `articulated.render_garment`.
Nhánh `/frame` dùng `live_frame` và bộ ghép T13 riêng. Các giao diện
Free Demo, Snap và lưới TypeScript không xử lý ảnh showroom này.

Trình duyệt chỉ gửi một yêu cầu tại một thời điểm. Camera và canvas cùng
được phản chiếu bằng CSS sau khi xử lý. JPEG gửi đi vẫn theo tọa độ camera.
Bridge khóa bộ xử lý, chuyển BGR sang RGB, chạy Pose Landmarker Lite một
lần với mốc thời gian tăng dần, rồi phân đoạn vùng cắt của chính khung đó
bằng Selfie Multiclass. Bộ lọc chuyển động có thể dùng điểm cổ tay từ
khung trước trong một lần mất dấu ngắn. Đây là ước lượng có chủ đích.
Tọa độ pixel được trừ gốc vùng cắt một lần. Sau khi ghép, kết quả được
đặt lại vào cùng vị trí trước khi đổi sang BGR và mã hóa JPEG.

Với người đứng đối diện, tay phải cơ thể là 12–14–16 ở bên trái ảnh gốc.
Tay trái là 11–13–15. Hai nửa ảnh sản phẩm được lấy từ ngoài vào trong
theo U, từ vai đến cổ tay theo V. Không phát hiện đổi bên hoặc ghép nhầm
khung trong đường mã này. Chưa đo đồng bộ với cảm biến vật lý.

## Nguyên nhân và thay đổi

- Hai vùng tròn kéo dài trước đây ghi đè toàn bộ thân áo ở nơi giao nhau.
  Với vai phải (140,170), khuỷu (75,170), cổ tay (12,170), vai rộng 100 px
  và mặt nạ quần áo toàn ảnh, có 352 pixel tay phải từ x=160 trở vào.
  Lưới mới không còn pixel tay áo trong dải ngực x=160…220 ở tư thế này.
- Khi vai chiếu rộng 46 px, hai đoạn giơ cao 85 và 77 px cùng vượt
  ngưỡng cũ 1,65 × 46. Giới hạn mới vẫn kiểm tra chiều dài, dùng tỉ lệ
  lớn hơn giữa bề rộng vai và 0,68 lần chiều dài thân. Với thân 100 px,
  cả hai đoạn hợp lệ. Điểm thiếu tin cậy vẫn bị loại.
- Mốc cổ tay Camel Trench cũ nằm ở 73% chiều cao, trong khi biên ngoài
  tay kết thúc gần 69%. Mốc mới dùng alpha ở mỗi mép ngoài, lùi vào vải
  1,5% chiều cao và giới hạn dải lấy mẫu bằng khe trong suốt và đường
  sườn ước lượng. `Garment.anchors` lưu tọa độ lấy mẫu trong ảnh đã cắt.
- Mỗi đoạn dùng bốn tam giác và ba đỉnh trên mỗi mặt cắt. Ở khuỷu,
  hai đoạn dùng chung cạnh theo phân giác và V=0,5. Từ 120° trở lên,
  dùng hai đầu phủ nhau để tránh đảo mặt. Chỉ một lớp màu được ghi trên
  mỗi pixel. Diện tích có dấu kiểm tra chiều và suy biến. Giá trị suy
  biến của biến đổi affine phải nằm trong [0,035, 3,25] theo mẫu chuẩn.
  Đây là giới hạn hình học tương đối, không đo độ co giãn vải vật lý.
- Thân áo giữ vùng trung tâm trừ khi cẳng tay ở gần camera hơn đi qua.
  Chỉ mở rộng mép tay trên vùng phân loại là quần áo. Sau khi lấy mẫu RGB
  từ sản phẩm, bộ ghép tiếp tục lọc nền và mảnh rời, kiểm tra diện tích,
  làm mềm mép rồi đặt alpha về 0 trên vùng bảo vệ. Giữ nguyên bảo vệ
  tóc, mặt, bàn tay, các kiểm tra tư thế và trọng số pretrained.

## Debug và tái kiểm tra

Dừng bridge hiện tại trước khi chạy cùng cổng. Mỗi lần chọn một trong
`pose`, `torso`, `left`, `right`, `raw`, `protection`, `alpha`.
Ví dụ sau hiển thị lưới tay trái cơ thể khi mở website.

```powershell
.local/vton-cpu/Scripts/python.exe VTON_CPU_T14_2A/web_server.py --debug left
```

Điểm đỏ đánh dấu cạnh ngoài U=0. Viền đỏ báo đoạn bị loại. Lưới thân
hiển thị đường đồng mức UV của phép lấy mẫu thực tế. `raw` hiển thị màu
trước mặt nạ, `protection` tô trắng vùng bảo vệ và `alpha` tô trắng vùng
áo đục. Ảnh debug thay thế ảnh ghép trong phiên bridge, không lưu webcam.
Bỏ `--debug` để trở lại chế độ thường. `GET /health` báo chế độ đang chạy.

```powershell
.local/vton-cpu/Scripts/python.exe -m unittest discover -s VTON_CPU_T14_2A -v
.local/vton-cpu/Scripts/python.exe VTON_CPU_T14_2A/qa_sleeve_video.py
node --env-file=.env scripts/benchmark-vton-web.cjs --rose
```

## Kết quả ngày 14/12/2026

- 14 kiểm thử đạt, gồm sáu tư thế mô phỏng cho hai độ dài tay áo,
  724 tổ hợp góc và chiều dài, họa tiết bất đối xứng và vùng khóa kéo.
  T-shirt lấy từ `ar-dataset/v1/tshirt.png` chỉ dùng kiểm thử.
- 30 khung từ presenting, greeting và walk-right ghép được Rose Bouclé,
  120 đoạn hợp lệ, alpha vùng bảo vệ bằng 0. Cả bảy chế độ debug có
  kết quả. Kiểm tra checksum bundle trả về true.
- 12/12 mã showroom trả ảnh ghép với ảnh mẫu blue.png. Chromium tại cổng
  3002 với camera mô phỏng hiển thị 25/25 ảnh Rose Bouclé, 4,32 FPS,
  độ trễ trung vị 224 ms sau năm khung làm nóng.

Các phép thử không xác nhận độ chân thực của mọi góc quay. Ảnh nguồn
chỉ có mặt trước và không có đường may được gán nhãn. Khi gập rất sâu,
vân vải có thể đổi hướng ở vùng nối. Phân đoạn sai, cổ tay bị che lâu
hoặc tay ra khỏi khung vẫn có thể làm mất một phần tay áo. Chưa kiểm tra
trọn bộ sáu động tác trên webcam vật lý.
