# T16-QA-1C · Đồng bộ và ổn định thử đồ

Bản đối chứng dùng renderer của 8567b32. Kết quả cục bộ trong .local/qa1c/baseline và .local/qa1c/verified. Tệp JSON từng bài chứa SHA-256 ảnh, nguồn, ROI, lý do fallback và số pixel từng bước. Không có bản ghi webcam khách hàng trong tập thử. Video presenting.webm là tài sản có sẵn của website.

## Luồng và thay đổi

- apps/web/src/components/try-on/cpu-fitting-preview.tsx · CPUFittingPreview.run lấy ảnh video mới nhất, resize theo cạnh 512/448/384, gửi một JPEG mỗi lần. Frame ID tăng theo lần lấy mẫu, capture là performance.now() tính bằng ms, không phải thời điểm phơi sáng của cảm biến. Kiểm tra lại phiên sau mã hóa và giải mã, đối chiếu ID, capture, áo và phiên trước khi vẽ. Chuyển tab tạo phiên mới. Canvas và video dùng cùng object-fit contain, chỉ lật ngang bằng CSS.
- VTON_CPU_T14_2A/web_server.py · serve, Handler.do_POST và render. Khóa không chờ, trả 429 khi bận. Kiểm tra ID và thời gian tăng theo phiên và áo (64 cặp gần nhất), trả 409 khi cũ. Tách tracker VIDEO khỏi đường /frame tham chiếu, khởi tạo lại khi chuyển phiên hoặc đổi áo. Giao thức không kèm ID cũ vẫn được chấp nhận cho công cụ cũ, không có kiểm tra thứ tự ở chế độ đó. Một tracker hoạt động tại một thời điểm, nhiều tab luân phiên sẽ phải nạp lại tracker.
- VTON_CPU_T14_2A/articulated.py · render_garment, Motion.reset/update. Timestamp máy chủ tăng đơn điệu dành cho MediaPipe. Khoảng thời gian lấy ảnh dành cho bộ lọc, giữ đáp ứng cũ ở chu kỳ 167 ms. Không đưa điểm yếu dưới 0,25 hay cổ tay dự đoán vào lịch sử đo. Mất tracking, đổi kích thước, đổi phiên hoặc ngắt từ 350 ms sẽ bỏ lịch sử lọc. Với RGB có cùng SHA-256 liên tiếp, giữ tọa độ hợp lệ nếu sai lệch tối đa của chuỗi khớp không quá 2 px. Ngưỡng này bao trùm dao động quan sát sau khởi động, không áp dụng khi RGB thay đổi. Không lưu ảnh hay tái sử dụng mesh đích, alpha hoặc composite.
- Pose chạy toàn ảnh chưa lật. Vai phải 12, trái 11. Trừ gốc ROI cho geometry và phân đoạn trên cùng crop, cộng lại trong sleeve_trace.collect. Torso dùng inverse remap, mỗi tay có danh sách strip, UV, trạng thái và kiểm tra riêng. Mesh nằm trong hệ pixel ảnh xử lý. Source anchors nằm trong hệ texture. Báo cáo ghi predicted_wrist riêng. Không thay đổi sleeve_mesh, guard, model hoặc engine đóng băng.
- Kiểm thử trong qa_pipeline.py (evaluate), qa_frame_order.py (verify), test_articulated.py, apps/web/tests/try-on.spec.ts và scripts/benchmark-vton-web.cjs. Cần cập nhật web và bridge cùng nhau.

## Kết quả và cách đo

A dùng cùng ảnh đầu video và Rose Bouclé 60 lần. B đóng băng pose, depth, visibility và 6 kênh confidence, semantic suy ra từ argmax. C lặp cv2.blendLinear trên hai ảnh và hai trọng số đóng băng sau warp và bảo vệ. Không có shading riêng. D dùng PNG cố định thay phản hồi HTTP. E dùng 30 ảnh liên tiếp đầu video, thời gian mô phỏng 167 ms mỗi ảnh, cạnh tối đa 512, cùng thứ tự chạy ở hai bản. E không phải tốc độ webcam thật.

| Chỉ số | Trước | Sau |
|---|---:|---:|
| A landmark_jitter_px | 0,05978 | 0 |
| A mesh_vertex_jitter_px | 0,07076 | 0 |
| A mesh_drift_px cuối | 0,35904 | 0 |
| A static_alpha_iou | 0,999321 | 1 |
| A static_rgb_difference | 0,03861 | 0 |
| A left_sleeve_coverage / right_sleeve_coverage | 56,96% / 60,49% | 58,09% / 62,88% |
| E dài trái / phải | 57,65% / 60,60% | 57,65% / 60,60% |
| E ngắn trái / phải | 48,49% / 48,01% | 48,49% / 48,01% |
| render_fps | 5,54 | 5,13 |
| end_to_end_latency_ms | 184 | 194 |

