#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Công cụ trích xuất dữ liệu điểm từ EMASI, đồng bộ PDF bài thi và chuẩn bị cho Cloudflare D1 & R2.
"""

import os
import re
import json
import shutil
import sqlite3
import unicodedata
import argparse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE_DB = Path(r"D:\Thầy Nghĩa\EMASI\KET_QUA_CHAM\project\project.sqlite")
DEFAULT_SOURCE_PDF_DIR = Path(r"D:\Thầy Nghĩa\EMASI\KET_QUA_CHAM\PDF_TUNG_BAI")
LOCAL_PDF_DIR = BASE_DIR / "PDF_TUNG_BAI"
LOCAL_DB_PATH = BASE_DIR / "data" / "database.sqlite"
SEED_SQL_PATH = BASE_DIR / "d1_seed.sql"
MANIFEST_PATH = BASE_DIR / "pdf_manifest.json"


def normalize_vn_text(s):
    """Chuẩn hóa chuỗi tiếng Việt: bỏ dấu, đ->d, chữ thường, chỉ giữ chữ/số và 1 khoảng trắng."""
    if not s:
        return ""
    s = str(s).replace("đ", "d").replace("Đ", "d")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def sql_str(val):
    """Định dạng chuỗi an toàn cho file SQL seed (trả về NULL nếu None)."""
    if val is None:
        return "NULL"
    escaped = str(val).replace("'", "''")
    return f"'{escaped}'"


def sql_num(val, default="NULL"):
    """Định dạng số cho file SQL seed."""
    if val is None:
        return default
    return str(val)


def sync_and_index_pdfs(source_pdf_dir=DEFAULT_SOURCE_PDF_DIR):
    """Đồng bộ các file PDF từ thư mục nguồn EMASI sang PDF_TUNG_BAI/ và lập chỉ mục theo SBD."""
    src_dir = Path(source_pdf_dir)
    if src_dir.exists():
        copied = 0
        src_rel_paths = set()
        for src_file in src_dir.rglob("*.pdf"):
            rel_sub = src_file.relative_to(src_dir)
            src_rel_paths.add(rel_sub.as_posix())
            dest_file = LOCAL_PDF_DIR / rel_sub
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            need_copy = (
                not dest_file.exists()
                or dest_file.stat().st_size != src_file.stat().st_size
                or int(dest_file.stat().st_mtime) != int(src_file.stat().st_mtime)
            )
            if need_copy:
                shutil.copy2(src_file, dest_file)
                copied += 1

        removed = 0
        if LOCAL_PDF_DIR.exists():
            for existing in list(LOCAL_PDF_DIR.rglob("*.pdf")):
                rel_local = existing.relative_to(LOCAL_PDF_DIR).as_posix()
                if rel_local not in src_rel_paths:
                    existing.unlink()
                    removed += 1

        if copied or removed:
            print(f"[*] Đã đồng bộ {copied} file PDF mới/cập nhật, xóa {removed} file cũ từ {src_dir}")
    else:
        print(f"[!] Cảnh báo: Không tìm thấy thư mục nguồn PDF {src_dir}, dùng PDF cục bộ nếu có.")

    pdf_map = {}
    total_size = 0
    if LOCAL_PDF_DIR.exists():
        for file_path in sorted(LOCAL_PDF_DIR.rglob("*.pdf")):
            rel_path = file_path.relative_to(BASE_DIR).as_posix()
            sbd = file_path.name.split("_")[0].strip()
            size = file_path.stat().st_size
            total_size += size
            pdf_map[sbd] = {
                "sbd": sbd,
                "relative_path": rel_path,
                "file_name": file_path.name,
                "size_bytes": size,
            }

    print(f"[*] Đã lập chỉ mục {len(pdf_map)} file PDF ({total_size / (1024 * 1024):.2f} MB)")
    return pdf_map


def infer_grade(grade_snapshot, class_name):
    """Xác định khối lớp ('10', '11', '12') từ grade_snapshot hoặc tên lớp."""
    g = str(grade_snapshot or "").strip()
    if g in ("10", "11", "12"):
        return g
    digits = re.findall(r"\d+", str(class_name or ""))
    if digits and digits[0] in ("10", "11", "12"):
        return digits[0]
    return g or "10"


def map_score_status(raw_status):
    """Chuẩn hóa trạng thái bài thi để hiển thị thân thiện cho học sinh."""
    st = str(raw_status or "").strip().upper()
    if st in ("", "PRELIMINARY", "FINAL", "GRADED", "VALID"):
        return "VALID"
    return st


def extract_and_build(source_db_path=DEFAULT_SOURCE_DB, source_pdf_dir=DEFAULT_SOURCE_PDF_DIR):
    """Trích xuất dữ liệu từ EMASI project.sqlite và sinh d1_seed.sql + data/database.sqlite."""
    source_db_path = Path(source_db_path)
    if not source_db_path.exists():
        print(f"[!] Không tìm thấy database nguồn: {source_db_path}")
        return False

    print(f"[*] Đọc dữ liệu nguồn từ: {source_db_path}")
    src_conn = sqlite3.connect(source_db_path)
    src_conn.row_factory = sqlite3.Row
    src_cur = src_conn.cursor()

    pdf_map = sync_and_index_pdfs(source_pdf_dir)

    LOCAL_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if LOCAL_DB_PATH.exists():
        LOCAL_DB_PATH.unlink()

    dest_conn = sqlite3.connect(LOCAL_DB_PATH)
    dest_cur = dest_conn.cursor()

    schema_path = BASE_DIR / "schema.sql"
    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    dest_cur.executescript(schema_sql)

    sql_lines = [
        "-- ====================================================================",
        "-- DỮ LIỆU BAN ĐẦU CHO CLOUDFLARE D1 - EMASI NAM LONG",
        "-- Được tự động tạo từ tools/sync_and_upload.py",
        "-- ====================================================================",
        "",
        "PRAGMA foreign_keys = OFF;",
        "",
    ]

    # 1. Academic Year
    sql_lines.append("-- 1. Năm học")
    sql_lines.append(
        "INSERT OR REPLACE INTO academic_years (id, code, name, is_active) "
        "VALUES (1, '2026-2027', 'Năm học 2026 - 2027', 1);"
    )
    dest_cur.execute(
        "INSERT OR REPLACE INTO academic_years (id, code, name, is_active) VALUES (1, '2026-2027', 'Năm học 2026 - 2027', 1)"
    )

    # 2. Subjects
    sql_lines.append("\n-- 2. Danh mục Môn học")
    subjects_rows = src_cur.execute("SELECT id, code, name FROM subjects ORDER BY id").fetchall()
    for idx, s in enumerate(subjects_rows, 1):
        s_id, s_code, s_name = s["id"], s["code"], s["name"]
        sql_lines.append(
            f"INSERT OR REPLACE INTO subjects (id, code, name, sort_order) "
            f"VALUES ({s_id}, {sql_str(s_code)}, {sql_str(s_name)}, {idx});"
        )
        dest_cur.execute(
            "INSERT OR REPLACE INTO subjects (id, code, name, sort_order) VALUES (?, ?, ?, ?)",
            (s_id, s_code, s_name, idx),
        )

    # 3. Exams
    sql_lines.append("\n-- 3. Kỳ thi")
    exams_rows = src_cur.execute("SELECT id, code, name, term FROM exams ORDER BY id").fetchall()
    for ex in exams_rows:
        ex_id = ex["id"]
        ex_code = ex["code"]
        ex_title = ex["name"]
        ex_term = ex["term"] or "CUOI_KY_1"
        sql_lines.append(
            f"INSERT OR REPLACE INTO exams (id, academic_year_id, code, title, term) "
            f"VALUES ({ex_id}, 1, {sql_str(ex_code)}, {sql_str(ex_title)}, {sql_str(ex_term)});"
        )
        dest_cur.execute(
            "INSERT OR REPLACE INTO exams (id, academic_year_id, code, title, term) VALUES (?, 1, ?, ?, ?)",
            (ex_id, ex_code, ex_title, ex_term),
        )

    # 4 & 5. Candidates + Submissions + Scores
    joined_rows = src_cur.execute(
        """
        SELECT c.id AS cand_id,
               c.student_id AS cand_student_id,
               c.full_name,
               c.class_name,
               c.date_of_birth,
               c.gender,
               c.grade_snapshot,
               sub.exam_id,
               sub.subject_id,
               sub.resolved_student_id,
               sub.resolved_exam_code,
               sub.recognized_exam_code,
               sc.raw_points,
               sc.max_points,
               sc.computed_score,
               sc.final_score,
               sc.status AS score_status,
               sc.detail_json
        FROM candidates c
        JOIN submissions sub ON sub.candidate_id = c.id
        LEFT JOIN scores sc ON sc.submission_id = sub.id
        ORDER BY c.id
        """
    ).fetchall()

    print(f"[*] Đang đồng bộ {len(joined_rows)} học sinh và bài thi...")

    sql_lines.append("\n-- 4. Học sinh")
    submission_sql_lines = ["\n-- 5. Điểm thi & Bài làm chi tiết"]

    missing_pdfs = []
    seen_students = set()
    sub_count = 0

    for row in joined_rows:
        sid = str(row["resolved_student_id"] or row["cand_student_id"] or "").strip()
        full_name = unicodedata.normalize("NFC", str(row["full_name"] or "").strip())
        full_name_norm = normalize_vn_text(full_name)
        class_name = str(row["class_name"] or "").strip()
        grade = infer_grade(row["grade_snapshot"], class_name)
        gender = str(row["gender"] or "").strip()
        dob = str(row["date_of_birth"] or "").strip()
        campus = "EMASI-NAM-LONG"

        if sid not in seen_students:
            seen_students.add(sid)
            sql_lines.append(
                "INSERT OR REPLACE INTO students "
                "(mshs, student_id, full_name, full_name_norm, class_name, grade, gender, dob, campus, email, account_id, password_hash) "
                f"VALUES ({sql_str(sid)}, {sql_str(sid)}, {sql_str(full_name)}, {sql_str(full_name_norm)}, "
                f"{sql_str(class_name)}, {sql_str(grade)}, {sql_str(gender)}, {sql_str(dob)}, {sql_str(campus)}, NULL, NULL, NULL);"
            )
            dest_cur.execute(
                """
                INSERT OR REPLACE INTO students
                (mshs, student_id, full_name, full_name_norm, class_name, grade, gender, dob, campus, email, account_id, password_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL)
                """,
                (sid, sid, full_name, full_name_norm, class_name, grade, gender, dob, campus),
            )

        exam_id = row["exam_id"]
        subject_id = row["subject_id"]
        exam_code = str(row["resolved_exam_code"] or row["recognized_exam_code"] or "").strip()

        detail_items = []
        if row["detail_json"]:
            try:
                detail_items = json.loads(row["detail_json"])
            except Exception:
                detail_items = []

        part1_items = [x for x in detail_items if str(x.get("question_id", "")).startswith("part1")]
        part2_items = [x for x in detail_items if str(x.get("question_id", "")).startswith("part2")]
        part3_items = [x for x in detail_items if str(x.get("question_id", "")).startswith("part3")]

        p1 = round(sum(float(x.get("awarded") or 0) for x in part1_items), 4)
        p2 = round(sum(float(x.get("awarded") or 0) for x in part2_items), 4)
        p3 = round(sum(float(x.get("awarded") or 0) for x in part3_items), 4) if part3_items else None

        total_questions = len(detail_items)
        correct_count = sum(
            1
            for x in detail_items
            if float(x.get("maximum") or 0) > 0
            and float(x.get("awarded") or 0) >= float(x.get("maximum") or 0) - 1e-6
        )

        raw_total = row["final_score"] if row["final_score"] is not None else row["computed_score"]
        total_score = round(float(raw_total), 4) if raw_total is not None else -1
        status = map_score_status(row["score_status"])
        review_reason = ""

        pdf_key = ""
        if sid in pdf_map:
            pdf_key = pdf_map[sid]["relative_path"]
        else:
            missing_pdfs.append((sid, full_name))

        submission_sql_lines.append(
            "INSERT OR REPLACE INTO submissions "
            "(exam_id, subject_id, student_id, exam_code, total_score, part1_score, part2_score, part3_score, "
            "correct_count, total_questions, confidence, pdf_key, status, review_reason) "
            f"VALUES ({exam_id}, {subject_id}, {sql_str(sid)}, {sql_str(exam_code)}, {total_score}, "
            f"{p1}, {p2}, {sql_num(p3)}, {correct_count}, {total_questions}, 1.0, {sql_str(pdf_key)}, "
            f"{sql_str(status)}, {sql_str(review_reason)});"
        )
        dest_cur.execute(
            """
            INSERT OR REPLACE INTO submissions
            (exam_id, subject_id, student_id, exam_code, total_score, part1_score, part2_score, part3_score,
             correct_count, total_questions, confidence, pdf_key, status, review_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1.0, ?, ?, ?)
            """,
            (
                exam_id,
                subject_id,
                sid,
                exam_code,
                total_score,
                p1,
                p2,
                p3,
                correct_count,
                total_questions,
                pdf_key,
                status,
                review_reason,
            ),
        )
        sub_count += 1

    sql_lines.extend(submission_sql_lines)
    sql_lines.append("")

    with open(SEED_SQL_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(sql_lines))

    dest_conn.commit()
    dest_conn.close()
    src_conn.close()

    manifest_data = {
        "generated_at": str(os.path.getmtime(SEED_SQL_PATH)),
        "total_pdfs": len(pdf_map),
        "files": pdf_map,
    }
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest_data, f, ensure_ascii=False, indent=2)

    print("\n[THÀNH CÔNG] Dữ liệu EMASI đã được tạo xong:")
    print(f" -> File SQL nạp vào Cloudflare D1: {SEED_SQL_PATH} ({os.path.getsize(SEED_SQL_PATH) / 1024:.1f} KB)")
    print(f" -> SQLite Database cục bộ: {LOCAL_DB_PATH} ({os.path.getsize(LOCAL_DB_PATH) / 1024:.1f} KB)")
    print(f" -> Danh mục File PDF: {MANIFEST_PATH}")
    print(f" -> Tổng số học sinh: {len(seen_students)}")
    print(f" -> Tổng số bài chấm: {sub_count}")
    if missing_pdfs:
        print(f" [!] Cảnh báo: Có {len(missing_pdfs)} bài chưa khớp PDF: {missing_pdfs}")
    else:
        print(" -> Khớp PDF 1-1: 100% đầy đủ.")
    return True


def upload_r2(bucket_name, account_id=None, access_key=None, secret_key=None):
    """Tải toàn bộ file PDF lên Cloudflare R2 bucket thông qua boto3 S3 API."""
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        print("[!] Cần cài đặt boto3 để upload lên R2: pip install boto3")
        return False

    account_id = account_id or os.environ.get("CF_ACCOUNT_ID")
    access_key = access_key or os.environ.get("R2_ACCESS_KEY_ID")
    secret_key = secret_key or os.environ.get("R2_SECRET_ACCESS_KEY")

    if not (account_id and access_key and secret_key and bucket_name):
        print("[!] Thiếu thông tin xác thực Cloudflare R2:")
        print("    Cần biến môi trường: CF_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY")
        return False

    endpoint_url = f"https://{account_id}.r2.cloudflarestorage.com"
    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(signature_version="s3v4"),
    )

    pdf_map = sync_and_index_pdfs()
    total = len(pdf_map)
    print(f"[*] Bắt đầu tải {total} file PDF lên R2 bucket '{bucket_name}'...")

    success = 0
    for idx, (_sbd, item) in enumerate(pdf_map.items(), 1):
        rel_path = item["relative_path"]
        abs_path = BASE_DIR / rel_path
        try:
            s3.upload_file(
                Filename=str(abs_path),
                Bucket=bucket_name,
                Key=rel_path,
                ExtraArgs={"ContentType": "application/pdf"},
            )
            success += 1
            if idx % 10 == 0 or idx == total:
                print(f"    [{idx}/{total}] Đã tải: {rel_path}")
        except Exception as e:
            print(f"    [X] Lỗi tải {rel_path}: {e}")

    print(f"\n[THÀNH CÔNG] Đã tải {success}/{total} file PDF lên Cloudflare R2!")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Quản lý và đồng bộ dữ liệu Tra Cứu Điểm EMASI")
    parser.add_argument("--sync", action="store_true", default=True, help="Trích xuất dữ liệu SQLite -> d1_seed.sql")
    parser.add_argument("--upload-r2", action="store_true", help="Tải PDF lên Cloudflare R2")
    parser.add_argument("--bucket", type=str, default="bao-diem-emasi-pdf", help="Tên R2 Bucket")
    parser.add_argument("--source-db", type=str, default=str(DEFAULT_SOURCE_DB), help="Đường dẫn project.sqlite nguồn")
    parser.add_argument("--source-pdf", type=str, default=str(DEFAULT_SOURCE_PDF_DIR), help="Thư mục PDF_TUNG_BAI nguồn")

    args = parser.parse_args()

    if args.upload_r2:
        upload_r2(args.bucket)
    else:
        extract_and_build(args.source_db, args.source_pdf)
