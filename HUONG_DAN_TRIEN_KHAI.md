# HƯỚNG DẪN TRIỂN KHAI HỆ THỐNG BÁO ĐIỂM EMASI NAM LONG
### TRƯỜNG SONG NGỮ QUỐC TẾ EMASI NAM LONG • MÔN TIN HỌC (KHỐI 10, 11, 12)

---

## 1. CHẠY THỬ NGHIỆM TRÊN MÁY TÍNH CÁ NHÂN (LOCALHOST)

### Bước 1: Mở Terminal tại thư mục dự án
```powershell
cd "D:\Thầy Nghĩa\BAO_DIEM_EMASI"
```

### Bước 2: Đồng bộ dữ liệu từ thư mục EMASI
```powershell
python tools/sync_and_upload.py
```
Lệnh này tự động:
- Đọc cơ sở dữ liệu chấm bài tại `D:\Thầy Nghĩa\EMASI\KET_QUA_CHAM\project\project.sqlite`.
- Đồng bộ 39 file PDF từ `D:\Thầy Nghĩa\EMASI\KET_QUA_CHAM\PDF_TUNG_BAI` vào `PDF_TUNG_BAI\`.
- Sinh `data\database.sqlite` (chạy local), `d1_seed.sql` (nạp Cloudflare D1) và `pdf_manifest.json`.

### Bước 3: Khởi động máy chủ cục bộ
```powershell
python tools/local_server.py
```
Mở trình duyệt truy cập: **[http://localhost:8788](http://localhost:8788)**

### Bước 4: Chạy kiểm thử tự động (tùy chọn)
```powershell
python tools/test_suite.py
```

---

## 2. TRIỂN KHAI LÊN CLOUDFLARE (WORKER + D1 + R2)

Toàn bộ tài nguyên Cloudflare được tách riêng cho EMASI (`bao-diem-emasi`, `bao-diem-emasi-pdf`), không ảnh hưởng đến hệ thống của Chu Văn An.

### Bước 2.1: Đăng nhập Cloudflare Wrangler
```powershell
npx wrangler login
```

### Bước 2.2: Tạo Cloudflare D1 Database & Nạp Dữ Liệu
```powershell
npx wrangler d1 create bao-diem-emasi
```
Sao chép `database_id` do Cloudflare in ra và thay thế giá trị `REPLACE_WITH_EMASI_D1_DATABASE_ID` trong [wrangler.toml](file:///d:/Thầy%20Nghĩa/BAO_DIEM_EMASI/wrangler.toml).

Sau đó nạp cấu trúc bảng và dữ liệu 39 học sinh lên D1:
```powershell
npx wrangler d1 execute bao-diem-emasi --file=schema.sql --remote
npx wrangler d1 execute bao-diem-emasi --file=d1_seed.sql --remote
```

### Bước 2.3: Tạo Cloudflare R2 Bucket & Tải 39 File PDF Lên
```powershell
npx wrangler r2 bucket create bao-diem-emasi-pdf
```
Tải toàn bộ thư mục `PDF_TUNG_BAI/` lên bucket `bao-diem-emasi-pdf`:
- **Cách 1 (Script nhanh bằng OAuth Wrangler)**:
  ```powershell
  python tools/upload_r2_fast.py --account-id <CLOUDFLARE_ACCOUNT_ID> --bucket bao-diem-emasi-pdf
  ```
- **Cách 2 (Dùng S3 API Key qua biến môi trường)**:
  Đặt `CF_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` rồi chạy:
  ```powershell
  python tools/sync_and_upload.py --upload-r2 --bucket bao-diem-emasi-pdf
  ```

### Bước 2.4: Deploy Cloudflare Worker
```powershell
npx wrangler deploy
```
Sau khi deploy xong, Wrangler sẽ cung cấp URL công khai `https://bao-diem-emasi.<subdomain>.workers.dev` để gửi cho học sinh EMASI Nam Long tra cứu!
