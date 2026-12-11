# Demo cloud miễn phí trên Railway

Trạng thái ngày 10/12/2026: đã triển khai và kiểm tra công khai trên Railway,
sau đó chuyển frontend sang [Vercel](vercel-demo.md). Website hiện tại:
https://styleai-demo-hhuong.vercel.app. Các URL/deployment frontend Railway bên
dưới là thông tin triển khai trước khi chuyển; API và database vẫn ở Railway.

- Web: https://web-production-bf0a21f9.up.railway.app
- API readiness: https://api-production-f2663fb7.up.railway.app/health/ready
- Dashboard: https://railway.com/project/9c1b6a5b-c20b-4951-8202-2bc605f51d95
- Source web: nhánh `deploy/free-cloud-demo`, commit
  `86e0a01474c4fe446147946b45b188141370991b`. Không đổi nhánh `main`.
- API deployment: `908c71a3-bf8a-4c9b-8673-2883593bfd65` (CLI upload).
- Web deployment: `f86b9f1c-e68a-482f-b811-750804bca0e3` (GitHub source).

Đã qua 22 kiểm thử local, frontend production build, 21 kiểm tra HTTP trên
deployment (gồm đăng ký, đăng nhập, cookie Secure/HttpOnly, lưu hồ sơ, Origin,
logout và chặn AI/upload). Trang chủ và `/vell` đã kiểm tra bằng Chromium
headless ở 390×844: không tràn ngang, ảnh tải đủ; đây là mô phỏng viewport điện
thoại, chưa phải kiểm tra trên thiết bị vật lý. RAM đo sau smoke test: API
khoảng 139 MB, web 82 MB, PostgreSQL 73 MB; giới hạn mỗi service 512 MB. Chưa
đo tải đồng thời hoặc tính khả dụng dài hạn. CI toàn repository được theo dõi
riêng, không coi build thành công là CI toàn bộ đã đạt.

Chỉ dùng cơ sở dữ liệu demo mới. Không chuyển `.env`, tài khoản, API key hoặc ảnh
upload từ máy phát triển lên bản công khai này.

## Phạm vi

- Giao diện responsive, VELL với outfit minh họa và ảnh đóng gói trong mã nguồn.
- Đăng ký/đăng nhập, hồ sơ và các chức năng lưu dữ liệu không cần AI vẫn có API.
- Catalog công khai vẫn chỉ nhận sản phẩm REAL đã xác minh. Seed synthetic không
  trở thành hàng thật; catalog/gợi ý có thể trống khi chưa nhập dữ liệu phù hợp.
- Tắt AI tạo ảnh, thoại, live AI, upload, chỉnh sửa catalog và lệnh trợ lý có thể
  tạo job. Không chạy Ollama, Whisper model hoặc worker. Request bị tắt trả về
  `503 DEMO_FEATURE_DISABLED` trước khi đọc payload hoặc tạo job.
- API dùng filesystem tạm. Ảnh seed được tái tạo khi khởi động; không hỗ trợ lưu
  ảnh upload lâu dài. PostgreSQL cần volume riêng do Railway cấp.

## Giới hạn chi phí

