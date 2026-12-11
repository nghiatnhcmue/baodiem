#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bộ kiểm thử tự động cho Hệ thống Báo Điểm EMASI Nam Long.
Chạy: python tools/test_suite.py (khi local_server.py đang chạy ở http://localhost:8788)
"""

import os
import sys
import json
import sqlite3
import unicodedata
import urllib.request
import urllib.error
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
LOCAL_DB_PATH = BASE_DIR / "data" / "database.sqlite"
BASE_URL = os.environ.get("TEST_BASE_URL", "http://localhost:8788")


def normalize_vn(s):
    s = str(s).replace("đ", "d").replace("Đ", "d")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return " ".join(s.lower().split())


def post_lookup(name, grade):
    payload = json.dumps({"name": name, "grade": grade}).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}/api/lookup",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def get_raw(path):
    req = urllib.request.Request(f"{BASE_URL}{path}", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def run_tests():
    passed = 0
    failed = 0

    def check(label, cond, detail=""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"[PASS] {label}")
        else:
            failed += 1
            print(f"[FAIL] {label} -> {detail}")

    print(f"=== KIỂM THỬ HỆ THỐNG BÁO ĐIỂM EMASI ({BASE_URL}) ===\n")

    # 1. Trang chủ index.html
    st, hdrs, body = get_raw("/")
    check("Trang chủ HTTP 200 & chứa EMASI", st == 200 and b"EMASI NAM LONG" in body, f"status={st}")

    # 2. Các biến thể nhập Họ tên + Khối
    lookup_cases = [
        ("Có dấu đầy đủ", "Đoàn Hoàng Minh", "12", "EMASI-P01"),
        ("Không dấu chữ thường", "doan hoang minh", "12", "EMASI-P01"),
        ("Chữ HOA + khoảng trắng dư", "  DOAN   HOANG   MINH  ", "12", "EMASI-P01"),
        ("Không dấu viết liền", "doanhoangminh", "12", "EMASI-P01"),
        ("Đảo thứ tự từ (tên trước họ sau)", "Minh Doan Hoang", "12", "EMASI-P01"),
        ("Tên ngắn duy nhất trong khối", "Bảo Như", "12", "EMASI-P03"),
        ("Tên ngắn không dấu (Thiên Bách)", "thien bach", "10", "EMASI-P25"),
        ("Viết tắt họ đệm + tên", "D H Minh", "12", "EMASI-P01"),
        ("Viết tắt + họ đệm", "Tr Tuong Minh", "12", "00001412"),
        ("Lỗi gõ nhẹ (typo 1 ký tự)", "Doan Hong Minh", "12", "EMASI-P01"),
        ("Chữ đ/Đ đặc biệt", "đỗ thùy vân", "11", "1114"),
        ("Chữ đ/Đ viết d", "do thuy van", "11", "1114"),
        ("SBD chính xác", "EMASI-P02", "12", "EMASI-P02"),
        ("SBD số bỏ số 0 đầu (1412 -> 00001412)", "1412", "12", "00001412"),
        ("SBD chữ thường", "emasi-p16", "11", "EMASI-P16"),
    ]
    for label, q_name, q_grade, expected_sid in lookup_cases:
        st, data = post_lookup(q_name, q_grade)
        actual_sid = data.get("student", {}).get("student_id")
        check(
            label,
            st == 200 and data.get("success") is True and actual_sid == expected_sid,
            f"status={st}, expected={expected_sid}, actual={actual_sid}, data={data}",
        )

    # 3. Các trường hợp từ chối / gợi ý
    st, data = post_lookup("Minh", "12")
    check(
        "Trùng tên ngắn (Minh ở Khối 12) trả về 400",
        st == 400 and "khớp" in data.get("error", ""),
        f"status={st}, data={data}",
    )

    st, data = post_lookup("Đoàn Hoàng Minh", "10")
    check(
        "Nhập sai Khối trả về 400 + gợi ý kiểm tra Khối",
        st == 400 and "Khối" in data.get("error", ""),
        f"status={st}, data={data}",
    )

    st, data = post_lookup("Nguyễn Văn Không Tồn Tại", "11")
    check(
        "Học sinh không tồn tại trả về 400",
        st == 400 and "Không tìm thấy" in data.get("error", ""),
        f"status={st}, data={data}",
    )

    st, data = post_lookup("Đoàn Hoàng Minh", "")
    check(
        "Thiếu Khối lớp trả về 400",
        st == 400 and "Khối" in data.get("error", ""),
        f"status={st}, data={data}",
    )

    # 4. Bảo mật Directory Traversal trên /api/pdf/
    st, _hdrs, _body = get_raw("/api/pdf/../../etc/passwd")
    check("Chống Directory Traversal trả về 403/404", st in (403, 404), f"status={st}")

    # 5. Kiểm tra toàn bộ 39 học sinh trong database.sqlite + toàn bộ 39 file PDF
    conn = sqlite3.connect(LOCAL_DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT s.student_id, s.full_name, s.grade, sub.total_score, sub.pdf_key
        FROM students s
        JOIN submissions sub ON sub.student_id = s.student_id
        ORDER BY s.id
        """
    ).fetchall()
    conn.close()

    check("Database cục bộ có đủ 39 học sinh", len(rows) == 39, f"count={len(rows)}")

    all_acc_ok = True
    all_unacc_ok = True
    all_pdf_ok = True
    err_samples = []

    for r in rows:
        sid = r["student_id"]
        name = r["full_name"]
        grade = r["grade"]
        expected_score = r["total_score"]

        st1, d1 = post_lookup(name, grade)
        if not (st1 == 200 and d1.get("student", {}).get("student_id") == sid and abs(d1["scores"][0]["total_score"] - expected_score) < 1e-4):
            all_acc_ok = False
            err_samples.append(("accented", sid, st1, d1))

        st2, d2 = post_lookup(normalize_vn(name), grade)
        if not (st2 == 200 and d2.get("student", {}).get("student_id") == sid and abs(d2["scores"][0]["total_score"] - expected_score) < 1e-4):
            all_unacc_ok = False
            err_samples.append(("unaccented", sid, st2, d2))

        pdf_url = d1.get("scores", [{}])[0].get("pdf_url") if st1 == 200 else None
        if not pdf_url:
            all_pdf_ok = False
            err_samples.append(("no_pdf_url", sid))
        else:
            pst, phdrs, pbody = get_raw(pdf_url)
            ctype = phdrs.get("Content-Type", "")
            if not (pst == 200 and "application/pdf" in ctype and pbody.startswith(b"%PDF")):
                all_pdf_ok = False
                err_samples.append(("pdf_fetch", sid, pst, ctype))

    check("Toàn bộ 39/39 HS tra cứu theo tên có dấu thành công", all_acc_ok, str(err_samples[:3]))
    check("Toàn bộ 39/39 HS tra cứu theo tên không dấu thành công", all_unacc_ok, str(err_samples[:3]))
    check("Toàn bộ 39/39 file PDF tải thành công & đúng định dạng %PDF", all_pdf_ok, str(err_samples[:3]))

    print(f"\n=== KẾT QUẢ: {passed} PASS | {failed} FAIL ===")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    run_tests()
