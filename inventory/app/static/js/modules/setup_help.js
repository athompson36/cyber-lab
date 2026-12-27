/** Setup Help AI chat and detected health-problems banner. */
import { escapeHtml } from "./utils.js";

export function initSetupHelp() {
  (function setupHelpChat() {
    const messagesEl = document.getElementById("setup-help-messages");
    const inputEl = document.getElementById("setup-help-message");
    const btnSend = document.getElementById("btn-setup-help-send");
    const problemsBanner = document.getElementById("setup-help-problems-banner");
    const problemsText = document.getElementById("setup-help-problems-text");
    const btnAskFixes = document.getElementById("setup-help-ask-fixes");
    const panelSetupHelp = document.getElementById("panel-setup-help");
    if (!messagesEl || !inputEl || !btnSend) return;
    let setupHelpHistory = [];

    function renderSetupHelpMessages(msgs) {
      const list = msgs || [];
      messagesEl.innerHTML = list
        .map((m) => '<div class="project-msg project-msg-' + escapeHtml(m.role || "user") + '">' + escapeHtml(m.content || "").slice(0, 4000) + "</div>")
        .join("");
      messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    function updateProblemsBanner(problems, suggestions) {
      if (!problemsBanner || !problemsText) return;
      if (!problems || !problems.length) {
        problemsBanner.hidden = true;
        return;
      }
      problemsText.textContent = problems.join(". ");
      if (suggestions && suggestions.length) problemsText.textContent += " Ask the AI for step-by-step fixes.";
      problemsBanner.hidden = false;
    }

    function fetchDebugContextAndShowProblems() {
      fetch("/api/debug/context")
        .then((r) => r.json())
        .then((data) => {
          if (data.health_problems && data.health_problems.length) {
            updateProblemsBanner(data.health_problems, data.health_suggestions);
          } else {
            if (problemsBanner) problemsBanner.hidden = true;
          }
        })
        .catch(() => {});
    }

    function sendSetupHelp() {
      const msg = (inputEl.value || "").trim();
      if (!msg) return;
      inputEl.value = "";
      setupHelpHistory.push({ role: "user", content: msg });
      renderSetupHelpMessages(setupHelpHistory);
      setupHelpHistory.push({ role: "assistant", content: "…" });
      renderSetupHelpMessages(setupHelpHistory);

      fetch("/api/setup/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg, history: setupHelpHistory.slice(0, -1) }),
      })
        .then((r) => {
          if (!r.ok) return r.json().then((j) => { throw new Error(j.error || r.statusText); });
          return r.json();
        })
        .then((data) => {
          setupHelpHistory[setupHelpHistory.length - 1].content = data.reply || "(No reply)";
          renderSetupHelpMessages(setupHelpHistory);
          if (data.problems && data.problems.length) {
            updateProblemsBanner(data.problems, data.suggestions);
          }
        })
        .catch((err) => {
          setupHelpHistory[setupHelpHistory.length - 1].content = "Error: " + err.message;
          renderSetupHelpMessages(setupHelpHistory);
        });
    }

    btnSend.addEventListener("click", sendSetupHelp);
    inputEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendSetupHelp();
      }
    });

    btnAskFixes?.addEventListener("click", () => {
      fetch("/api/debug/context")
        .then((r) => r.json())
        .then((data) => {
          const problems = data.health_problems || [];
          if (problems.length && inputEl) {
            inputEl.value = "I see these issues: " + problems.join("; ") + ". What should I do?";
            inputEl.focus();
          }
        })
        .catch(() => {});
    });

    const setupHelpPanelObserver = new MutationObserver((mutations) => {
      mutations.forEach((m) => {
        if (m.attributeName === "hidden" && panelSetupHelp && !panelSetupHelp.hidden) fetchDebugContextAndShowProblems();
      });
    });
    if (panelSetupHelp) setupHelpPanelObserver.observe(panelSetupHelp, { attributes: true });
  })();
}
