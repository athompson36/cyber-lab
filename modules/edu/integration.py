"""
EDU Modular GradebookAdapter Integrations (Master Plan §8 — Task 5.2).

Abstract base class GradebookAdapter with concrete providers:
  - GoogleClassroomAdapter (google_classroom)
  - CanvasAdapter          (canvas)
  - PowerSchoolAdapter     (powerschool)
  - SkywardAdapter         (skyward)

Safety rule (Master Plan §8):
  Manual teacher confirmation (`confirmed=True`) AND finalized review status
  (`approved` or `modified`) are strictly required before pushing any grade.
"""
from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from typing import Any

from modules.edu import storage


def _config_path(edu_root: str | None = None) -> str:
    return os.path.join(storage.get_edu_root(edu_root), "gradebook_config.json")


def _load_gradebook_configs(edu_root: str | None = None) -> dict[str, Any]:
    path = _config_path(edu_root)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return {}


class GradebookAdapter(ABC):
    """Unified GradebookAdapter contract (Master Plan §8)."""

    provider_id: str = ""
    display_name: str = ""
    default_base_url: str = ""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = dict(config or {})
        self.authenticated = False

    @abstractmethod
    def authenticate(self) -> tuple[bool, str]:
        """Validate stored credentials/tokens for this gradebook provider."""

    @abstractmethod
    def sync_assignment(self, assignment: dict[str, Any]) -> dict[str, Any]:
        """Map/sync a Cyber-Lab EDU assignment to an external gradebook coursework item."""

    @abstractmethod
    def push_grade(self, assignment: dict[str, Any], submission: dict[str, Any], *, confirmed: bool = False) -> tuple[bool, dict[str, Any] | str]:
        """Push a reviewed grade to the external gradebook. Requires confirmed=True."""

    def _validate_push_guard(self, submission: dict[str, Any], confirmed: bool) -> str | None:
        if not confirmed:
            return "Manual teacher confirmation required (confirmed=true) before pushing grades."
        st = (submission.get("status") or "").lower()
        if st not in ("approved", "modified"):
            return f"Submission status is '{st}'; teacher must approve or modify the grade before pushing."
        return None


class _StandardRestGradebookAdapter(GradebookAdapter):
    """Shared safe implementation for REST/OAuth gradebook providers with dry-run & audit receipt."""

    def authenticate(self) -> tuple[bool, str]:
        token = (self.config.get("api_token") or "").strip()
        if not token:
            self.authenticated = False
            return False, f"{self.display_name} API token / OAuth credential not configured"
        self.authenticated = True
        return True, f"{self.display_name} credentials present"

    def sync_assignment(self, assignment: dict[str, Any]) -> dict[str, Any]:
        ok, msg = self.authenticate()
        return {
            "provider": self.provider_id,
            "display_name": self.display_name,
            "assignment_id": assignment["id"],
            "external_course_id": self.config.get("course_id") or "",
            "external_assignment_id": f"{self.provider_id}_{assignment['id']}",
            "mode": "live_ready" if ok else "dry_run",
            "message": msg,
            "synced_at": storage.utc_now(),
        }

    def push_grade(self, assignment: dict[str, Any], submission: dict[str, Any], *, confirmed: bool = False) -> tuple[bool, dict[str, Any] | str]:
        err = self._validate_push_guard(submission, confirmed)
        if err:
            return False, err
        ok_auth, auth_msg = self.authenticate()
        receipt = {
            "provider": self.provider_id,
            "display_name": self.display_name,
            "assignment_id": assignment["id"],
            "submission_id": submission["id"],
            "student_id": submission.get("student_id"),
            "score": submission.get("total_score"),
            "max_score": submission.get("max_score"),
            "recorded_locally": True,
            "external_api_sent": False,
            "mode": "recorded_ready" if ok_auth else "dry_run_confirmed",
            "message": (
                f"Marked ready for {self.display_name} — saved locally; enter grade in {self.display_name} to publish."
                if ok_auth
                else f"Marked ready locally ({auth_msg}); enter grade in {self.display_name}."
            ),
            "pushed_at": storage.utc_now(),
        }
        return True, receipt


class GoogleClassroomAdapter(_StandardRestGradebookAdapter):
    provider_id = "google_classroom"
    display_name = "Google Classroom"
    default_base_url = "https://classroom.googleapis.com/v1"


