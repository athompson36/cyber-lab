/** EDU Teacher Module UI: assignments, document capture/pre-grading, teacher review, analytics & gradebook push. */
import { escapeHtml } from "./utils.js";

export function initEdu() {
  const asgnSel = document.getElementById("edu-assignment-select");
  const titleInput = document.getElementById("edu-asgn-title");
  const subjectInput = document.getElementById("edu-asgn-subject");
  const rubricInput = document.getElementById("edu-asgn-rubric");
  const createBtn = document.getElementById("edu-btn-create-asgn");
  const statusEl = document.getElementById("edu-status");

  const studentIdInput = document.getElementById("edu-student-id");
  const studentNameInput = document.getElementById("edu-student-name");
  const textInput = document.getElementById("edu-submission-text");
  const fileInput = document.getElementById("edu-submission-file");
  const submitBtn = document.getElementById("edu-btn-submit");

  const subsContainer = document.getElementById("edu-submissions-list");
  const analyticsEl = document.getElementById("edu-analytics-output");
  const exportCsvLink = document.getElementById("edu-export-csv");
  const exportJsonLink = document.getElementById("edu-export-json");
  const exportPdfLink = document.getElementById("edu-export-pdf");
  const gradebookSel = document.getElementById("edu-gradebook-provider");

  function setStatus(msg) {
    if (statusEl) statusEl.textContent = msg || "";
  }

  function updateExportLinks(aid) {
    const base = aid ? "/api/edu/assignments/" + encodeURIComponent(aid) + "/export?format=" : "";
    if (exportCsvLink) exportCsvLink.href = aid ? base + "csv" : "#";
    if (exportJsonLink) exportJsonLink.href = aid ? base + "json" : "#";
    if (exportPdfLink) exportPdfLink.href = aid ? base + "pdf" : "#";
  }

  function loadAssignments(selectId) {
    if (!asgnSel) return;
    fetch("/api/edu/assignments")
      .then((r) => r.json())
      .then((data) => {
        const list = data.assignments || [];
        const prev = selectId || asgnSel.value;
        asgnSel.innerHTML =
          '<option value="">— Select assignment —</option>' +
          list
            .map(
              (a) =>
                '<option value="' +
                escapeHtml(a.id) +
                '">' +
                escapeHtml(a.title) +
                " (" +
                (a.submission_count || 0) +
                " subs, " +
                (a.pending_review_count || 0) +
                " pending)</option>"
            )
            .join("");
        if (prev && list.some((a) => a.id === prev)) {
          asgnSel.value = prev;
        }
        if (asgnSel.value) loadAssignmentData(asgnSel.value);
        else updateExportLinks("");
      })
      .catch(() => {});
  }

  function loadAssignmentData(aid) {
    updateExportLinks(aid);
    if (!aid) {
      if (subsContainer) subsContainer.innerHTML = "";
      if (analyticsEl) analyticsEl.textContent = "";
      return;
    }
    Promise.all([
      fetch("/api/edu/assignments/" + encodeURIComponent(aid) + "/submissions").then((r) => r.json()),
      fetch("/api/edu/assignments/" + encodeURIComponent(aid) + "/analytics").then((r) => r.json()),
    ])
      .then(([subsRes, anRes]) => {
        renderSubmissions(aid, subsRes.submissions || []);
        const an = anRes.analytics;
        if (analyticsEl && an) {
          const missed = (an.most_missed_questions || [])
            .slice(0, 5)
            .map((q) => q.question_id + " (" + q.topic + "): " + q.miss_rate_pct + "% missed")
            .join(" | ");
          analyticsEl.textContent =
            "Class Avg: " + an.class_average_pct + "% | Median: " + an.class_median_pct +
            "% | Legibility: " + an.avg_legibility +
            " | Status: " + JSON.stringify(an.status_breakdown) +
            (missed ? "\nMost missed: " + missed : "");
        }
      })
      .catch(() => {});
  }

  function renderSubmissions(aid, subs) {
    if (!subsContainer) return;
    if (!subs.length) {
      subsContainer.innerHTML = '<p style="color:var(--text-muted);font-size:0.85rem;">No submissions yet.</p>';
      return;
    }
    subsContainer.innerHTML = subs
      .map((s) => {
        const subId = escapeHtml(s.id);
        const overlayUrl =
          "/api/edu/assignments/" + encodeURIComponent(aid) + "/submissions/" + encodeURIComponent(s.id) + "/files/graded_overlay.png";
        return (
          '<div style="border:1px solid var(--border);border-radius:6px;padding:0.6rem;margin-bottom:0.5rem;font-size:0.85rem;">' +
          "<strong>" + escapeHtml(s.student_name || s.student_id) + "</strong> " +
          "<code>" + escapeHtml(s.status) + "</code> · " +
          "<strong>" + escapeHtml(String(s.total_score)) + "/" + escapeHtml(String(s.max_score)) + " (" + escapeHtml(String(s.percentage)) + "%)</strong> · " +
          '<a href="' + escapeHtml(overlayUrl) + '" target="_blank" rel="noopener">Overlay PNG</a>' +
          '<div style="display:flex;flex-wrap:wrap;gap:0.4rem;margin-top:0.4rem;">' +
          '<button type="button" class="btn-refresh edu-review-btn" data-sub="' + subId + '" data-status="approved">Approve</button>' +
          '<button type="button" class="btn-refresh edu-review-btn" data-sub="' + subId + '" data-status="rejected">Reject</button>' +
          '<button type="button" class="btn-refresh edu-push-btn" data-sub="' + subId + '">Confirm &amp; Push Grade</button>' +
          "</div></div>"
        );
      })
      .join("");

    subsContainer.querySelectorAll(".edu-review-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sid = btn.getAttribute("data-sub");
        const st = btn.getAttribute("data-status");
        fetch("/api/edu/assignments/" + encodeURIComponent(aid) + "/submissions/" + encodeURIComponent(sid) + "/review", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status: st }),
        })
          .then((r) => r.json())
          .then((data) => {
            setStatus(data.success ? "Submission " + sid + " marked " + st + "." : "Error: " + (data.error || "failed"));
            loadAssignments(aid);
          })
          .catch((err) => setStatus("Error: " + err.message));
      });
    });

    subsContainer.querySelectorAll(".edu-push-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sid = btn.getAttribute("data-sub");
        const provider = gradebookSel ? gradebookSel.value : "google_classroom";
        if (!window.confirm("Confirm pushing reviewed grade for " + sid + " to " + provider + "?")) return;
        fetch("/api/edu/gradebooks/" + encodeURIComponent(provider) + "/push", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ assignment_id: aid, submission_id: sid, confirmed: true }),
        })
          .then((r) => r.json())
          .then((data) => {
            setStatus(data.success ? "Grade pushed (" + (data.receipt?.mode || "ok") + ")." : "Push blocked: " + (data.error || "failed"));
          })
          .catch((err) => setStatus("Error: " + err.message));
      });
    });
  }

  createBtn?.addEventListener("click", () => {
    const title = (titleInput?.value || "").trim();
    if (!title) { setStatus("Enter an assignment title."); return; }
    let rubric = [];
    const rawRubric = (rubricInput?.value || "").trim();
    if (rawRubric) {
      try {
        rubric = JSON.parse(rawRubric);
      } catch (_) {
        rubric = rawRubric.split("\n").filter(Boolean).map((line, idx) => {
          const [prompt, answer] = line.split("=");
          return { question_id: "Q" + (idx + 1), prompt: (prompt || "").trim(), expected_answer: (answer || "").trim(), max_points: 10 };
        });
      }
    }
    fetch("/api/edu/assignments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, subject: (subjectInput?.value || "").trim(), rubric }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (data.success && data.assignment) {
          setStatus("Created assignment: " + data.assignment.title);
          if (titleInput) titleInput.value = "";
          loadAssignments(data.assignment.id);
        } else {
          setStatus("Error: " + (data.error || "failed"));
        }
      })
      .catch((err) => setStatus("Error: " + err.message));
  });

  submitBtn?.addEventListener("click", () => {
    const aid = asgnSel?.value;
    const studentId = (studentIdInput?.value || "").trim();
    if (!aid || !studentId) { setStatus("Select an assignment and enter student ID."); return; }
    const fd = new FormData();
    fd.append("student_id", studentId);
    fd.append("student_name", (studentNameInput?.value || studentId).trim());
    fd.append("manual_text", (textInput?.value || "").trim());
    if (fileInput && fileInput.files && fileInput.files[0]) {
      fd.append("file", fileInput.files[0]);
    }
    setStatus("Capturing, OCR & pre-grading…");
    fetch("/api/edu/assignments/" + encodeURIComponent(aid) + "/submissions", { method: "POST", body: fd })
      .then((r) => r.json())
      .then((data) => {
        if (data.success) {
          setStatus("Archived & pre-graded (pending teacher review).");
          if (textInput) textInput.value = "";
          loadAssignments(aid);
        } else {
          setStatus("Error: " + (data.error || "failed"));
        }
      })
      .catch((err) => setStatus("Error: " + err.message));
  });

  asgnSel?.addEventListener("change", () => loadAssignmentData(asgnSel.value));

  return { onEduTabActive: () => loadAssignments() };
}
