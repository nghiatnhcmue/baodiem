// ====================================================================
// Cloudflare Worker: Hệ thống Báo Điểm & Tra Cứu Bài Thi Trực Tuyến
// Trường Song ngữ Quốc tế EMASI Nam Long
// ====================================================================

import indexHtml from "./index.html";

const PDF_VERSION = "20261211-3";

function getExamResourceUrls(examCode, pdfVersion = PDF_VERSION) {
  const code = String(examCode || "").trim();
  if (/^100[1-4]$/.test(code)) {
    return {
      exam_pdf_url: `/api/pdf/DE_THI/Khoi10/De_Thi_CK1_Tin_10_De02_Ma_${code}.pdf?v=${pdfVersion}`,
      answer_pdf_url: `/api/pdf/DE_THI/Khoi10/Dap_An_CK1_Tin_10_De02_4Ma.pdf?v=${pdfVersion}`,
    };
  }
  if (/^110[1-4]$/.test(code)) {
    return {
      exam_pdf_url: `/api/pdf/DE_THI/Khoi11/De_Thi_CK1_Tin_11_De01_Ma_${code}.pdf?v=${pdfVersion}`,
      answer_pdf_url: `/api/pdf/DE_THI/Khoi11/Dap_An_CK1_Tin_11_De01_4Ma.pdf?v=${pdfVersion}`,
    };
  }
  if (/^120[1-4]$/.test(code)) {
    return {
      exam_pdf_url: `/api/pdf/DE_THI/Khoi12/De_Thi_CK1_Tin_12_De01_Ma_${code}.pdf?v=${pdfVersion}`,
      answer_pdf_url: `/api/pdf/DE_THI/Khoi12/Dap_An_CK1_Tin_12_De01_4Ma.pdf?v=${pdfVersion}`,
    };
  }
  return { exam_pdf_url: null, answer_pdf_url: null };
}

function normalizeVn(str) {
  if (!str) return "";
  return String(str)
    .replace(/đ/g, "d")
    .replace(/Đ/g, "d")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim()
    .replace(/\s+/g, " ");
}

function normalizeGrade(raw) {
  if (!raw) return "";
  const m = String(raw).match(/\d+/);
  if (!m) return "";
  const g = m[0];
  return g === "10" || g === "11" || g === "12" ? g : "";
}

function multisetContains(supersetTokens, subsetTokens) {
  if (subsetTokens.length === 0) return false;
  const used = new Array(supersetTokens.length).fill(false);
  for (const qt of subsetTokens) {
    let found = false;
    for (let i = 0; i < supersetTokens.length; i++) {
      if (!used[i] && supersetTokens[i] === qt) {
        used[i] = true;
        found = true;
        break;
      }
    }
    if (!found) return false;
  }
  return true;
}

function matchAbbreviatedTokens(stuTokens, qTokens) {
  if (qTokens.length < 2 || qTokens.length > stuTokens.length) return false;
  if (!qTokens.some((t) => t.length >= 2)) return false;

  const used = new Array(stuTokens.length).fill(false);
  function dfs(idx, hasStrongMatch) {
    if (idx === qTokens.length) return hasStrongMatch;
    const qt = qTokens[idx];
    for (let i = 0; i < stuTokens.length; i++) {
      if (!used[i] && stuTokens[i].startsWith(qt)) {
        used[i] = true;
        const strong =
          hasStrongMatch ||
          stuTokens[i] === qt ||
          (qt.length >= 3 && stuTokens[i].startsWith(qt));
        if (dfs(idx + 1, strong)) return true;
        used[i] = false;
      }
    }
    return false;
  }
  return dfs(0, false);
}

function levenshtein(a, b) {
  const m = a.length;
  const n = b.length;
  if (m === 0) return n;
  if (n === 0) return m;
  let prev = new Array(n + 1);
  let curr = new Array(n + 1);
  for (let j = 0; j <= n; j++) prev[j] = j;
  for (let i = 1; i <= m; i++) {
    curr[0] = i;
    for (let j = 1; j <= n; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      curr[j] = Math.min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost);
    }
    const tmp = prev;
    prev = curr;
    curr = tmp;
  }
  return prev[n];
}