- A bỏ 10 ảnh đầu khi tính dao động. Jitter là trung bình khoảng cách Euclid giữa hai frame kề nhau trên 8 khớp đã lọc (11–16, 23–24) hoặc các đỉnh strip tương ứng trong ảnh. Drift lấy mốc ảnh thứ 11. IoU dùng alpha ≥ 0,5 toàn ảnh, RGB là sai khác tuyệt đối trung bình trên mọi pixel và kênh 0–255 trước JPEG. Mảng số trong metrics.json theo thứ tự trung bình, lớn nhất, cuối. B đạt sai lệch đỉnh 0 px (dung sai 0,0001 px), IoU 1, RGB 0 ở cả hai bản. C có sai lệch tuyệt đối cực đại 0/255 trong 60 lần ở cả hai bản.
- Coverage là tổng pixel final chia tổng raw cùng tay, ngưỡng 0,5, toàn bộ frame kể cả khởi động. Bao gồm hao hụt hợp lệ do nền, che khuất, tay và tóc. Không đại diện phần trăm da được che. E không thay đổi số pixel từng bước. Không thấy mất tay trong video thử.
- frame_id_mismatch_count bằng 0/180 ở mỗi bản giữa kết quả và trace. Bản mới đối chiếu thêm phiên, sản phẩm, capture và timestamp riêng. source_mesh_mutation_count bằng 0/180 theo SHA-256 trước và sau từng lần trên FACES, REFERENCE, anchors và texture. flipped_triangle_count và degenerate_triangle_count đều 0 theo định thức chuẩn hóa của check_strip (ngưỡng trị tuyệt đối 0,001). fallback_switch_count bằng 0 khi so mode và lý do giữa hai frame liên tiếp sau warm-up của từng bài.
- D bản gốc vẽ 25 ảnh giống nhau. Bản mới nhận 27 phản hồi, loại ID cũ và áo sai, vẽ 25 ảnh đúng thứ tự, out_of_order_result_count hiển thị bằng 0. So từng byte Canvas, transform scaleX(-1) khi hiện, animation none. Bản gốc không có kiểm tra mã ảnh phía web để đo phản hồi lỗi. Bridge thật từ chối 3/3 yêu cầu trùng, lùi số hoặc lùi thời gian và nhận 3/3 yêu cầu hợp lệ.
- Tốc độ từ benchmark --rose, 25 ảnh camera giả lập chạy qua bridge thật, bỏ 5 ảnh đầu. FPS bằng 19 khoảng chia thời gian giữa lần vẽ thứ 6 và 25. Độ trễ trung vị từ drawImage video tới vẽ bitmap, gồm JPEG, HTTP và giải mã. Một lần mỗi bản, chưa tách nhiễu tải máy. Không có bằng chứng tăng tốc.
- Đếm pixel lỗ kín bằng liên thông 4 trên phần bù alpha, loại thành phần chạm mép. A có 13 → 176 pixel cộng dồn đều thuộc bảo vệ. E dài 50 pixel gồm 48 bị loại ở foreground và 2 bảo vệ. E ngắn 23 gồm 22 foreground và 1 bảo vệ. Không có lỗ kín ở raw từng tay hay hợp thân và tay trước foreground trong các bài cuối. Chưa tái hiện lỗ tam giác lớn, gập tay áo hoặc áo cũ xuyên trên webcam. Chưa kết luận nguyên nhân những lỗi đó. Không bù lỗ bằng morphology.

## Chạy lại từ thư mục gốc trên Windows

```powershell
.local/vton-cpu/Scripts/python.exe VTON_CPU_T14_2A/qa_pipeline.py .local/qa1c/verified
.local/vton-cpu/Scripts/python.exe VTON_CPU_T14_2A/qa_frame_order.py
node --env-file=.env scripts/benchmark-vton-web.cjs --frozen --verify
node --env-file=.env scripts/benchmark-vton-web.cjs --rose
```

Các ảnh trong A/59, E-long/10 và E-long/hole gồm rgb, pose, mesh, rgba, raw, roi, semantic, protection, occlusion, final, composite và trace.json. Dữ liệu .local không đưa vào Git.
