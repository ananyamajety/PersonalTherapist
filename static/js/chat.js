(function () {
  const chatLog = document.getElementById("chat-log");
  const chatForm = document.getElementById("chat-form");
  const chatInput = document.getElementById("chat-input");
  const chatCard = document.getElementById("chat-card");
  const resultCard = document.getElementById("result-card");
  const progressTrack = document.getElementById("progress-track");

  let sessionId = null;
  let currentQuestion = null;

  function addBubble(text, speaker) {
    const el = document.createElement("div");
    el.className = `bubble bubble-${speaker}`;
    el.textContent = text;
    chatLog.appendChild(el);
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  function setProgress(questionNumber) {
    const dots = progressTrack.querySelectorAll(".progress-dot");
    dots.forEach((dot, i) => {
      dot.classList.remove("current", "done");
      if (i < questionNumber - 1) dot.classList.add("done");
      else if (i === questionNumber - 1) dot.classList.add("current");
    });
  }

  function answerUrl(id) {
    return window.SESSION_ANSWER_URL_TEMPLATE.replace("SESSION_ID_PLACEHOLDER", id);
  }

  async function startSession() {
    const resp = await fetch(window.SESSION_START_URL, { method: "POST" });
    const data = await resp.json();
    sessionId = data.session_id;
    currentQuestion = data.question;
    setProgress(data.question_number);
    addBubble(data.question, "ai");
  }

  async function submitAnswer(answer) {
    addBubble(answer, "user");
    chatInput.value = "";
    chatInput.disabled = true;

    const typing = document.createElement("div");
    typing.className = "bubble bubble-ai";
    typing.textContent = "…";
    chatLog.appendChild(typing);
    chatLog.scrollTop = chatLog.scrollHeight;

    const resp = await fetch(answerUrl(sessionId), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: currentQuestion, answer }),
    });
    const data = await resp.json();
    typing.remove();
    chatInput.disabled = false;

    if (data.error) {
      addBubble(data.error, "ai");
      return;
    }

    if (data.complete) {
      finishSession(data.verdict, data.message);
      return;
    }

    currentQuestion = data.question;
    setProgress(data.question_number);
    addBubble(data.question, "ai");
    chatInput.focus();
  }

  function finishSession(verdict, message) {
    chatCard.classList.add("hidden");
    progressTrack.classList.add("hidden");
    document.getElementById("result-verdict").textContent = verdict;
    document.getElementById("result-message").textContent = message;
    resultCard.classList.remove("hidden");
  }

  chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const value = chatInput.value.trim();
    if (!value) return;
    submitAnswer(value);
  });

  chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      chatForm.requestSubmit();
    }
  });

  startSession();
})();