Đọc lại [gói Free hiện hành](https://docs.railway.com/pricing/free-trial) và kiểm
tra entitlement thực tế của workspace trước khi tạo dịch vụ. Tại lúc chuẩn bị,
tài liệu ghi 1 project, tối đa 3 services, 0,5 GB RAM/service, 1 volume 0,5 GB và
$5 tài nguyên mỗi tháng. Hết hạn mức, dịch vụ dừng; không phải hosting luôn chạy.
Trial và Free khác nhau; có thể cần chuyển sang Free rồi redeploy sau trial.

Workspace thực tế đang là **trial 30 ngày với $5 tín dụng**,
`isUsageSubscriber=false`; chưa kích hoạt thanh toán/nâng cấp. Đã thử đặt hard
limit $5 nhưng Railway từ chối vì ngưỡng tối thiểu là $10. Không đặt ngưỡng $10;
demo dựa trên hạn mức trial sẵn có. Không cam kết hosting miễn phí vĩnh viễn
hoặc tự chuyển sang Free sau trial. Kiểm tra lại gói và hạn mức khi trial kết
thúc.

Chỉ dùng workspace/gói Free không có thanh toán tự động. Không nâng cấp Hobby,
thêm thẻ, bật tự nạp hoặc mua tài nguyên. Nếu tài khoản không đủ điều kiện,
dừng và báo lại. Free domain là subdomain `*.up.railway.app`, tùy tên còn trống.

## Ba dịch vụ

Không deploy toàn bộ `compose.yaml`: file đó còn khởi động Ollama và workers.
Tạo 1 project demo mới với đúng 3 service sau, mỗi service 1 replica:

| Service | Source/root | Cách chạy | Health check |
|---|---|---|---|
| Postgres | Template PostgreSQL chính thức | Database private, 1 volume của gói Free | Theo template |
| api | Repo này, root `/apps/api`, Dockerfile có sẵn | `python -m app.demo` | `/health/ready` |
| web | Repo này, root `/apps/web`, Dockerfile có sẵn | CMD mặc định `node server.js` | `/` |

Giới hạn RAM mỗi service theo entitlement Free, bật serverless/sleep nếu nền tảng
yêu cầu. Không thêm service migrate riêng. `app.demo` validate trước, chạy
`alembic upgrade head`, seed idempotent, sau đó chạy đúng 1 Uvicorn worker trên
`0.0.0.0:$PORT`. Chỉ dùng entry point này cho database demo riêng.

### Biến của API

| Biến | Giá trị |
|---|---|
| `STYLEAI_DEMO` | `true` |
| `APP_ENV` | `production` |
| `APP_ORIGIN` | URL HTTPS chính xác của **web**, không có dấu `/` cuối |
| `DATABASE_URL` | Reference tới `Postgres.DATABASE_URL`, không dán mật khẩu vào mã |
| `JWT_SECRET` | Secret ngẫu nhiên mới ít nhất 32 ký tự, chỉ lưu trong service |
| `MEDIA_ROOT` | `/app/media` |
| `VELL_VOICE_ENABLED` | `false` |
| `GEMINI_API_KEY`, `FASHN_API_KEY`, `DECART_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY` | Để trống/không khai báo |
| `VELL_SEGMENTATION_URL`, `VELL_SEGMENTATION_TOKEN` | Không khai báo |

Entry point đổi scheme `postgres://` hoặc `postgresql://` thành
`postgresql+psycopg://` trong process, không ghi/log connection string.
Demo từ chối khởi động nếu có AI key hoặc bật voice. Không tạo tài khoản admin
công khai hoặc mật khẩu mặc định. Đặt thời gian health check đủ cho migration
và seed lần đầu (ví dụ 300 giây nếu entitlement cho phép).

### Biến của web

| Biến | Giá trị |
|---|---|
| `STYLEAI_DEMO` | `true` |
| `API_INTERNAL_URL` | URL HTTPS của service API, không có dấu `/` cuối |
| `NEXT_TELEMETRY_DISABLED` | `1` |
| `SNAP_CAMERA_KIT_WEB_TOKEN`, `SNAP_TRYON_LENS_ID`, `SNAP_LENS_GROUP_ID` | Không khai báo |

`API_INTERNAL_URL` phải có **lúc build**: Dockerfile nhận `ARG`, còn Next.js
đóng băng rewrite `/api/*` và `/media/*` vào build. Đổi URL API phải rebuild web.
Không dùng `NEXT_PUBLIC_*` cho secret. Browser gọi API qua cùng domain web để
cookie HttpOnly/Secure và kiểm tra Origin/CSRF tiếp tục hoạt động.

Tạo domain API và web trước, điền URL/reference rồi triển khai API trước web.
API chỉ cần kết nối database khi khởi động, không cần web đã healthy. Không bật
public TCP proxy cho database.

Không thêm `railway.toml`: [Config as Code cũ đã bị ngừng cho service mới](https://docs.railway.com/guides/config-as-code).
Cấu hình qua công cụ Railway hoặc dashboard theo bảng trên.

## Kiểm tra trước khi bàn giao URL

1. Xác nhận cả 3 service ở gói Free, không có service AI/worker hoặc phí bổ sung.
2. API `/health/ready` trả 200, frontend `/` trả 200 qua HTTPS.
3. Mở URL web trên điện thoại bằng 4G/5G; thấy banner demo, VELL và ảnh tĩnh.
4. Đăng ký tài khoản thử mới, đăng nhập, tải lại trang, đổi hồ sơ; kiểm tra logout.
5. Kiểm tra POST tới AI/voice/upload/queue bị từ chối bằng `DEMO_FEATURE_DISABLED`;
   không có job QUEUED do bản demo tạo ra.
6. Restart API, kiểm tra tài khoản thử còn trong database và ảnh seed phục hồi.
7. Ghi URL, deployment/commit đã triển khai và mức dùng tài nguyên thực tế.

Các bước trên cần tài khoản hosting và deployment thật; kiểm thử local không
thay thế bằng chứng website chạy công khai hoặc bảo đảm vừa 0,5 GB RAM.
