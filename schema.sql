-- ====================================================================
-- CƠ SỞ DỮ LIỆU BÁO ĐIỂM & BÀI THI HỌC SINH - EMASI NAM LONG
-- Tương thích hoàn toàn với SQLite và Cloudflare D1
-- ====================================================================

-- 1. Bảng Năm học
CREATE TABLE IF NOT EXISTS academic_years (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,          -- Ví dụ: 2026-2027
    name TEXT NOT NULL,                 -- Ví dụ: Năm học 2026 - 2027
    is_active INTEGER DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 2. Bảng Môn học
CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,          -- Ví dụ: TIN10, TIN11, TIN12
    name TEXT NOT NULL,                 -- Ví dụ: Tin học 10, Tin học 11, Tin học 12
    sort_order INTEGER DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 3. Bảng Kỳ thi / Đợt kiểm tra
CREATE TABLE IF NOT EXISTS exams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year_id INTEGER REFERENCES academic_years(id),
    code TEXT NOT NULL UNIQUE,          -- Ví dụ: EMASI_CK1_2026
    title TEXT NOT NULL,                -- Ví dụ: Kiểm tra Cuối HK1 - Tin học 10/11/12 (EMASI Nam Long)
    term TEXT DEFAULT 'CUOI_KY_1',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 4. Bảng Học sinh
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mshs TEXT,                          -- Mã số học sinh (nếu có)
    student_id TEXT NOT NULL UNIQUE,    -- SBD / Mã bài thi (ví dụ: EMASI-P01, 00001412, 1103)
    full_name TEXT NOT NULL,            -- Họ và tên học sinh có dấu NFC
    full_name_norm TEXT NOT NULL,       -- Họ và tên chuẩn hóa (không dấu, chữ thường, 1 khoảng trắng)
    class_name TEXT NOT NULL,           -- Lớp (ví dụ: 10, 10E, 10I1, 10IGCSE1, 11, 11E, 12)
    grade TEXT NOT NULL,                -- Khối ('10', '11', '12')
    gender TEXT DEFAULT '',
    dob TEXT DEFAULT '',                -- Ngày sinh (tùy chọn, không bắt buộc)
    campus TEXT DEFAULT 'EMASI-NAM-LONG',
    email TEXT,
    account_id TEXT,
    password_hash TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_students_grade ON students(grade);
CREATE INDEX IF NOT EXISTS idx_students_name_norm ON students(full_name_norm);
CREATE INDEX IF NOT EXISTS idx_students_sid ON students(student_id);
CREATE INDEX IF NOT EXISTS idx_students_class ON students(class_name);

-- 5. Bảng Điểm thi & Bài làm chi tiết
CREATE TABLE IF NOT EXISTS submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL REFERENCES exams(id),
    subject_id INTEGER NOT NULL REFERENCES subjects(id),
    student_id TEXT NOT NULL REFERENCES students(student_id),
    exam_code TEXT,                     -- Mã đề thi (ví dụ: 1201, 1103, 1002)
    total_score REAL NOT NULL,          -- Điểm tổng (ví dụ: 6.1, 10.0)
    part1_score REAL DEFAULT 0,         -- Điểm Phần I (Trắc nghiệm nhiều lựa chọn)
    part2_score REAL DEFAULT 0,         -- Điểm Phần II (Trắc nghiệm Đúng / Sai)
    part3_score REAL DEFAULT NULL,      -- Điểm Phần III (Trả lời ngắn, NULL nếu kỳ thi chỉ có 2 phần)
    correct_count INTEGER DEFAULT 0,    -- Số câu đạt điểm tối đa
    total_questions INTEGER DEFAULT 0,  -- Tổng số câu hỏi
    confidence REAL DEFAULT 1.0,
    pdf_key TEXT,                       -- Đường dẫn R2 / local tới file PDF bài thi
    status TEXT DEFAULT 'VALID',        -- VALID, REVIEW, ABSENT
    review_reason TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(exam_id, subject_id, student_id)
);

CREATE INDEX IF NOT EXISTS idx_submissions_student ON submissions(student_id);
CREATE INDEX IF NOT EXISTS idx_submissions_exam_sub ON submissions(exam_id, subject_id);
