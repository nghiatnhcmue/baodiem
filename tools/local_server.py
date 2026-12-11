#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Máy chủ phát triển cục bộ (Local Server) cho Website Báo Điểm EMASI Nam Long.
Chạy: python tools/local_server.py
Mặc định truy cập tại: http://localhost:8788
"""

import os
import re
import json
import sqlite3
import unicodedata
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, unquote

BASE_DIR = Path(__file__).resolve().parent.parent
LOCAL_DB_PATH = BASE_DIR / "data" / "database.sqlite"
PORT = int(os.environ.get("PORT", 8788))


def normalize_vn(text):
    """Chuẩn hóa chuỗi tiếng Việt: bỏ dấu, đ->d, chữ thường, 1 khoảng trắng."""
    if not text:
        return ""
    s = str(text).replace("đ", "d").replace("Đ", "d")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def normalize_grade(raw):
    """Chuẩn hóa khối lớp về '10', '11' hoặc '12'."""
    if not raw:
        return ""
    m = re.search(r"\d+", str(raw))
    if not m:
        return ""
    g = m.group(0)
    return g if g in ("10", "11", "12") else ""


def multiset_contains(superset_tokens, subset_tokens):
    if not subset_tokens:
        return False
    used = [False] * len(superset_tokens)
    for qt in subset_tokens:
        found = False
        for i, st in enumerate(superset_tokens):
            if not used[i] and st == qt:
                used[i] = True
                found = True
                break
        if not found:
            return False
    return True


def match_abbreviated_tokens(stu_tokens, q_tokens):
    if len(q_tokens) < 2 or len(q_tokens) > len(stu_tokens):
        return False
    if not any(len(t) >= 2 for t in q_tokens):
        return False

    used = [False] * len(stu_tokens)

    def dfs(idx, has_strong):
        if idx == len(q_tokens):
            return has_strong
        qt = q_tokens[idx]
        for i, st in enumerate(stu_tokens):
            if not used[i] and st.startswith(qt):
                used[i] = True
                strong = has_strong or (st == qt) or (len(qt) >= 3 and st.startswith(qt))
                if dfs(idx + 1, strong):
                    return True
                used[i] = False
        return False

    return dfs(0, False)


def levenshtein(a, b):
    m, n = len(a), len(b)
    if m == 0:
        return n
    if n == 0:
        return m
    prev = list(range(n + 1))
    curr = [0] * (n + 1)
    for i in range(1, m + 1):
        curr[0] = i
        for j in range(1, n + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev, curr = curr, prev
    return prev[n]


def find_matching_students(students, raw_query):
    raw_trim = str(raw_query or "").strip()
    q_norm = normalize_vn(raw_trim)
    if not q_norm:
        return []

    q_tokens = [t for t in q_norm.split(" ") if t]
    q_compact = "".join(q_tokens)
    q_sorted_tokens = sorted(q_tokens)
    q_sorted_str = " ".join(q_sorted_tokens)
    q_sorted_compact = "".join(q_sorted_tokens)
    raw_upper = raw_trim.upper()
    raw_digits_only = raw_trim.isdigit()
    raw_num_stripped = (raw_trim.lstrip("0") or "0") if raw_digits_only else ""

    enriched = []
    for stu in students:
        stu_norm = stu.get("full_name_norm") or normalize_vn(stu.get("full_name"))
        stu_tokens = [t for t in stu_norm.split(" ") if t]
        stu_compact = "".join(stu_tokens)
        stu_sorted_tokens = sorted(stu_tokens)
        enriched.append(
            {
                "stu": stu,
                "stu_norm": stu_norm,
                "stu_tokens": stu_tokens,
                "stu_compact": stu_compact,
                "stu_sorted_str": " ".join(stu_sorted_tokens),
                "stu_sorted_compact": "".join(stu_sorted_tokens),
            }
        )

    # Tier 1: SBD / student_id
    t1 = []
    for item in enriched:
        sid = str(item["stu"].get("student_id") or "").strip()
        if not sid:
            continue
        if sid.upper() == raw_upper:
            t1.append(item["stu"])
        elif raw_digits_only and sid.isdigit() and (sid.lstrip("0") or "0") == raw_num_stripped:
            t1.append(item["stu"])
    if t1:
        return t1

    # Tier 2: Exact normalized name or no-space compact name
    t2 = [
        x["stu"]
        for x in enriched
        if x["stu_norm"] == q_norm or x["stu_compact"] == q_compact
    ]
    if t2:
        return t2

    # Tier 3: Same tokens in any order
    if len(q_tokens) >= 2:
        t3 = [
            x["stu"]
            for x in enriched
            if len(x["stu_tokens"]) == len(q_tokens) and x["stu_sorted_str"] == q_sorted_str
        ]
        if t3:
            return t3

    # Tier 4a: Multiset token containment
    t4a = [x["stu"] for x in enriched if multiset_contains(x["stu_tokens"], q_tokens)]
    if t4a:
        return t4a

    # Tier 4b: Compact substring match
    if len(q_compact) >= 4:
        t4b = [
            x["stu"]
            for x in enriched
            if q_compact in x["stu_compact"]
            or (len(x["stu_compact"]) >= 4 and x["stu_compact"] in q_compact)
        ]
        if t4b:
            return t4b

    # Tier 4c: Abbreviated initials + name
    t4c = [x["stu"] for x in enriched if match_abbreviated_tokens(x["stu_tokens"], q_tokens)]
    if t4c:
        return t4c

    # Tier 5: Typo tolerance via Levenshtein
    if len(q_compact) >= 5:
        max_dist = 2 if len(q_compact) >= 10 else 1
        best_dist = 10**9
        best_matches = []
        for item in enriched:
            d = min(
                levenshtein(q_compact, item["stu_compact"]),
                levenshtein(q_sorted_compact, item["stu_sorted_compact"]),
            )
            if d <= max_dist:
                if d < best_dist:
                    best_dist = d
                    best_matches = [item["stu"]]
                elif d == best_dist:
                    best_matches.append(item["stu"])
        if best_matches:
            return best_matches

    return []


def query_student_scores(data):
    """Truy vấn điểm và bài thi học sinh theo Họ tên (mọi định dạng) + Khối lớp."""
    if not LOCAL_DB_PATH.exists():
        return {"error": "Chưa có cơ sở dữ liệu. Hãy chạy 'python tools/sync_and_upload.py' trước!"}

    raw_name = str(
        data.get("name")
        or data.get("full_name")
        or data.get("query")
        or data.get("identifier")
        or data.get("studentId")
        or ""
    ).strip()
    grade = normalize_grade(data.get("grade") or data.get("khoi") or "")

    if not raw_name or not grade:
        return {
            "error": "Vui lòng chọn Khối lớp (Khối 10, 11 hoặc 12) và nhập Họ và tên học sinh."
        }

    conn = sqlite3.connect(LOCAL_DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    grade_rows = [
        dict(r)
        for r in cur.execute(
            """
            SELECT id, mshs, student_id, full_name, full_name_norm, class_name, grade, gender, dob, campus, email, account_id
            FROM students
            WHERE grade = ?
            """,
            (grade,),
        ).fetchall()
    ]

    matches = find_matching_students(grade_rows, raw_name)

    if not matches:
        other_rows = [
            dict(r)
            for r in cur.execute(
                """
                SELECT id, mshs, student_id, full_name, full_name_norm, class_name, grade, gender, dob, campus, email, account_id
                FROM students
                WHERE grade != ?
                """,
                (grade,),
            ).fetchall()
        ]
        other_matches = find_matching_students(other_rows, raw_name)
        conn.close()
        if other_matches:
            return {
                "error": f'Không tìm thấy học sinh "{raw_name}" ở Khối {grade}. Gợi ý: Em hãy kiểm tra xem đã chọn đúng Khối (10 / 11 / 12) chưa nhé!'
            }
        return {
            "error": f'Không tìm thấy học sinh "{raw_name}" ở Khối {grade}. Em hãy kiểm tra lại chính tả Họ và tên và Khối lớp nhé!'
        }

    if len(matches) > 1:
        conn.close()
        return {
            "error": f'Có {len(matches)} học sinh khớp với "{raw_name}" trong Khối {grade}. Em vui lòng nhập đầy đủ Họ và tên (thêm họ hoặc tên đệm) để tra cứu chính xác bài của mình!'
        }

    student_data = dict(matches[0])
    student_data["display_mshs"] = student_data.get("mshs") or student_data["student_id"]
    student_data["exam_sbd"] = student_data["student_id"]

    sub_rows = cur.execute(
        """
        SELECT sub.id, sub.exam_id, sub.subject_id, sub.exam_code,
               sub.total_score, sub.part1_score, sub.part2_score, sub.part3_score,
               sub.correct_count, sub.total_questions, sub.pdf_key, sub.status, sub.review_reason,
               e.title as exam_title, e.code as exam_code_name,
               subj.code as subject_code, subj.name as subject_name
        FROM submissions sub
        JOIN exams e ON sub.exam_id = e.id
        JOIN subjects subj ON sub.subject_id = subj.id
        WHERE UPPER(sub.student_id) = ?
        ORDER BY subj.sort_order, e.id
        """,
        (student_data["student_id"].upper(),),
    ).fetchall()
    conn.close()

    PDF_VERSION = "20261211-3"

    def get_exam_resource_urls(exam_code):
        code = str(exam_code or "").strip()
        if re.match(r"^100[1-4]$", code):
            return {
                "exam_pdf_url": f"/api/pdf/DE_THI/Khoi10/De_Thi_CK1_Tin_10_De02_Ma_{code}.pdf?v={PDF_VERSION}",
                "answer_pdf_url": f"/api/pdf/DE_THI/Khoi10/Dap_An_CK1_Tin_10_De02_4Ma.pdf?v={PDF_VERSION}",
            }
        if re.match(r"^110[1-4]$", code):
            return {
                "exam_pdf_url": f"/api/pdf/DE_THI/Khoi11/De_Thi_CK1_Tin_11_De01_Ma_{code}.pdf?v={PDF_VERSION}",
                "answer_pdf_url": f"/api/pdf/DE_THI/Khoi11/Dap_An_CK1_Tin_11_De01_4Ma.pdf?v={PDF_VERSION}",
            }
        if re.match(r"^120[1-4]$", code):
            return {
                "exam_pdf_url": f"/api/pdf/DE_THI/Khoi12/De_Thi_CK1_Tin_12_De01_Ma_{code}.pdf?v={PDF_VERSION}",
                "answer_pdf_url": f"/api/pdf/DE_THI/Khoi12/Dap_An_CK1_Tin_12_De01_4Ma.pdf?v={PDF_VERSION}",
            }
        return {"exam_pdf_url": None, "answer_pdf_url": None}

    scores = []
    for r in sub_rows:
        item = dict(r)
        item["pdf_url"] = f"/api/pdf/{item['pdf_key']}?v={PDF_VERSION}" if item.get("pdf_key") else None
        item.update(get_exam_resource_urls(item.get("exam_code")))
        scores.append(item)

    return {"success": True, "student": student_data, "scores": scores}


class BaoDiemRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/lookup":
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")
            try:
                data = json.loads(body)
                res = query_student_scores(data)
            except Exception as e:
                res = {"error": f"Lỗi xử lý yêu cầu: {str(e)}"}

            self.send_response(200 if res.get("success") else 400)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(res, ensure_ascii=False).encode("utf-8"))
            return

        self.send_error(404, "Endpoint not found")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path.startswith("/api/pdf/"):
            rel_pdf_path = path[len("/api/pdf/"):].lstrip("/")
            file_path = (BASE_DIR / rel_pdf_path).resolve()

            try:
                file_path.relative_to(BASE_DIR)
            except ValueError:
                self.send_error(403, "Forbidden")
                return

            if not file_path.exists() or not file_path.is_file():
                self.send_error(404, "File Not Found")
                return

            file_size = file_path.stat().st_size
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(file_size))
            self.send_header("Content-Disposition", f'inline; filename="{file_path.name}"')
            self.send_header("Cache-Control", "public, max-age=60, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

            with open(file_path, "rb") as f:
                while chunk := f.read(65536):
                    self.wfile.write(chunk)
            return

        if path == "/":
            self.path = "/index.html"

        return super().do_GET()


def run_server():
    server_address = ("", PORT)
    httpd = HTTPServer(server_address, BaoDiemRequestHandler)
    print("\n" + "=" * 60)
    print("   HỆ THỐNG TRA CỨU ĐIỂM & BÀI THI - EMASI NAM LONG")
    print(f"   Máy chủ cục bộ đang chạy tại: http://localhost:{PORT}")
    print("   Nhấn Ctrl+C để dừng máy chủ.")
    print("=" * 60 + "\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Đã dừng máy chủ cục bộ.")


if __name__ == "__main__":
    run_server()
