"""
EDU Assignment & Student Analytics + CSV / JSON / PDF Reporting (Master Plan §7 — Task 5.2).
"""
from __future__ import annotations

import csv
import io
import statistics
from typing import Any

from modules.edu import storage


def compute_assignment_analytics(assignment_id: str, edu_root: str | None = None) -> dict[str, Any] | None:
    """Compute class average, median, status breakdown, most-missed questions, and error trends."""
    asgn = storage.load_assignment(assignment_id, edu_root=edu_root)
    if not asgn:
        return None
    subs = storage.list_submissions(assignment_id, edu_root=edu_root)
    active = [s for s in subs if s.get("status") != "rejected"]

    pcts = [float(s.get("percentage") or 0.0) for s in active]
    scores = [float(s.get("total_score") or 0.0) for s in active]
    legibilities = [float(s.get("legibility_score") or 0.0) for s in active]

    status_counts = {"pending": 0, "approved": 0, "modified": 0, "rejected": 0}
    for s in subs:
        st = s.get("status") or "pending"
        status_counts[st] = status_counts.get(st, 0) + 1

    # Question miss-rate & topic error trends
    q_stats: dict[str, dict[str, Any]] = {}
    topic_stats: dict[str, dict[str, float]] = {}
    for s in active:
        for q in s.get("questions") or []:
            qid = str(q.get("question_id") or "?")
            pts = float(q.get("points_awarded") or 0.0)
            mx = float(q.get("max_points") or 1.0)
            topic = str(q.get("topic") or "general")
            rec = q_stats.setdefault(qid, {"question_id": qid, "topic": topic, "attempts": 0, "missed": 0, "earned_sum": 0.0, "max_sum": 0.0})
            rec["attempts"] += 1
            rec["earned_sum"] += pts
            rec["max_sum"] += mx
            if pts < mx * 0.7:
                rec["missed"] += 1

            trec = topic_stats.setdefault(topic, {"earned": 0.0, "max": 0.0})
            trec["earned"] += pts
            trec["max"] += mx

    most_missed = []
    for rec in q_stats.values():
        avg_pct = (rec["earned_sum"] / rec["max_sum"] * 100.0) if rec["max_sum"] > 0 else 0.0
        miss_rate = (rec["missed"] / rec["attempts"] * 100.0) if rec["attempts"] > 0 else 0.0
        most_missed.append({
            "question_id": rec["question_id"],
            "topic": rec["topic"],
            "attempts": rec["attempts"],
            "missed_count": rec["missed"],
            "miss_rate_pct": round(miss_rate, 1),
            "average_pct": round(avg_pct, 1),
        })
    most_missed.sort(key=lambda x: (-x["miss_rate_pct"], x["average_pct"]))

    error_trends = [
        {
            "topic": topic,
            "accuracy_pct": round((v["earned"] / v["max"] * 100.0) if v["max"] > 0 else 0.0, 1),
        }
        for topic, v in sorted(topic_stats.items(), key=lambda kv: (kv[1]["earned"] / max(1e-6, kv[1]["max"])))
    ]

    return {
        "assignment_id": assignment_id,
        "title": asgn.get("title") or assignment_id,
        "subject": asgn.get("subject") or "",
        "class_name": asgn.get("class_name") or "",
        "max_score": asgn.get("max_score", 100.0),
        "submission_count": len(subs),
        "graded_count": len(active),
        "status_breakdown": status_counts,
        "class_average_pct": round(statistics.mean(pcts), 2) if pcts else 0.0,
        "class_median_pct": round(statistics.median(pcts), 2) if pcts else 0.0,
        "class_average_score": round(statistics.mean(scores), 2) if scores else 0.0,
        "min_pct": round(min(pcts), 2) if pcts else 0.0,
        "max_pct": round(max(pcts), 2) if pcts else 0.0,
        "avg_legibility": round(statistics.mean(legibilities), 2) if legibilities else 0.0,
        "most_missed_questions": most_missed,
        "error_trends": error_trends,
    }


