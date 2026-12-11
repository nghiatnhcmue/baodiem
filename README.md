# HỆ THỐNG TRA CỨU ĐIỂM THI & BÀI LÀM HỌC SINH (SERVERLESS)
> **TRƯỜNG SONG NGỮ QUỐC TẾ EMASI NAM LONG**  
> Cổng thông tin tra cứu kết quả kiểm tra Cuối Học kỳ 1 môn Tin học (Khối 10, 11, 12) và xem trực tiếp bài làm PDF đã chấm.  
> Xây dựng trên nền tảng Cloudflare Serverless (Workers + D1 Database + R2 Object Storage) với chi phí vận hành $0.

---

## ✨ Tính Năng Nổi Bật

- ⚡ **Tra Cứu Linh Hoạt Theo Khối & Họ Tên**:
  - Học sinh chỉ cần chọn **Khối lớp** (`Khối 10`, `Khối 11`, `Khối 12`) và nhập **Họ và tên** (hoặc **SBD**).
  - Tự động nhận diện mọi kiểu nhập:
    - Có dấu hoặc không dấu (`Đoàn Hoàng Minh`, `doan hoang minh`).
    - Chữ hoa/thường, thừa khoảng trắng, hoặc viết liền (`doanhoangminh`).
    - Đảo thứ tự từ (`Minh Doan Hoang`), tên ngắn nếu không trùng (`Bảo Như`, `Thiên Bách`).
    - Viết tắt họ đệm (`D H Minh`, `Tr Tuong Minh`) hoặc gõ nhầm nhẹ 1–2 ký tự.
    - Nhập SBD (`EMASI-P01`, `00001412`, hoặc `1412`).
- 📱 **Giao diện Thích ứng Toàn diện (Full Responsive)**:
  - Hoạt động mượt mà trên điện thoại, máy tính bảng và máy tính.
  - Tích hợp **Chế độ Toàn màn hình bài thi PDF** với phím tắt `Escape`, mở tab mới và tải về PDF.
- 📊 **Bảng điểm chi tiết 2 phần (Chuẩn cấu trúc đề Tin học)**:
  - Điểm tổng kết & xếp loại (`Xuất sắc`, `Giỏi`, `Khá`, `Đạt`, `Cần cố gắng`).
  - Phân tích **Phần I (Trắc nghiệm nhiều lựa chọn)** và **Phần II (Trắc nghiệm Đúng / Sai)**; tự động hiển thị thêm Phần III nếu kỳ thi sau có phần Trả lời ngắn.
- 📄 **Trình xem bài thi PDF trực tuyến**:
  - Nhúng trực tiếp file PDF bài quét đã chấm cho toàn bộ 39 học sinh Khối 10/11/12.

---

## 🛠️ Cấu Trúc Thư Mục

```text
BAO_DIEM_EMASI/
├── index.html                   # Giao diện Responsive (Tailwind CSS + Vue 3)
├── worker.js                    # Cloudflare Worker phục vụ web + /api/lookup + /api/pdf/*
├── functions/api/               # Cloudflare Pages Functions (tương thích nếu deploy Pages)
│   ├── lookup.js                # POST /api/lookup
│   └── pdf/[...path].js         # GET /api/pdf/*
├── tools/
│   ├── sync_and_upload.py       # Đồng bộ dữ liệu từ D:\Thầy Nghĩa\EMASI\KET_QUA_CHAM
│   ├── local_server.py          # Máy chủ chạy thử offline tại http://localhost:8788
│   ├── upload_r2_fast.py        # Script upload nhanh PDF lên Cloudflare R2
│   └── test_suite.py            # Bộ kiểm thử tự động toàn bộ 39 HS & 39 PDF
├── schema.sql                   # Cấu trúc SQLite / Cloudflare D1
├── d1_seed.sql                  # Dữ liệu SQL nạp lên Cloudflare D1
├── wrangler.toml                # Cấu hình Cloudflare Worker, D1 và R2 riêng cho EMASI
├── package.json                 # Scripts npm/wrangler
├── HUONG_DAN_TRIEN_KHAI.md      # Hướng dẫn chi tiết chạy local & deploy Cloudflare
└── .gitignore                   # Loại trừ PDF_TUNG_BAI/ và *.sqlite khỏi Git
```

---

## 🚀 Hướng Dẫn Sử Dụng Nhanh (Localhost)

```powershell
# 1. Đồng bộ dữ liệu & PDF từ D:\Thầy Nghĩa\EMASI\KET_QUA_CHAM
python tools/sync_and_upload.py

# 2. Khởi động máy chủ thử nghiệm
python tools/local_server.py

# 3. Chạy bộ kiểm thử tự động (trong terminal khác)
python tools/test_suite.py
```

Mở trình duyệt tại: `http://localhost:8788`
