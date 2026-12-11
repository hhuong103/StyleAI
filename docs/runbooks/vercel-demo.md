# Demo: Vercel frontend và Railway backend

Đã chuyển ngày 10/12/2026. Website chính thức:
https://styleai-demo-hhuong.vercel.app

Vercel deployment `dpl_BvTgxifTG3eZ1uWTac48YMzShVih` đã READY, từ commit
`52e09062f71605e3c7d583a7d668807be14a587c`. Domain đã được xác minh và gắn
với project. `APP_ORIGIN` của API đã đổi sang URL Vercel này.
API Railway đã chạy lại thành công ở deployment
`726652db-3e0d-404a-9f04-6cb9b3682794`. Đã ngắt Git source và dừng deployment
frontend Railway cũ `f86b9f1c-e68a-482f-b811-750804bca0e3`; service được giữ
để có thể rollback. API và database không bị dừng hoặc thay dữ liệu.

Đã qua 21 kiểm tra HTTP trên domain Vercel: trang chủ, VELL, đăng ký, đăng nhập,
cookie Secure/HttpOnly, cập nhật/lưu hồ sơ, Origin, chặn AI/upload, logout.
Chromium headless 390×844: trang chủ tải 16/16 ảnh, VELL tải 15/15 ảnh,
không tràn ngang. Đây là mô phỏng viewport, chưa phải thiết bị điện thoại thật.

Giao diện Next.js được cấu hình trên Vercel Hobby từ nhánh
`deploy/vercel-demo`, root directory `apps/web`. API FastAPI và PostgreSQL vẫn
ở project Railway `styleai-demo`; không chuyển hoặc sao chép database.

## Cấu hình Vercel

- Project: `styleai-demo-hhuong`.
- Workspace: `huongs-projects-e2d6950c`, gói Hobby.
- Node.js: 22.x. Framework: Next.js.
- Install: `npm ci`. Build: `npm run build`.
- `apps/web/vercel.json` giữ cấu hình build trong mã nguồn.
- `API_INTERNAL_URL=https://api-production-f2663fb7.up.railway.app`.
- `STYLEAI_DEMO=true`, `NEXT_TELEMETRY_DISABLED=1`.
- Không chuyển API key, JWT secret hoặc database credentials lên frontend.
- Browser gọi `/api/*` và `/media/*` qua Next.js rewrites cùng domain.

Không dùng CLI để upload toàn bộ ảnh: gói source vượt giới hạn 100 MB của
Vercel Hobby. Deploy từ GitHub với production branch `deploy/vercel-demo`.
Các lần cập nhật phải đưa mã lên nhánh này. Không đổi nhánh `main`.

## Chuyển domain đăng nhập

Sau khi Vercel READY và có domain chính thức:

1. Đổi `APP_ORIGIN` của service API Railway sang đúng URL HTTPS Vercel,
   không có dấu `/` cuối, rồi chờ API redeploy/ready.
2. Kiểm tra đăng ký, đăng nhập, cookie Secure/HttpOnly, hồ sơ và logout từ
   domain Vercel. Kiểm tra Origin/CSRF vẫn hoạt động và AI/upload vẫn bị tắt.
3. Kiểm tra trang chủ và `/vell` ở viewport điện thoại.
4. Dừng deployment frontend Railway cũ sau khi kiểm tra thành công để không
   chạy trùng. Không dừng API hoặc database.

`APP_ORIGIN` hiện chỉ nhận một domain. Khi đã chuyển, người dùng phải mở domain
Vercel để đăng nhập; cookie phiên của domain Railway không tự chuyển sang domain
mới. Người dùng đăng nhập lại bằng tài khoản hiện có.

## Chi phí và giới hạn

Vercel Hobby miễn phí trong hạn mức và điều kiện của gói. Backend Railway
vẫn dùng trial 30 ngày/$5 đã tạo trước đó, không phải hosting miễn phí vĩnh viễn.
Hết trial hoặc tín dụng có thể làm các chức năng cần backend ngừng hoạt động.
Không nâng cấp Pro/Hobby trả phí, thêm thẻ hoặc bật tự nạp.

Rollback: khôi phục `APP_ORIGIN` về URL frontend Railway và redeploy frontend
cũ từ nhánh `deploy/free-cloud-demo`; không thay database hoặc JWT secret.