function findMatchingStudents(students, rawQuery) {
  const rawTrim = String(rawQuery || "").trim();
  const qNorm = normalizeVn(rawTrim);
  if (!qNorm) return [];

  const qTokens = qNorm.split(" ").filter(Boolean);
  const qCompact = qTokens.join("");
  const qSortedCompact = [...qTokens].sort().join("");
  const qSortedStr = [...qTokens].sort().join(" ");
  const rawUpper = rawTrim.toUpperCase();
  const rawDigitsOnly = /^\d+$/.test(rawTrim);
  const rawNumericStripped = rawDigitsOnly ? rawTrim.replace(/^0+/, "") || "0" : "";

  const enriched = students.map((stu) => {
    const stuNorm = stu.full_name_norm || normalizeVn(stu.full_name);
    const stuTokens = stuNorm.split(" ").filter(Boolean);
    const stuCompact = stuTokens.join("");
    const stuSortedCompact = [...stuTokens].sort().join("");
    const stuSortedStr = [...stuTokens].sort().join(" ");
    return {
      stu,
      stuNorm,
      stuTokens,
      stuCompact,
      stuSortedCompact,
      stuSortedStr,
    };
  });

  // Tier 1: SBD / student_id exact or leading-zero-stripped numeric match
  const t1 = enriched.filter(({ stu }) => {
    const sid = String(stu.student_id || "").trim();
    if (!sid) return false;
    if (sid.toUpperCase() === rawUpper) return true;
    if (rawDigitsOnly && /^\d+$/.test(sid)) {
      const sidStripped = sid.replace(/^0+/, "") || "0";
      return sidStripped === rawNumericStripped;
    }
    return false;
  });
  if (t1.length > 0) return t1.map((x) => x.stu);

  // Tier 2: Exact normalized full name or no-space compact name
  const t2 = enriched.filter(
    ({ stuNorm, stuCompact }) => stuNorm === qNorm || stuCompact === qCompact
  );
  if (t2.length > 0) return t2.map((x) => x.stu);

  // Tier 3: Same tokens in any order (e.g. "Minh Doan Hoang")
  if (qTokens.length >= 2) {
    const t3 = enriched.filter(
      ({ stuTokens, stuSortedStr }) =>
        stuTokens.length === qTokens.length && stuSortedStr === qSortedStr
    );
    if (t3.length > 0) return t3.map((x) => x.stu);
  }

  // Tier 4a: Multiset token containment (e.g. "Hoàng Minh", "Bảo Như", unique given name)
  const t4a = enriched.filter(({ stuTokens }) =>
    multisetContains(stuTokens, qTokens)
  );
  if (t4a.length > 0) return t4a.map((x) => x.stu);

  // Tier 4b: Compact substring match (e.g. "hoangminh", "hs doan hoang minh")
  if (qCompact.length >= 4) {
    const t4b = enriched.filter(
      ({ stuCompact }) =>
        stuCompact.includes(qCompact) ||
        (stuCompact.length >= 4 && qCompact.includes(stuCompact))
    );
    if (t4b.length > 0) return t4b.map((x) => x.stu);
  }

  // Tier 4c: Abbreviated initials + name (e.g. "D H Minh", "Tr Tuong Minh")
  const t4c = enriched.filter(({ stuTokens }) =>
    matchAbbreviatedTokens(stuTokens, qTokens)
  );
  if (t4c.length > 0) return t4c.map((x) => x.stu);

  // Tier 5: Typo tolerance via Levenshtein distance
  if (qCompact.length >= 5) {
    const maxDist = qCompact.length >= 10 ? 2 : 1;
    let bestDist = Infinity;
    let bestMatches = [];
    for (const item of enriched) {
      const d1 = levenshtein(qCompact, item.stuCompact);
      const d2 = levenshtein(qSortedCompact, item.stuSortedCompact);
      const d = Math.min(d1, d2);
      if (d <= maxDist) {
        if (d < bestDist) {
          bestDist = d;
          bestMatches = [item.stu];
        } else if (d === bestDist) {
          bestMatches.push(item.stu);
        }
      }
    }
    if (bestMatches.length > 0) return bestMatches;
  }

  return [];
}

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};