def compute_student_analytics(student_id: str, edu_root: str | None = None) -> dict[str, Any]:
    """Aggregate performance trends, topic strengths/weaknesses, and legibility across assignments."""
    sid_clean = (student_id or "").strip()
    matches: list[dict[str, Any]] = []
    topic_totals: dict[str, dict[str, float]] = {}

    for asgn in storage.list_assignments(edu_root=edu_root):
        for sub in storage.list_submissions(asgn["id"], edu_root=edu_root):
            if (sub.get("student_id") or "").strip().lower() != sid_clean.lower():
                continue
            if sub.get("status") == "rejected":
                continue
            matches.append({
                "assignment_id": asgn["id"],
                "assignment_title": asgn.get("title") or asgn["id"],
                "submission_id": sub["id"],
                "status": sub.get("status"),
                "total_score": sub.get("total_score"),
                "max_score": sub.get("max_score"),
                "percentage": sub.get("percentage"),
                "legibility_score": sub.get("legibility_score"),
                "updated_at": sub.get("updated_at"),
            })
            for q in sub.get("questions") or []:
                topic = str(q.get("topic") or asgn.get("subject") or "general")
                t = topic_totals.setdefault(topic, {"earned": 0.0, "max": 0.0})
                t["earned"] += float(q.get("points_awarded") or 0.0)
                t["max"] += float(q.get("max_points") or 1.0)

    matches.sort(key=lambda m: m.get("updated_at") or "")
    pcts = [float(m.get("percentage") or 0.0) for m in matches]
    legs = [float(m.get("legibility_score") or 0.0) for m in matches]

    topic_scores = [
        {"topic": t, "accuracy_pct": round((v["earned"] / v["max"] * 100.0) if v["max"] > 0 else 0.0, 1)}
        for t, v in topic_totals.items()
    ]
    strengths = [t for t in sorted(topic_scores, key=lambda x: -x["accuracy_pct"]) if t["accuracy_pct"] >= 75.0]
    weaknesses = [t for t in sorted(topic_scores, key=lambda x: x["accuracy_pct"]) if t["accuracy_pct"] < 75.0]

    return {
        "student_id": sid_clean,
        "submission_count": len(matches),
        "average_pct": round(statistics.mean(pcts), 2) if pcts else 0.0,
        "legibility_avg": round(statistics.mean(legs), 2) if legs else 0.0,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "performance_trend": matches,
    }


def export_assignment_csv(assignment_id: str, edu_root: str | None = None) -> str | None:
    asgn = storage.load_assignment(assignment_id, edu_root=edu_root)
    if not asgn:
        return None
    subs = storage.list_submissions(assignment_id, edu_root=edu_root)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Submission ID", "Student ID", "Student Name", "Status", "Score", "Max Score", "Percentage", "Legibility", "Teacher Notes"])
    for s in subs:
        writer.writerow([
            s.get("id", ""),
            s.get("student_id", ""),
            s.get("student_name", ""),
            s.get("status", ""),
            s.get("total_score", 0),
            s.get("max_score", 0),
            s.get("percentage", 0),
            s.get("legibility_score", 0),
            s.get("teacher_notes", ""),
        ])
    return buf.getvalue()


def _pdf_escape(s: str) -> str:
    return (s or "").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def export_assignment_pdf(assignment_id: str, edu_root: str | None = None) -> bytes | None:
    """Emit a clean spec-compliant PDF 1.4 assignment analytics report with zero external deps."""
    analytics = compute_assignment_analytics(assignment_id, edu_root=edu_root)
    if analytics is None:
        return None
    subs = storage.list_submissions(assignment_id, edu_root=edu_root)

    lines = [
        f"Cyber-Lab EDU Assignment Report: {analytics['title']}",
        f"Subject: {analytics['subject'] or 'General'} | Class: {analytics['class_name'] or 'Default'}",
        f"Submissions: {analytics['submission_count']} | Avg: {analytics['class_average_pct']}% | Median: {analytics['class_median_pct']}% | Legibility: {analytics['avg_legibility']}",
        "-" * 72,
        "Most Missed Questions:",
    ]
    for q in analytics["most_missed_questions"][:8]:
        lines.append(f"  {q['question_id']} ({q['topic']}): miss rate {q['miss_rate_pct']}% | avg {q['average_pct']}%")
    lines.append("-" * 72)
    lines.append("Student Results:")
    for s in subs[:25]:
        lines.append(f"  {s.get('student_name', s.get('student_id'))}: {s.get('total_score')}/{s.get('max_score')} ({s.get('percentage')}%) [{s.get('status')}]")

    # Build minimal valid PDF 1.4 content stream
    stream_cmds = ["BT", "/F1 11 Tf", "50 750 Td", "16 TL"]
    for idx, ln in enumerate(lines):
        safe = _pdf_escape(ln.encode("latin-1", errors="replace").decode("latin-1"))
        if idx == 0:
            stream_cmds.append(f"({safe}) Tj")
        else:
            stream_cmds.append(f"T* ({safe}) Tj")
    stream_cmds.append("ET")
    stream_bytes = ("\n".join(stream_cmds) + "\n").encode("latin-1")

    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("ascii") + stream_bytes + b"endstream endobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)
