"""
EDU Rubric & AI-Assisted Pre-Grading Engine (Master Plan §4 — Task 5.1).

Produces per-question pre-grades, confidence scores, feedback notes, legibility
insight, and flags uncertain items for human teacher verification.
Always starts in status='pending' — teacher confirmation is required before finalization.
"""
from __future__ import annotations

import re
from typing import Any


def parse_student_answers(ocr_text: str, rubric: list[dict[str, Any]]) -> dict[str, str]:
    """Parse 'Q1: answer' or '1. answer' lines from OCR text into {question_id: answer}."""
    answers: dict[str, str] = {}
    if not ocr_text:
        return answers
    lines = [ln.strip() for ln in ocr_text.splitlines() if ln.strip()]
    current_qid: str | None = None
    rubric_ids = {str(q.get("question_id")).upper(): str(q.get("question_id")) for q in rubric}

    for ln in lines:
        m = re.match(r"^(Q?\d+)[\.\):\-]\s*(.*)$", ln, re.IGNORECASE)
        if m:
            raw_key = m.group(1).upper()
            q_key = rubric_ids.get(raw_key) or rubric_ids.get(f"Q{raw_key.lstrip('Q')}") or raw_key
            current_qid = q_key
            answers[q_key] = (m.group(2) or "").strip()
        elif current_qid is not None:
            answers[current_qid] = (answers.get(current_qid, "") + " " + ln).strip()
    return answers


def _extract_numbers(text: str) -> list[float]:
    """Extract numeric literals (integers/decimals) from text without merging adjacent words."""
    nums: list[float] = []
    for raw in re.findall(r"(?<![a-z0-9_.])-?\d+(?:\.\d+)?(?![a-z0-9_.])", (text or "").lower()):
        try:
            nums.append(float(raw))
        except ValueError:
            continue
    return nums


def _keyword_present(kw: str, text_low: str) -> bool:
    """Match short tokens with boundaries so 'r' doesn't match 'wrong' or '12' doesn't match '120'."""
    kw = (kw or "").strip().lower()
    if not kw:
        return False
    if len(kw) <= 3 or kw.replace(".", "", 1).lstrip("-").isdigit():
        return re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", text_low) is not None
    return kw in text_low


