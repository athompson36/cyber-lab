/** Shared DOM escaping, safe URL validation, voice input, status badges, and SSE stream helpers. */

export function escapeHtml(s) {
  if (s == null) return "";
  const div = document.createElement("div");
  div.textContent = s;
  return div.innerHTML;
}

export function safeUrl(u) {
  if (!u || typeof u !== "string") return "";
  const trimmed = u.trim();
  if (/^https?:\/\//i.test(trimmed) || trimmed.startsWith("/")) return trimmed;
  return "";
}

export function setStatusBadge(el, status, text) {
  if (!el) return;
  el.textContent = text || "—";
  el.className = "settings-status-badge " + (status === "ok" ? "status-ok" : status === "fail" ? "status-fail" : "status-pending");
}

export function setupVoiceInput(inputEl, btnEl) {
  if (!inputEl || !btnEl) return;
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    btnEl.title = "Voice not supported in this browser";
    btnEl.disabled = true;
    return;
  }
  let listening = false;
  let recognition = null;
  btnEl.addEventListener("click", () => {
    if (listening && recognition) {
      recognition.stop();
      return;
    }
    recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = "en-US";
    recognition.onresult = (e) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) {
          const transcript = e.results[i][0].transcript;
          inputEl.value = (inputEl.value + " " + transcript).trim();
        }
      }
    };
    recognition.onend = () => {
      listening = false;
      btnEl.classList.remove("voice-active");
    };
    recognition.onerror = () => {
      listening = false;
      btnEl.classList.remove("voice-active");
    };
    recognition.start();
    listening = true;
    btnEl.classList.add("voice-active");
  });
}

export async function consumeSseStream(response, onEvent) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (value) {
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n");
      buffer = parts.pop() || "";
      for (const line of parts) {
        if (line.startsWith("data: ")) {
          try {
            onEvent(JSON.parse(line.slice(6)));
          } catch {
            /* skip malformed event */
          }
        }
      }
    }
    if (done) break;
  }
  if (buffer.startsWith("data: ")) {
    try {
      onEvent(JSON.parse(buffer.slice(6)));
    } catch {
      /* skip malformed trailing event */
    }
  }
}
