(function () {
  /* ---------------- Breathing exercise ---------------- */
  const orb = document.getElementById("breathing-orb");
  const cue = document.getElementById("breathing-cue");
  const toggleBtn = document.getElementById("breathing-toggle");

  let breathing = false;
  let breathTimer = null;

  const CYCLE = [
    { phase: "inhale", label: "Breathe in…", duration: 4000 },
    { phase: "hold", label: "Hold…", duration: 4000 },
    { phase: "exhale", label: "Breathe out…", duration: 4000 },
  ];

  function runCycle(step) {
    if (!breathing) return;
    const current = CYCLE[step % CYCLE.length];
    cue.textContent = current.label;

    if (current.phase === "inhale") orb.classList.add("inhale");
    if (current.phase === "exhale") orb.classList.remove("inhale");

    breathTimer = setTimeout(() => runCycle(step + 1), current.duration);
  }

  toggleBtn.addEventListener("click", () => {
    breathing = !breathing;
    if (breathing) {
      toggleBtn.textContent = "Pause";
      runCycle(0);
    } else {
      toggleBtn.textContent = "Begin breathing";
      clearTimeout(breathTimer);
      orb.classList.remove("inhale");
      cue.textContent = "Ready when you are";
    }
  });

  /* ---------------- Bubble pop ---------------- */
  const stage = document.getElementById("bubble-stage");
  const COLORS = [
    "rgba(143,169,152,0.85)",  // sage
    "rgba(226,154,107,0.85)",  // peach
    "rgba(107,91,115,0.75)",   // plum
    "rgba(169,196,177,0.85)",  // light sage
  ];

  function spawnBubble() {
    if (!stage.isConnected) return;

    const bubble = document.createElement("button");
    bubble.className = "floating-bubble";
    bubble.setAttribute("aria-label", "Pop bubble");

    const size = 24 + Math.random() * 40;
    const left = Math.random() * (stage.clientWidth - size);
    const duration = 6 + Math.random() * 4;
    const color = COLORS[Math.floor(Math.random() * COLORS.length)];

    bubble.style.width = `${size}px`;
    bubble.style.height = `${size}px`;
    bubble.style.left = `${left}px`;
    bubble.style.background = color;
    bubble.style.animationDuration = `${duration}s`;

    bubble.addEventListener("click", () => {
      bubble.style.transition = "transform 0.15s ease, opacity 0.15s ease";
      bubble.style.transform = "scale(1.6)";
      bubble.style.opacity = "0";
      setTimeout(() => bubble.remove(), 150);
    });

    bubble.addEventListener("animationend", () => bubble.remove());
    stage.appendChild(bubble);
  }

  setInterval(spawnBubble, 900);
  for (let i = 0; i < 3; i++) setTimeout(spawnBubble, i * 300);
})();
