"""EDU Teacher Module Flask Blueprint (Master Plan §§4–8 — Phase 5.1 & 5.2)."""
from __future__ import annotations

import json
import sys
from io import BytesIO

from flask import Blueprint, jsonify, request, send_file

import config as config_module

if config_module.REPO_ROOT not in sys.path:
    sys.path.insert(0, config_module.REPO_ROOT)

from modules.edu import capture, grading, integration, reporting, review, storage

bp = Blueprint("edu", __name__)


@bp.route("/api/edu/assignments", methods=["GET", "POST"])
def api_edu_assignments():
    if request.method == "GET":
        items = storage.list_assignments()
        return jsonify({"assignments": items, "count": len(items)})
    data = request.get_json() or {}
    title = (data.get("title") or "").strip()
    if not title:
        return jsonify({"error": "title required"}), 400
    doc = storage.create_assignment(
        title=title,
        subject=str(data.get("subject") or ""),
        class_name=str(data.get("class_name") or ""),
        rubric=data.get("rubric") if isinstance(data.get("rubric"), list) else [],
        assignment_id=data.get("id"),
    )
    return jsonify({"success": True, "assignment": doc}), 201


@bp.route("/api/edu/assignments/<assignment_id>", methods=["GET"])
def api_edu_assignment_detail(assignment_id: str):
    doc = storage.load_assignment(assignment_id)
    if not doc:
        return jsonify({"error": "Assignment not found"}), 404
    doc["submissions"] = storage.list_submissions(assignment_id)
    return jsonify({"assignment": doc})


@bp.route("/api/edu/assignments/<assignment_id>/submissions", methods=["GET", "POST"])
def api_edu_submissions(assignment_id: str):
    asgn = storage.load_assignment(assignment_id)
    if not asgn:
        return jsonify({"error": "Assignment not found"}), 404
    if request.method == "GET":
        subs = storage.list_submissions(assignment_id)
        return jsonify({"submissions": subs, "count": len(subs)})

    # Support multipart upload (4K scanned image) OR JSON payload
    image_bytes = None
    if request.content_type and "multipart/form-data" in request.content_type:
        student_id = (request.form.get("student_id") or "").strip()
        student_name = (request.form.get("student_name") or student_id).strip()
        manual_text = (request.form.get("manual_text") or "").strip()
        answers_raw = request.form.get("answers") or ""
        explicit_answers = None
        if answers_raw:
            try:
                explicit_answers = json.loads(answers_raw)
            except json.JSONDecodeError:
                explicit_answers = None
        if "file" in request.files and request.files["file"].filename:
            image_bytes = request.files["file"].read()
    else:
        data = request.get_json() or {}
        student_id = (data.get("student_id") or "").strip()
        student_name = (data.get("student_name") or student_id).strip()
        manual_text = (data.get("manual_text") or data.get("ocr_text") or "").strip()
        explicit_answers = data.get("answers") if isinstance(data.get("answers"), dict) else None

    if not student_id:
        return jsonify({"error": "student_id required"}), 400

    capture_meta = {"deskewed": False, "method": "text_only"}
    processed_img = image_bytes
    if image_bytes:
        processed_img, capture_meta = capture.deskew_document_image(image_bytes)

    ocr_res = capture.extract_text_from_document(processed_img, manual_text=manual_text)
    pregraded = grading.pregrade_submission(
        assignment=asgn,
        student_id=student_id,
        student_name=student_name,
        ocr_result=ocr_res,
        explicit_answers=explicit_answers,
        capture_meta=capture_meta,
    )
    archived = storage.save_submission_archive(
        assignment_id=assignment_id,
        grading_doc=pregraded,
        original_image_bytes=processed_img,
    )
    return jsonify({"success": True, "submission": archived}), 201


@bp.route("/api/edu/assignments/<assignment_id>/submissions/<submission_id>", methods=["GET"])
def api_edu_submission_detail(assignment_id: str, submission_id: str):
    sub = storage.load_submission(assignment_id, submission_id)
    if not sub:
        return jsonify({"error": "Submission not found"}), 404
    return jsonify({"submission": sub})


@bp.route("/api/edu/assignments/<assignment_id>/submissions/<submission_id>/files/<filename>", methods=["GET"])
def api_edu_submission_file(assignment_id: str, submission_id: str, filename: str):
    path = storage.get_submission_file_path(assignment_id, submission_id, filename)
    if not path:
        return jsonify({"error": "Archive file not found"}), 404
    mime = "image/jpeg" if filename.endswith(".jpg") else ("image/png" if filename.endswith(".png") else "application/json")
    return send_file(path, mimetype=mime, download_name=filename)


