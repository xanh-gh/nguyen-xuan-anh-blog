# Hướng dẫn sử dụng & xuất bản trang web cá nhân

Trang web của **Nguyễn Xuân Anh (Master of Urban Design)** được xây dựng theo kiến trúc **web tĩnh hoàn toàn miễn phí**, không phụ thuộc phần mềm bên thứ ba (chỉ cần Python 3 có sẵn trên máy).

---

## 1. Cấu trúc thư mục

* `site.json` — Thông tin tác giả, email, giới thiệu bản thân, giấy phép `CC BY-NC-ND 4.0`.
* `docx_inbox/` — **Nơi bạn thả 15 file Word (`.docx`) vào.**
* `content/articles/` — Chứa các bài viết đã chuyển đổi (`.json` lưu ngày đăng/tóm tắt/DOI + `.html` lưu nội dung bài viết).
* `content/media/` — Hình ảnh/bản đồ được tự động trích xuất từ file Word.
* `dist/` — **Trang web hoàn chỉnh** sinh ra sau khi chạy build (đây là thư mục đưa lên mạng).
* `cap-nhat-web.bat` — Nhấp đúp để tự động nhập bài từ `docx_inbox/` và dựng lại trang web.
* `xem-thu-web.bat` — Nhấp đúp để mở trình duyệt xem trước trang web trên máy tính.

---

## 2. Quy trình đưa 15 bài Word (`.docx`) lên web

### Bước 1: Xóa 2 bài mẫu minh họa (sau khi bạn đã xem thử)
Xóa 4 file bắt đầu bằng `bai-mau-` trong thư mục `content/articles/`.

### Bước 2: Thả các file `.docx` vào `docx_inbox/`
Chép 15 file `.docx` của bạn vào thư mục `docx_inbox/`.

> **Mẹo để file Word chuyển sang web đẹp nhất:**
> * Dùng **Heading 1 / Heading 2** (hoặc **Title**) trong Word cho tên bài và các đề mục lớn để trang web tự tạo **Mục lục**.
> * Chú thích ảnh nên đặt ngay dưới ảnh và bắt đầu bằng chữ `Hình 1.`, `Sơ đồ 1.`, `Ảnh 1.`...
> * Tên bảng nên đặt ngay phía trên bảng và bắt đầu bằng chữ `Bảng 1.`...

### Bước 3: Chạy chuyển đổi & dựng trang
Nhấp đúp vào **`cap-nhat-web.bat`** (hoặc chạy lệnh):
```powershell
python scripts/import_docx.py
python scripts/build.py
```

### Bước 4: Chỉnh ngày công bố thật & ngữ cảnh bài viết
Mỗi bài sẽ có một file thông tin `content/articles/<ten-bai>.json`. Bạn mở file `.json` đó bằng Notepad / VS Code để sửa cho đúng thực tế từng bài:
* `"date"`: Ngày viết hoặc ngày công bố dạng `YYYY-MM-DD` (ví dụ `"2022-05-14"`) — trang chủ sẽ tự xếp theo đúng năm đó.
* `"sourceContext"`: Ghi chú nhẹ nguồn gốc (ví dụ `"Tạp chí Kiến trúc"`, `"Tham luận hội thảo"`, `"Báo chí"`, `"Tự luận chưa xuất bản"`).
* `"abstract"`: Đoạn tóm tắt ngắn (hoặc xóa trắng nếu không muốn hiện khung tóm tắt).
* `"doi"`: Điền mã DOI nếu bạn đã đăng bài lên Zenodo / tạp chí (ví dụ `"10.5281/zenodo.1234567"`).

Sau khi sửa `.json`, chạy lại `python scripts/build.py` (hoặc nhấp đúp `cap-nhat-web.bat`) là xong. *(Khi chạy lại `import_docx.py` để cập nhật nội dung file Word, ngày và các thông tin bạn đã sửa trong `.json` vẫn được giữ nguyên).*

---

## 3. Cách đưa trang web lên mạng miễn phí (GitHub Pages)

1. Tạo một tài khoản miễn phí trên [GitHub](https://github.com) và tạo một repository mới (ví dụ tên `nguyen-xuan-anh-research`).
2. Đẩy toàn bộ thư mục dự án lên nhánh `main` của repository đó:
   ```powershell
   git init
   git add .
   git commit -m "Khoi tao trang luu tru nghien cuu"
   git branch -M main
   git remote add origin https://github.com/<ten-tai-khoan>/nguyen-xuan-anh-research.git
   git push -u origin main
   ```
3. Trên GitHub, vào mục **Settings → Pages → Build and deployment → Source**, chọn **GitHub Actions**.
4. File `.github/workflows/pages.yml` đã được cấu hình sẵn sẽ tự động build và xuất bản trang web miễn phí tại địa chỉ `https://<ten-tai-khoan>.github.io/nguyen-xuan-anh-research/` (hoặc dùng Cloudflare Pages kết nối với repo này).

---

## 4. Gợi ý khẳng định Sở hữu trí tuệ (IP) nâng cao với 0 đồng
Với các bài **tự luận chưa xuất bản** mà bạn muốn có bằng chứng thời gian quốc tế mạnh nhất:
1. Xuất file bài viết ra PDF, đăng tải lên **[Zenodo.org](https://zenodo.org)** (chọn giấy phép `CC BY-NC-ND 4.0`).
2. Zenodo sẽ cấp miễn phí một mã **DOI** cố định gắn với tên bạn và ngày giờ công bố.
3. Copy mã DOI đó dán vào trường `"doi"` trong file `.json` của bài viết và chạy lại `cap-nhat-web.bat`.
