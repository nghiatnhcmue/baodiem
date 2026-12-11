#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Chuyển đổi toàn bộ file Đề thi và Đáp án (.docx) của EMASI sang PDF (sử dụng Microsoft Word COM)
để học sinh xem trực tiếp trên trình duyệt web.
"""

import time
import shutil
import tempfile
from pathlib import Path
import win32com.client

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SRC_DIR = Path(r"C:\Users\USER\Downloads\EMASI-TIN-CK1\EMASI-TIN-CK1")
DEFAULT_DST_DIR = BASE_DIR / "DE_THI"

GRADE_FOLDERS = [
    ("Khoi_10", "Khoi10"),
    ("Khoi_11", "Khoi11"),
    ("Khoi_12", "Khoi12"),
]


def collect_docx_tasks(src_root: Path, dst_root: Path):
    tasks = []
    for src_sub, dst_sub in GRADE_FOLDERS:
        folder = src_root / src_sub
        if not folder.exists():
            continue
        for docx_path in sorted(folder.glob("*.docx")):
            name = docx_path.name
            if name.startswith("~$") or name.startswith("Ma_Tran_"):
                continue
            out_pdf = dst_root / dst_sub / (docx_path.stem + ".pdf")
            tasks.append((docx_path, out_pdf))
    return tasks


def start_word():
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    return word


def convert_all(src_root=DEFAULT_SRC_DIR, dst_root=DEFAULT_DST_DIR):
    tasks = collect_docx_tasks(Path(src_root), Path(dst_root))
    if not tasks:
        print(f"[!] Không tìm thấy file .docx đề thi/đáp án trong {src_root}")
        return False

    print(f"[*] Chuẩn bị xuất {len(tasks)} file DOCX sang PDF...")
    tmp_dir = Path(tempfile.mkdtemp(prefix="emasi_pdf_"))
    word = start_word()
    converted = 0

    try:
        for idx, (src_docx, out_pdf) in enumerate(tasks, 1):
            out_pdf.parent.mkdir(parents=True, exist_ok=True)
            tmp_docx = tmp_dir / f"{idx}_{src_docx.name}"
            shutil.copy2(src_docx, tmp_docx)

            for attempt in range(2):
                doc = None
                try:
                    doc = word.Documents.Open(str(tmp_docx), ReadOnly=True, AddToRecentFiles=False)
                    # wdExportFormatPDF = 17, wdSaveChanges = 0
                    doc.SaveAs2(str(out_pdf), FileFormat=17)
                    converted += 1
                    size_kb = out_pdf.stat().st_size / 1024
                    print(f"  [{idx}/{len(tasks)}] {out_pdf.relative_to(BASE_DIR).as_posix()} ({size_kb:.1f} KB)")
                    break
                except Exception as err:
                    if attempt == 0:
                        print(f"  [!] Thử lại {src_docx.name} sau lỗi COM: {err}")
                        try:
                            word.Quit(0)
                        except Exception:
                            pass
                        time.sleep(1.0)
                        word = start_word()
                    else:
                        raise
                finally:
                    if doc is not None:
                        try:
                            doc.Close(0)
                        except Exception:
                            pass
                time.sleep(0.15)
    finally:
        try:
            word.Quit(0)
        except Exception:
            pass
        time.sleep(0.5)
        shutil.rmtree(tmp_dir, ignore_errors=True)

    print(f"\n[THÀNH CÔNG] Đã xuất {converted}/{len(tasks)} file PDF vào {dst_root}")
    return converted == len(tasks)


if __name__ == "__main__":
    ok = convert_all()
    if not ok:
        raise SystemExit(1)
