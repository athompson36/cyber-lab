"""
EDU Teacher Review & Verification Workflow (Master Plan §6 — Task 5.1).

Status lifecycle:
  - pending   : AI pre-graded, awaiting teacher verification
  - approved  : teacher confirmed AI scores as-is
  - modified  : teacher adjusted one or more scores/comments and confirmed
  - rejected  : submission rejected (e.g. unreadable scan, wrong page)
"""
from __future__ import annotations

from typing import Any

from modules.edu import storage

ALLOWED_STATUSES = ("pending", "approved", "modified", "rejected")


def apply_teacher_review(
    *,
    assignment_id: str,
    submission_id: str,
    status: str,
    reviewer: str = "teacher",
    teacher_notes: str = "",
    question_overrides: list[dict[str, Any]] | None = None,
    edu_root: str | None = None,
) -> tuple[bool, dict[str, Any] | str]:
    st = (status or "").strip().lower()
    if st not in ALLOWED_STATUSES:
        return False, f"Invalid review status '{status}'; allowed: {', '.join(ALLOWED_STATUSES)}"

    sub = storage.load_submission(assignment_id, submission_id, edu_root=edu_root)
    if not sub:
        return False, "Submission not found"

    questions = list(sub.get("questions") or [])
    modified_any = False
    if isinstance(question_overrides, list) and question_overrides:
        by_qid = {str(q.get("question_id")): q for q in questions}
        for ov in question_overrides:
            if not isinstance(ov, dict):
                continue
            qid = str(ov.get("question_id") or "")
            if qid not in by_qid:
                continue
            q = by_qid[qid]
            if ov.get("points_awarded") is not None:
                new_pts = max(0.0, min(float(q.get("max_points") or 100.0), float(ov["points_awarded"])))
                if new_pts != q.get("points_awarded"):
                    q["points_awarded"] = round(new_pts, 2)
                    modified_any = True
            if ov.get("feedback") is not None:
                q["feedback"] = str(ov["feedback"]).strip()
                modified_any = True
            q["needs_review"] = False

    if modified_any and st == "approved":
        st = "modified"

    total_score = round(sum(float(q.get("points_awarded") or 0.0) for q in questions), 2)
    max_score = round(sum(float(q.get("max_points") or 0.0) for q in questions) or float(sub.get("max_score") or 100.0), 2)
    pct = round((total_score / max_score) * 100.0, 2) if max_score > 0 else 0.0

    prev_status = sub.get("status", "pending")
    sub["questions"] = questions
    sub["total_score"] = total_score
    sub["max_score"] = max_score
    sub["percentage"] = pct
    sub["status"] = st
    if teacher_notes:
        sub["teacher_notes"] = teacher_notes.strip()
    history = list(sub.get("review_history") or [])
    history.append({
        "from_status": prev_status,
        "to_status": st,
        "reviewer": (reviewer or "teacher").strip(),
        "notes": (teacher_notes or "").strip(),
        "total_score": total_score,
        "timestamp": storage.utc_now(),
    })
    sub["review_history"] = history

    saved = storage.save_submission_archive(
        assignment_id=assignment_id,
        submission_id=submission_id,
        grading_doc=sub,
        original_image_bytes=None,  # preserve original.jpg untouched
        edu_root=edu_root,
    )
    return True, saved
