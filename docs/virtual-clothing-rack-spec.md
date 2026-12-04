# VELL – Virtual Clothing Rack

## 1. Project Objective

Hãy thiết kế và phát triển chức năng **Virtual Clothing Rack (Thanh treo quần áo ảo)** cho website thời trang Vell, lấy cảm hứng từ giao diện cửa hàng thời trang ảo TALUS trong video tham chiếu.

Mục tiêu là tạo ra một không gian trưng bày quần áo trực quan, hiện đại, cao cấp và có chiều sâu, giúp người dùng có cảm giác như đang trực tiếp lựa chọn trang phục trên thanh treo tại một cửa hàng thời trang thực tế.

Giao diện không sử dụng cách trình bày sản phẩm dạng lưới (Product Grid) truyền thống mà sử dụng hệ thống **Interactive Horizontal Clothing Carousel kết hợp hiệu ứng không gian 2.5D**.

## 2. Layout and Visual Design

- Thiết kế không gian trưng bày tối giản, hiện đại và mang phong cách cửa hàng thời trang cao cấp.
- Sử dụng nền trung tính, ánh sáng mềm và màu sắc đồng nhất với nhận diện thương hiệu Vell.
- Xây dựng một thanh treo quần áo nằm ngang phía trên màn hình.
- Các sản phẩm được treo trên thanh bằng móc treo, tạo cảm giác chân thực như trong showroom.
- Các sản phẩm được bố trí liên tục theo chiều ngang.
- Không sử dụng khung viền hoặc thẻ sản phẩm hình chữ nhật làm mất cảm giác không gian thực.
- Trang phục phải giữ nguyên màu sắc, chất liệu, tỷ lệ và đặc điểm thiết kế ban đầu.
- Tạo hiệu ứng bóng đổ nhẹ và tự nhiên để tăng chiều sâu thị giác.
- Không để các sản phẩm chồng lấn hoặc che khuất sản phẩm đang được lựa chọn.
- Tối ưu khoảng cách giữa các sản phẩm để giao diện cân đối và chuyên nghiệp.

## 3. Center Focus System

Sản phẩm đang được lựa chọn phải luôn là đối tượng nổi bật nhất trên màn hình.

- Hiển thị sản phẩm đang được chọn tại vị trí chính giữa.
- Sản phẩm trung tâm hướng chính diện về phía người dùng.
- Sản phẩm trung tâm có kích thước lớn hơn các sản phẩm xung quanh.
- Hiển thị đầy đủ và rõ ràng các chi tiết của sản phẩm trung tâm.
- Các sản phẩm ở bên trái và bên phải được xoay nghiêng nhẹ, tạo hiệu ứng phối cảnh.
- Kích thước sản phẩm giảm dần khi khoảng cách đến vị trí trung tâm tăng lên.
- Sử dụng hiệu ứng chiều sâu, tỷ lệ, góc xoay và vị trí để tạo cảm giác không gian 2.5D.
- Tất cả sản phẩm vẫn phải duy trì sự liên kết trực quan với thanh treo phía trên.

## 4. Horizontal Carousel Interaction

Xây dựng hệ thống carousel tương tác theo chiều ngang với các hành vi sau:

- Cho phép người dùng kéo thanh treo sang trái hoặc phải bằng chuột.
- Hỗ trợ thao tác vuốt ngang trên thiết bị cảm ứng.
- Hỗ trợ điều hướng bằng phím mũi tên trái và phải.
- Cho phép click trực tiếp vào bất kỳ sản phẩm nào đang hiển thị.
- Khi người dùng click vào một sản phẩm bên cạnh, sản phẩm đó phải tự động di chuyển vào chính giữa.
- Sản phẩm được chọn chuyển dần từ góc nghiêng sang góc chính diện.
- Sản phẩm trung tâm trước đó tự động di chuyển sang bên cạnh, thu nhỏ và xoay nghiêng tương ứng.
- Các sản phẩm còn lại tự động cập nhật vị trí và góc xoay dựa trên sản phẩm đang được lựa chọn.
- Hỗ trợ cuộn ngang liên tục và tự động căn sản phẩm vào vị trí trung tâm sau khi người dùng ngừng kéo.
- Không tải lại trang khi chuyển đổi giữa các sản phẩm.

## 5. Animation and Motion Effects

Tất cả hiệu ứng chuyển động phải mượt mà, tự nhiên và đồng nhất.

Áp dụng các hiệu ứng sau:

