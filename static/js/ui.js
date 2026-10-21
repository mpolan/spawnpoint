"use strict";

document.documentElement.classList.add("ui-ready");

for (const selector of [".nav-toggle", ".filter-toggle"]) {
  const button = document.querySelector(selector);
  const panel = button && document.getElementById(button.getAttribute("aria-controls"));
  if (!panel) continue;
  button.hidden = false;
  button.setAttribute("aria-expanded", String(panel.classList.contains("is-open")));
  button.addEventListener("click", () => {
    const expanded = panel.classList.toggle("is-open");
    button.setAttribute("aria-expanded", String(expanded));
  });
  panel.addEventListener("keydown", (event) => {
    const breakpoint = selector === ".nav-toggle" ? "991.98px" : "575.98px";
    if (event.key === "Escape" && window.matchMedia(`(max-width: ${breakpoint})`).matches) {
      panel.classList.remove("is-open");
      button.setAttribute("aria-expanded", "false");
      button.focus();
    }
  });
}

const descriptionButton = document.querySelector(".description-toggle");
if (descriptionButton) {
  const description = document.getElementById(descriptionButton.getAttribute("aria-controls"));
  descriptionButton.hidden = false;
  description.classList.add("is-collapsed");
  descriptionButton.addEventListener("click", () => {
    const collapsed = description.classList.toggle("is-collapsed");
    descriptionButton.setAttribute("aria-expanded", String(!collapsed));
    descriptionButton.textContent = collapsed ? "Pokaż więcej" : "Pokaż mniej";
  });
}
