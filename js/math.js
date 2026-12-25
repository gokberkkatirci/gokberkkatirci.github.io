function renderPageMath() {
  if (typeof window.renderMathInElement !== "function") {
    return;
  }

  window.renderMathInElement(document.body, {
    delimiters: [
      { left: "$$", right: "$$", display: true },
      { left: "\\(", right: "\\)", display: false },
    ],
    throwOnError: false,
  });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", renderPageMath, { once: true });
} else {
  renderPageMath();
}