- Smooth Horizontal Sliding: di chuyển sản phẩm theo chiều ngang.
- Scale Animation: phóng to và thu nhỏ sản phẩm.
- Perspective Rotation: xoay sản phẩm theo phối cảnh.
- Depth Transition: thay đổi cảm giác chiều sâu.
- Hover Animation: phản hồi nhẹ khi người dùng đưa chuột lên sản phẩm.
- Selection Animation: làm nổi bật sản phẩm được lựa chọn.
- Snap-to-Center: tự động căn chỉnh sản phẩm vào trung tâm.
- Fade Transition: chuyển đổi thông tin sản phẩm một cách mượt mà.

Sử dụng hiệu ứng easing tự nhiên, tránh chuyển động đột ngột, rung giật hoặc nhấp nháy.

Các hiệu ứng không được làm biến dạng hình ảnh trang phục hoặc ảnh hưởng đáng kể đến hiệu năng của hệ thống.

## 6. Product Information Display

Hiển thị thông tin của sản phẩm đang được lựa chọn ngay bên dưới sản phẩm trung tâm.

Thông tin bao gồm:

- Product Name – Tên sản phẩm.
- Product Price – Giá sản phẩm.
- Product Category – Danh mục sản phẩm.
- Product Color – Màu sắc.
- Product Details – Xem thông tin chi tiết.
- Try On Now – Nút kích hoạt chức năng thử đồ.

Thông tin phải tự động cập nhật khi người dùng chuyển sang một sản phẩm khác.

Thiết kế phần thông tin tối giản, không chiếm quá nhiều diện tích và không làm mất sự tập trung vào trang phục.

Khi người dùng click vào sản phẩm đang nằm ở trung tâm hoặc nút View Details, mở bảng thông tin chi tiết của sản phẩm tương ứng.

## 7. Product Image and Asset Management

Mỗi sản phẩm cần hỗ trợ các loại tài nguyên sau:

- Front View: ảnh sản phẩm chính diện.
- Left View: ảnh sản phẩm góc nghiêng trái.
- Right View: ảnh sản phẩm góc nghiêng phải.
- AR Asset: ảnh trang phục PNG có nền trong suốt dành riêng cho chức năng Virtual Try-On.
- Garment Metadata: dữ liệu điểm neo và thông số căn chỉnh trang phục.

Sử dụng Front View cho sản phẩm trung tâm và các ảnh góc nghiêng phù hợp cho sản phẩm ở hai bên.

Nếu sản phẩm chưa có ảnh góc nghiêng, sử dụng CSS Perspective và CSS Transform để mô phỏng hiệu ứng 2.5D từ ảnh chính diện.

Phần móc treo và thanh treo phải được xây dựng thành tài nguyên hoặc component riêng, có thể tái sử dụng.

Không sử dụng ảnh có móc treo làm AR Asset cho chức năng thử đồ trực tiếp.

## 8. Clothing Category Management

Hệ thống cần hỗ trợ các danh mục trang phục:

- T-shirts
- Shirts
- Sweaters
- Hoodies
- Jackets
- Cardigans
- Outerwear
- Pants
- Shorts
- Skirts
- Dresses

Khi người dùng chuyển đổi danh mục:

- Tự động cập nhật danh sách sản phẩm tương ứng.
- Khôi phục hoặc thiết lập vị trí sản phẩm trung tâm phù hợp.
- Duy trì hiệu ứng chuyển động mượt mà.
- Không tải lại toàn bộ trang.
- Không làm mất các sản phẩm đang được lưu trong bộ trang phục thử đồ.

Thiết kế hệ thống đủ linh hoạt để bổ sung các danh mục mới trong tương lai.

## 9. Virtual Try-On Integration

Virtual Clothing Rack phải được thiết kế để có thể kết nối trực tiếp với hệ thống Real-time Virtual Try-On của Vell.

Khi người dùng lựa chọn một sản phẩm:

1. Xác định chính xác Product ID.
2. Cập nhật trạng thái Selected Product.
3. Truy xuất AR Asset và Garment Metadata tương ứng.
4. Khi người dùng nhấn Try On Now, chuyển sản phẩm đã chọn đến Virtual Try-On Engine.
5. Nếu camera chưa hoạt động, mở phòng thử đồ và yêu cầu người dùng cấp quyền camera.
6. Nếu camera đang hoạt động trong Live Try-On Mode, cập nhật trang phục tương ứng mà không khởi động lại camera.
7. Khi thay đổi áo, phải giữ nguyên quần, giày và các sản phẩm khác đang được thử, trừ khi có quy tắc xung đột trang phục.

Sử dụng Product ID làm định danh thống nhất giữa Collection, Product Details, AR Asset và Virtual Try-On Engine.

Không chỉ xây dựng hiệu ứng giao diện mang tính minh họa. Các thao tác lựa chọn sản phẩm phải cập nhật trạng thái thực tế của ứng dụng và có giao diện kết nối rõ ràng với module thử đồ.