class CanvasAdapter(_StandardRestGradebookAdapter):
    provider_id = "canvas"
    display_name = "Canvas LMS"
    default_base_url = "https://canvas.instructure.com/api/v1"


class PowerSchoolAdapter(_StandardRestGradebookAdapter):
    provider_id = "powerschool"
    display_name = "PowerSchool"
    default_base_url = "https://powerschool.example/ws/v1"


class SkywardAdapter(_StandardRestGradebookAdapter):
    provider_id = "skyward"
    display_name = "Skyward"
    default_base_url = "https://skyward.example/api/v1"


ADAPTER_REGISTRY: dict[str, type[GradebookAdapter]] = {
    "google_classroom": GoogleClassroomAdapter,
    "canvas": CanvasAdapter,
    "powerschool": PowerSchoolAdapter,
    "skyward": SkywardAdapter,
}


def list_gradebook_providers(edu_root: str | None = None) -> list[dict[str, Any]]:
    saved = _load_gradebook_configs(edu_root)
    out = []
    for pid, cls in ADAPTER_REGISTRY.items():
        cfg = saved.get(pid) or {}
        out.append({
            "id": pid,
            "name": cls.display_name,
            "base_url": cfg.get("base_url") or cls.default_base_url,
            "course_id": cfg.get("course_id") or "",
            "token_set": bool((cfg.get("api_token") or "").strip()),
            "updated_at": cfg.get("updated_at"),
        })
    return out


def save_gradebook_config(
    provider_id: str,
    *,
    base_url: str | None = None,
    course_id: str | None = None,
    api_token: str | None = None,
    edu_root: str | None = None,
) -> tuple[bool, dict[str, Any] | str]:
    pid = (provider_id or "").strip().lower()
    if pid not in ADAPTER_REGISTRY:
        return False, f"Unknown gradebook provider '{provider_id}'"
    all_cfg = _load_gradebook_configs(edu_root)
    entry = dict(all_cfg.get(pid) or {})
    if base_url is not None:
        entry["base_url"] = str(base_url).strip()
    if course_id is not None:
        entry["course_id"] = str(course_id).strip()[:80]
    if api_token is not None:
        entry["api_token"] = str(api_token).strip()
    entry["updated_at"] = storage.utc_now()
    all_cfg[pid] = entry
    storage._write_json_atomic(_config_path(edu_root), all_cfg)
    return True, {
        "provider_id": pid,
        "base_url": entry.get("base_url") or ADAPTER_REGISTRY[pid].default_base_url,
        "course_id": entry.get("course_id") or "",
        "token_set": bool((entry.get("api_token") or "").strip()),
        "updated_at": entry["updated_at"],
    }


def get_adapter(provider_id: str, edu_root: str | None = None) -> GradebookAdapter | None:
    pid = (provider_id or "").strip().lower()
    cls = ADAPTER_REGISTRY.get(pid)
    if not cls:
        return None
    cfg = _load_gradebook_configs(edu_root).get(pid) or {}
    return cls(cfg)


def push_submission_grade(
    *,
    provider_id: str,
    assignment_id: str,
    submission_id: str,
    confirmed: bool = False,
    edu_root: str | None = None,
) -> tuple[bool, dict[str, Any] | str]:
    adapter = get_adapter(provider_id, edu_root=edu_root)
    if not adapter:
        return False, f"Unknown gradebook provider '{provider_id}'"
    asgn = storage.load_assignment(assignment_id, edu_root=edu_root)
    if not asgn:
        return False, "Assignment not found"
    sub = storage.load_submission(assignment_id, submission_id, edu_root=edu_root)
    if not sub:
        return False, "Submission not found"

    ok, receipt_or_err = adapter.push_grade(asgn, sub, confirmed=confirmed)
    if not ok:
        return False, receipt_or_err

    pushes = list(sub.get("gradebook_pushes") or [])
    pushes.append(receipt_or_err)
    sub["gradebook_pushes"] = pushes
    storage.save_submission_archive(
        assignment_id=assignment_id,
        submission_id=submission_id,
        grading_doc=sub,
        original_image_bytes=None,
        edu_root=edu_root,
    )
    return True, receipt_or_err