def _score_question_deterministic(q: dict[str, Any], student_answer: str) -> dict[str, Any]:
    qid = str(q.get("question_id") or "Q1")
    max_pts = float(q.get("max_points") or 10.0)
    expected = (q.get("expected_answer") or "").strip()
    keywords = [str(k).strip().lower() for k in (q.get("keywords") or []) if str(k).strip()]
    ans = (student_answer or "").strip()
    ans_low = ans.lower()
    exp_low = expected.lower()

    if not ans:
        return {
            "question_id": qid,
            "topic": q.get("topic") or "general",
            "student_answer": "",
            "expected_answer": expected,
            "points_awarded": 0.0,
            "max_points": max_pts,
            "confidence": 0.95,
            "needs_review": False,
            "feedback": "No answer provided.",
        }

    # Exact match (ignoring whitespace differences)
    if exp_low and re.sub(r"\s+", "", ans_low) == re.sub(r"\s+", "", exp_low):
        return {
            "question_id": qid,
            "topic": q.get("topic") or "general",
            "student_answer": ans,
            "expected_answer": expected,
            "points_awarded": round(max_pts, 2),
            "max_points": max_pts,
            "confidence": 0.95,
            "needs_review": False,
            "feedback": "Matches expected answer.",
        }

    # Numeric value guard: if expected answer contains numbers (e.g. "36 watts", "3 amps", "915 MHz"),
    # never award full marks when the student's numeric value doesn't match (fixes "12 watts" -> 10/10 bug).
    exp_nums = _extract_numbers(exp_low)
    ans_nums = _extract_numbers(ans_low)
    if exp_nums:
        remaining = list(ans_nums)
        matched_nums = 0
        for en in exp_nums:
            idx = next((i for i, an in enumerate(remaining) if abs(an - en) <= 1e-6), None)
            if idx is not None:
                matched_nums += 1
                remaining.pop(idx)
        num_ratio = matched_nums / len(exp_nums)
        # Also evaluate non-numeric concept/unit tokens
        unit_kws = [
            tok for tok in (keywords or re.findall(r"[a-z][a-z0-9]*", exp_low))
            if not tok.replace(".", "", 1).lstrip("-").isdigit() and len(tok) >= 2
        ]
        unit_hits = [kw for kw in unit_kws if _keyword_present(kw, ans_low)] if unit_kws else []
        unit_ratio = (len(unit_hits) / len(unit_kws)) if unit_kws else 1.0

        if num_ratio >= 1.0 and unit_ratio >= 1.0 and not remaining:
            return {
                "question_id": qid,
                "topic": q.get("topic") or "general",
                "student_answer": ans,
                "expected_answer": expected,
                "points_awarded": round(max_pts, 2),
                "max_points": max_pts,
                "confidence": 0.92,
                "needs_review": False,
                "feedback": "Matches expected numeric value and units.",
            }

        if num_ratio < 1.0:
            # Wrong or missing numeric answer: award at most 20% credit if units/concepts match
            awarded = round(max_pts * (0.2 * unit_ratio if unit_kws else 0.0), 2)
            exp_fmt = ", ".join(f"{n:g}" for n in exp_nums)
            ans_fmt = ", ".join(f"{n:g}" for n in ans_nums) or "none"
            return {
                "question_id": qid,
                "topic": q.get("topic") or "general",
                "student_answer": ans,
                "expected_answer": expected,
                "points_awarded": awarded,
                "max_points": max_pts,
                "confidence": 0.72,
                "needs_review": True,
                "feedback": f"Numeric value mismatch (expected {exp_fmt}, found {ans_fmt}).",
            }

        # Numbers match, but units/concepts partially missing or extra numbers present
        ratio = round(0.75 * num_ratio + 0.25 * unit_ratio, 4)
        awarded = round(max_pts * min(0.9, ratio), 2)
        return {
            "question_id": qid,
            "topic": q.get("topic") or "general",
            "student_answer": ans,
            "expected_answer": expected,
            "points_awarded": awarded,
            "max_points": max_pts,
            "confidence": 0.68,
            "needs_review": True,
            "feedback": f"Numeric value matches; check units/concepts ({', '.join(unit_hits) or 'missing units'}).",
        }

    # Substring match for non-numeric answers
    if exp_low and _keyword_present(exp_low, ans_low):
        return {
            "question_id": qid,
            "topic": q.get("topic") or "general",
            "student_answer": ans,
            "expected_answer": expected,
            "points_awarded": round(max_pts, 2),
            "max_points": max_pts,
            "confidence": 0.92,
            "needs_review": False,
            "feedback": "Matches expected answer.",
        }

    # Keyword coverage scoring (keep short numeric & 2-char tech tokens like 'i2c', 'ac', 'dc', 'pa', 'rx', 'tx', and formula letters)
    raw_tokens = re.findall(r"[a-z0-9]+", exp_low)
    inferred_kws = [tok for tok in raw_tokens if len(tok) >= 2 or tok.isdigit()]
    if not inferred_kws:
        inferred_kws = raw_tokens
    target_kws = keywords or inferred_kws
    if target_kws:
        hits = [kw for kw in target_kws if _keyword_present(kw, ans_low)]
        ratio = len(hits) / len(target_kws)
        awarded = round(max_pts * ratio, 2)
        needs_review = 0.0 < ratio < 1.0
        fb = (
            f"Matched {len(hits)}/{len(target_kws)} rubric concepts ({', '.join(hits) or 'none'})."
            if needs_review
            else ("All key rubric concepts present." if ratio >= 1.0 else "Missing expected rubric concepts.")
        )
        return {
            "question_id": qid,
            "topic": q.get("topic") or "general",
            "student_answer": ans,
            "expected_answer": expected,
            "points_awarded": awarded,
            "max_points": max_pts,
            "confidence": round(0.65 if needs_review else 0.85, 2),
            "needs_review": needs_review,
            "feedback": fb,
        }

    return {
        "question_id": qid,
        "topic": q.get("topic") or "general",
        "student_answer": ans,
        "expected_answer": expected,
        "points_awarded": round(max_pts * 0.5, 2),
        "max_points": max_pts,
        "confidence": 0.45,
        "needs_review": True,
        "feedback": "Manual teacher review recommended (no exact answer key).",
    }


def pregrade_submission(
    *,
    assignment: dict[str, Any],
    student_id: str,
    student_name: str,
    ocr_result: dict[str, Any],
    explicit_answers: dict[str, str] | None = None,
    capture_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Generate a complete pre-grading record (status='pending') ready for storage & teacher review.
    """
    rubric = assignment.get("rubric") or []
    parsed_answers = parse_student_answers(ocr_result.get("text") or "", rubric)
    if isinstance(explicit_answers, dict):
        for k, v in explicit_answers.items():
            parsed_answers[str(k)] = str(v)

    graded_questions = [
        _score_question_deterministic(q, parsed_answers.get(str(q.get("question_id")), ""))
        for q in rubric
    ]
    total_score = round(sum(q["points_awarded"] for q in graded_questions), 2)
    max_score = round(sum(q["max_points"] for q in graded_questions) or float(assignment.get("max_score") or 100.0), 2)
    pct = round((total_score / max_score) * 100.0, 2) if max_score > 0 else 0.0

    return {
        "assignment_id": assignment["id"],
        "assignment_title": assignment.get("title") or assignment["id"],
        "student_id": (student_id or "student").strip(),
        "student_name": (student_name or student_id or "Student").strip(),
        "status": "pending",
        "total_score": total_score,
        "max_score": max_score,
        "percentage": pct,
        "legibility_score": float(ocr_result.get("legibility_score") or 0.8),
        "ocr": ocr_result,
        "capture": capture_meta or {},
        "questions": graded_questions,
        "teacher_notes": "",
        "review_history": [],
        "gradebook_pushes": [],
    }