Nếu Virtual Try-On Engine chưa được triển khai, hãy xây dựng sẵn interface tích hợp mà không giả lập rằng chức năng thử đồ đã hoạt động thành công.

## 10. Product Data Structure

Xây dựng cấu trúc dữ liệu sản phẩm có khả năng mở rộng, bao gồm:

- id
- name
- category
- subcategory
- color
- price
- currency
- frontImage
- leftImage
- rightImage
- arAsset
- metadata
- availableSizes
- tryOnEnabled

Không hard-code toàn bộ thông tin sản phẩm trực tiếp bên trong component giao diện.

Dữ liệu phải được tách riêng để có thể kết nối với REST API và PostgreSQL trong tương lai.

## 11. Responsive Design

Đảm bảo giao diện hoạt động tốt trên desktop, laptop, tablet và mobile.

Desktop:
- Hiển thị nhiều sản phẩm trên thanh treo.
- Sản phẩm trung tâm nổi bật với hiệu ứng phối cảnh rõ ràng.

Tablet:
- Điều chỉnh số lượng sản phẩm hiển thị và khoảng cách phù hợp.

Mobile:
- Ưu tiên sản phẩm trung tâm và một phần các sản phẩm bên cạnh.
- Hỗ trợ vuốt ngang bằng cảm ứng.
- Hiển thị đầy đủ thông tin và nút Try On Now.
- Không xuất hiện lỗi tràn màn hình ngoài khu vực carousel.

## 12. Technical Requirements

Ưu tiên sử dụng:

- Next.js
- React
- TypeScript
- Tailwind CSS
- Swiper.js hoặc Custom Carousel
- Motion (Framer Motion)
- CSS Perspective
- CSS 3D Transform
- Zustand hoặc React State Management

Áp dụng kiến trúc component-based, reusable components và separation of concerns.

Đề xuất các component:

- VirtualClothingRack.tsx
- ClothingCarousel.tsx
- ClothingRackItem.tsx
- ClothingHanger.tsx
- ProductInformation.tsx
- ProductDetailPanel.tsx
- CategoryNavigation.tsx
- TryOnButton.tsx

Tối ưu hiệu năng bằng cách tải trước các ảnh sản phẩm gần vị trí trung tâm, cache tài nguyên và hạn chế re-render không cần thiết.

Hỗ trợ trạng thái loading, ảnh bị lỗi, danh mục không có sản phẩm và chế độ giảm chuyển động cho người dùng.

## 13. Implementation Constraints

- Giữ nguyên các chức năng và cấu trúc đang hoạt động của website Vell.
- Không tự ý thay đổi những module không liên quan.
- Kiểm tra source code hiện tại trước khi tạo hoặc chỉnh sửa component.
- Tái sử dụng các component, dữ liệu và design system đã có.
- Không tạo dữ liệu sản phẩm không tồn tại nếu hệ thống đã có Collection thực tế.
- Không sử dụng GPU server hoặc mô hình AI sinh ảnh cho các hiệu ứng carousel.
- Ưu tiên hiệu ứng 2.5D thay vì mô hình 3D phức tạp.
- Đảm bảo mã nguồn dễ đọc, dễ bảo trì và dễ mở rộng.

## 14. Expected Output and Acceptance Criteria

Kết quả cuối cùng phải là một Virtual Clothing Rack hoàn chỉnh, có khả năng tương tác thực tế và mang lại trải nghiệm tương tự cửa hàng thời trang ảo trong video tham chiếu.

Chức năng được xem là hoàn thành khi:

- Các sản phẩm được hiển thị trên cùng một thanh treo ngang.
- Người dùng có thể kéo, vuốt và click chọn sản phẩm.
- Sản phẩm được lựa chọn tự động di chuyển vào trung tâm.
- Sản phẩm trung tâm được phóng to và hiển thị chính diện.
- Các sản phẩm hai bên có góc nghiêng và hiệu ứng chiều sâu phù hợp.
- Tên, giá và thông tin sản phẩm tự động cập nhật.
- Nút View Details hoạt động chính xác.
- Nút Try On Now truyền đúng Product ID và tài nguyên thử đồ.
- Giao diện hoạt động mượt mà và responsive.
- Hệ thống có thể bổ sung sản phẩm mới mà không cần thay đổi thuật toán carousel.

Hãy triển khai chức năng bằng mã nguồn hoàn chỉnh, tích hợp vào website Vell hiện tại và đảm bảo toàn bộ các tương tác được xây dựng hoạt động thực tế, không chỉ dừng lại ở giao diện tĩnh.
