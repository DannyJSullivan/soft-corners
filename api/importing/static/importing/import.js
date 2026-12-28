// Small helps for the import pages. Without them, copy the prompt yourself, and pick the choice you type in.

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  const box = document.getElementById(button.dataset.copy);
  box.select();
  try {
    await navigator.clipboard.writeText(box.value);
    button.textContent = "Copied";
  } catch {
    button.textContent = "Press Ctrl+C or ⌘C to copy";
  }
});

// Typing in a box picks the choice it belongs to.
document.addEventListener("input", (event) => {
  if (event.target.type !== "text") return;
  const choice = event.target.closest(".choice")?.querySelector('input[type="radio"]');
  if (choice) choice.checked = true;
});

// A problem links to its line in the sheet.
function showLine(number) {
  const box = document.getElementById("sheet");
  const lines = box.value.split("\n");
  if (!(number >= 1 && number <= lines.length)) return;
  const start = lines.slice(0, number - 1).reduce((length, line) => length + line.length + 1, 0);
  box.focus();
  box.setSelectionRange(start, start + lines[number - 1].length);
  const height = parseFloat(getComputedStyle(box).lineHeight);
  box.scrollTop = Math.max(0, (number - 6) * height);
}

if (document.getElementById("sheet")) {
  showLine(Number(new URLSearchParams(location.search).get("line")));
  document.addEventListener("click", (event) => {
    const link = event.target.closest("[data-line]");
    if (!link) return;
    event.preventDefault();
    showLine(Number(link.dataset.line));
  });
}
