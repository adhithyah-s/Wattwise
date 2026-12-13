// Loaded only by the separate local companion pages.
const form = document.querySelector("#question");
if (form) {
  form.hidden = false;
  const answer = document.querySelector("#answer");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = form.elements.question.value;
    const button = form.querySelector("button");
    button.disabled = true;
    answer.textContent = "Checking this snapshot…";
    try {
      const session = await fetch("/api/auth/session");
      if (!session.ok) throw new Error("Sign in again to view the report.");
      const { csrf } = await session.json();
      const reply = await fetch("/api/impact/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ snapshot: form.dataset.snapshot, question }),
      });
      if (!reply.ok) throw new Error("Refresh this report to use a current snapshot.");
      const data = await reply.json();
      answer.textContent = data.origin + " · " + data.start + " to " + data.end + " · " + data.answer;
    } catch (error) {
      answer.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
}
const selected = document.querySelector("#selected");
if (selected) {
  // A day change intentionally focuses its details. Restore each view on mode changes.
  const params = new URLSearchParams(location.search);
  const key = "ww-calendar-" + (params.get("view") || "month");
  try {
    if (location.hash === "#resume" && sessionStorage.getItem(key)) {
      scrollTo(0, Number(sessionStorage.getItem(key)));
    }
    addEventListener("pagehide", () => sessionStorage.setItem(key, String(scrollY)));
  } catch {
    // Storage may be disabled. Calendar navigation still works without it.
  }
}
