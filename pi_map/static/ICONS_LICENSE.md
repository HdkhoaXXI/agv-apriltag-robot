# Biểu tượng của trang bản đồ AGV – nguồn và giấy phép

Toàn bộ biểu tượng của trang nằm trong **một file duy nhất**: `pi_map/static/icons.svg`
(`<symbol id="i-…">`, dùng bằng `<use href="#i-…">`). **Không tải từ CDN** – trang phải chạy được
khi Pi không có Internet. Sprite được **nhúng thẳng vào trang** (`app.py` đọc file, template chèn
vào `<body>` trong một khối ẩn), nên `currentColor` lấy đúng màu chữ của giao diện đang dùng và
không phát sinh thêm một yêu cầu HTTP nào.

## Nguồn

Các đường path trong `icons.svg` được **vẽ tay trong repo này** (tác giả: dự án codes_AGV), **không
sao chép path data từ bộ biểu tượng nào**. Chúng chỉ **đi theo quy ước hình thức của bộ Lucide** để
nhìn đồng bộ:

| Quy ước | Giá trị |
|---|---|
| Lưới | 24 × 24 |
| Độ dày nét | 1.75 |
| Màu nét | `currentColor` (tự theo màu chữ / theme) |
| Tô nền | `none` |
| Đầu / góc nét | `round` |
| Phần tử | **chỉ `<path>`** – để canvas dùng chung đúng đường path qua `Path2D` |

Vì thế **không có nghĩa vụ ghi công nào** với bên thứ ba. Dòng dưới giữ lại cho trường hợp **sau này
có chép path thật từ Lucide vào sprite** – khi đó phải giữ nguyên giấy phép ISC của họ:

> Lucide – https://lucide.dev – giấy phép **ISC**
> Copyright (c) 2022, Lucide Contributors (fork của Feather Icons, (c) 2013-2022 Cole Bemis).
> Cho phép dùng / sửa / phân phối, miễn giữ lại thông báo bản quyền và giấy phép này.

**Nếu chép path của Lucide vào `icons.svg`**: ghi rõ tên biểu tượng gốc trong chú thích của
`<symbol>` đó và chuyển dòng ISC ở trên thành mục "Giấy phép áp dụng".

## Thêm / sửa biểu tượng

1. Thêm `<symbol id="i-<tên>" viewBox="0 0 24 24">` vào `icons.svg`, **chỉ dùng `<path>`**.
2. Dùng trong HTML: `<svg class="ic" aria-hidden="true"><use href="#i-<tên>"></use></svg>`.
   Nút **chỉ có biểu tượng** phải có `title` **và** `aria-label` tiếng Việt.
3. Muốn vẽ trên canvas: `drawIcon(ctx, "i-<tên>", x, y, px, màu)` (`static/icons.js` – đọc `d` ngay
   từ sprite đã nhúng nên không bao giờ lệch phong cách).
4. Hàng rào test: `pi_map/tests/test_icons.py` – không còn emoji / ký tự làm biểu tượng trong
   HTML / JS, mọi `<use>` trỏ tới `<symbol>` có thật, nút chỉ-biểu-tượng có `aria-label`.
