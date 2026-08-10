// Practice Lab local app - the only JavaScript: clipboard copy buttons and
// a drag-over affordance for the attachments input. No frameworks.
document.addEventListener("click", async (ev) => {
  const btn = ev.target.closest("[data-copy]");
  if (!btn) return;
  try {
    await navigator.clipboard.writeText(btn.getAttribute("data-copy"));
    const original = btn.textContent;
    btn.textContent = "Copied";
    setTimeout(() => (btn.textContent = original), 1200);
  } catch {
    // clipboard may be unavailable; select-able text is still shown nearby
    btn.textContent = "Copy failed - select the text manually";
  }
});

const fileInput = document.getElementById("attachments");
if (fileInput) {
  const label = fileInput.closest("label");
  ["dragover", "dragenter"].forEach((t) =>
    label.addEventListener(t, (e) => { e.preventDefault(); label.style.outline = "2px dashed #64748b"; }));
  ["dragleave", "drop"].forEach((t) =>
    label.addEventListener(t, (e) => { label.style.outline = ""; }));
  label.addEventListener("drop", (e) => {
    e.preventDefault();
    fileInput.files = e.dataTransfer.files;
  });
}