@bp.route("/api/edu/assignments/<assignment_id>/submissions/<submission_id>/review", methods=["POST"])
def api_edu_submission_review(assignment_id: str, submission_id: str):
    data = request.get_json() or {}
    ok, res = review.apply_teacher_review(
        assignment_id=assignment_id,
        submission_id=submission_id,
        status=str(data.get("status") or ""),
        reviewer=str(data.get("reviewer") or "teacher"),
        teacher_notes=str(data.get("teacher_notes") or ""),
        question_overrides=data.get("question_overrides"),
    )
    if not ok:
        return jsonify({"success": False, "error": res}), 400
    return jsonify({"success": True, "submission": res})


@bp.route("/api/edu/assignments/<assignment_id>/analytics", methods=["GET"])
def api_edu_assignment_analytics(assignment_id: str):
    report = reporting.compute_assignment_analytics(assignment_id)
    if report is None:
        return jsonify({"error": "Assignment not found"}), 404
    return jsonify({"analytics": report})


@bp.route("/api/edu/assignments/<assignment_id>/export", methods=["GET"])
def api_edu_assignment_export(assignment_id: str):
    fmt = (request.args.get("format") or "csv").strip().lower()
    if fmt == "csv":
        csv_txt = reporting.export_assignment_csv(assignment_id)
        if csv_txt is None:
            return jsonify({"error": "Assignment not found"}), 404
        return send_file(BytesIO(csv_txt.encode("utf-8")), mimetype="text/csv", as_attachment=True, download_name=f"edu_{assignment_id}.csv")
    if fmt == "json":
        report = reporting.compute_assignment_analytics(assignment_id)
        if report is None:
            return jsonify({"error": "Assignment not found"}), 404
        subs = storage.list_submissions(assignment_id)
        payload = json.dumps({"analytics": report, "submissions": subs}, indent=2).encode("utf-8")
        return send_file(BytesIO(payload), mimetype="application/json", as_attachment=True, download_name=f"edu_{assignment_id}.json")
    if fmt == "pdf":
        pdf_bytes = reporting.export_assignment_pdf(assignment_id)
        if pdf_bytes is None:
            return jsonify({"error": "Assignment not found"}), 404
        return send_file(BytesIO(pdf_bytes), mimetype="application/pdf", as_attachment=True, download_name=f"edu_{assignment_id}.pdf")
    return jsonify({"error": f"Unsupported format '{fmt}'; use csv, json, or pdf"}), 400


@bp.route("/api/edu/students/<student_id>/analytics", methods=["GET"])
def api_edu_student_analytics(student_id: str):
    return jsonify({"analytics": reporting.compute_student_analytics(student_id)})


# --- GradebookAdapter Endpoints ---


@bp.route("/api/edu/gradebooks", methods=["GET"])
def api_edu_gradebooks():
    return jsonify({"providers": integration.list_gradebook_providers()})


@bp.route("/api/edu/gradebooks/<provider_id>/config", methods=["POST"])
def api_edu_gradebook_config(provider_id: str):
    data = request.get_json() or {}
    ok, res = integration.save_gradebook_config(
        provider_id,
        base_url=data.get("base_url"),
        course_id=data.get("course_id"),
        api_token=data.get("api_token"),
    )
    if not ok:
        return jsonify({"success": False, "error": res}), 400
    return jsonify({"success": True, "config": res})


@bp.route("/api/edu/gradebooks/<provider_id>/sync", methods=["POST"])
def api_edu_gradebook_sync(provider_id: str):
    data = request.get_json() or {}
    assignment_id = (data.get("assignment_id") or "").strip()
    adapter = integration.get_adapter(provider_id)
    if not adapter:
        return jsonify({"success": False, "error": f"Unknown provider '{provider_id}'"}), 400
    asgn = storage.load_assignment(assignment_id)
    if not asgn:
        return jsonify({"success": False, "error": "Assignment not found"}), 404
    return jsonify({"success": True, "sync": adapter.sync_assignment(asgn)})


@bp.route("/api/edu/gradebooks/<provider_id>/push", methods=["POST"])
def api_edu_gradebook_push(provider_id: str):
    data = request.get_json() or {}
    ok, res = integration.push_submission_grade(
        provider_id=provider_id,
        assignment_id=str(data.get("assignment_id") or "").strip(),
        submission_id=str(data.get("submission_id") or "").strip(),
        confirmed=bool(data.get("confirmed", False)),
    )
    if not ok:
        return jsonify({"success": False, "error": res}), 400
    return jsonify({"success": True, "receipt": res})