function jsonResponse(payload, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json; charset=utf-8" },
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const pathname = url.pathname;

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders });
    }

    if (pathname === "/api/lookup") {
      if (request.method !== "POST") {
        return jsonResponse({ error: "Method Not Allowed" }, 405);
      }

      if (!env.DB) {
        return jsonResponse(
          {
            error:
              "Chưa cấu hình cơ sở dữ liệu Cloudflare D1 (env.DB). Vui lòng kiểm tra lại D1 binding!",
          },
          500
        );
      }

      try {
        const body = await request.json();
        const rawName = String(
          body.name ||
            body.full_name ||
            body.query ||
            body.identifier ||
            body.studentId ||
            ""
        ).trim();
        const grade = normalizeGrade(body.grade || body.khoi || "");

        if (!rawName || !grade) {
          return jsonResponse(
            {
              error:
                "Vui lòng chọn Khối lớp (Khối 10, 11 hoặc 12) và nhập Họ và tên học sinh.",
            },
            400
          );
        }

        const { results: gradeStudents } = await env.DB.prepare(
          `SELECT id, mshs, student_id, full_name, full_name_norm, class_name, grade, gender, dob, campus, email, account_id
           FROM students
           WHERE grade = ?`
        )
          .bind(grade)
          .all();

        const matches = findMatchingStudents(gradeStudents || [], rawName);

        if (matches.length === 0) {
          const { results: otherStudents } = await env.DB.prepare(
            `SELECT id, mshs, student_id, full_name, full_name_norm, class_name, grade, gender, dob, campus, email, account_id
             FROM students
             WHERE grade != ?`
          )
            .bind(grade)
            .all();
          const otherMatches = findMatchingStudents(otherStudents || [], rawName);
          if (otherMatches.length > 0) {
            return jsonResponse(
              {
                error: `Không tìm thấy học sinh "${rawName}" ở Khối ${grade}. Gợi ý: Em hãy kiểm tra xem đã chọn đúng Khối (10 / 11 / 12) chưa nhé!`,
              },
              400
            );
          }
          return jsonResponse(
            {
              error: `Không tìm thấy học sinh "${rawName}" ở Khối ${grade}. Em hãy kiểm tra lại chính tả Họ và tên và Khối lớp nhé!`,
            },
            400
          );
        }

        if (matches.length > 1) {
          return jsonResponse(
            {
              error: `Có ${matches.length} học sinh khớp với "${rawName}" trong Khối ${grade}. Em vui lòng nhập đầy đủ Họ và tên (thêm họ hoặc tên đệm) để tra cứu chính xác bài của mình!`,
            },
            400
          );
        }

        const studentRow = { ...matches[0] };
        studentRow.display_mshs = studentRow.mshs || studentRow.student_id;
        studentRow.exam_sbd = studentRow.student_id;

        const { results: subRows } = await env.DB.prepare(
          `SELECT sub.id, sub.exam_id, sub.subject_id, sub.exam_code,
                  sub.total_score, sub.part1_score, sub.part2_score, sub.part3_score,
                  sub.correct_count, sub.total_questions, sub.pdf_key, sub.status, sub.review_reason,
                  e.title as exam_title, e.code as exam_code_name,
                  subj.code as subject_code, subj.name as subject_name
           FROM submissions sub
           JOIN exams e ON sub.exam_id = e.id
           JOIN subjects subj ON sub.subject_id = subj.id
           WHERE UPPER(sub.student_id) = ?
           ORDER BY subj.sort_order, e.id`
        )
          .bind(studentRow.student_id.toUpperCase())
          .all();

        const scores = (subRows || []).map((r) => ({
          ...r,
          pdf_url: r.pdf_key ? `/api/pdf/${r.pdf_key}?v=${PDF_VERSION}` : null,
          ...getExamResourceUrls(r.exam_code),
        }));

        return jsonResponse({ success: true, student: studentRow, scores }, 200);
      } catch (err) {
        return jsonResponse(
          { error: `Lỗi máy chủ: ${err.message || String(err)}` },
          500
        );
      }
    }

    if (pathname.startsWith("/api/pdf/")) {
      const pdfKey = decodeURIComponent(pathname.replace("/api/pdf/", ""));
      if (!pdfKey) {
        return new Response("Thiếu đường dẫn file PDF.", {
          status: 400,
          headers: corsHeaders,
        });
      }

      if (!env.PDF_BUCKET) {
        return new Response("Chưa cấu hình Cloudflare R2 Bucket (env.PDF_BUCKET).", {
          status: 500,
          headers: corsHeaders,
        });
      }

      try {
        const object = await env.PDF_BUCKET.get(pdfKey);
        if (!object) {
          return new Response(`Không tìm thấy file bài thi: ${pdfKey}`, {
            status: 404,
            headers: corsHeaders,
          });
        }

        const headers = new Headers();
        object.writeHttpMetadata(headers);
        headers.set("etag", object.httpEtag);
        headers.set("Content-Type", "application/pdf");
        const fileName = pdfKey.split("/").pop();
        headers.set("Content-Disposition", `inline; filename="${fileName}"`);
        headers.set("Cache-Control", "public, max-age=60, must-revalidate");
        headers.set("Access-Control-Allow-Origin", "*");

        return new Response(object.body, { status: 200, headers });
      } catch (err) {
        return new Response(`Lỗi đọc file từ R2: ${err.message || String(err)}`, {
          status: 500,
          headers: corsHeaders,
        });
      }
    }

    return new Response(indexHtml, {
      status: 200,
      headers: {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=3600",
      },
    });
  },
};
