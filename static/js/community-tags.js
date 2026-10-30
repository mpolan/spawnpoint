"use strict";

for (const panel of document.querySelectorAll("[data-tag-filter]")) {
  const search = panel.querySelector("[data-tag-search]");
  const options = Array.from(panel.querySelectorAll("[data-tag-option]"));
  const count = panel.querySelector("[data-tag-count]");
  const empty = panel.querySelector("[data-tag-empty]");
  const normalize = (value) => value.toLocaleLowerCase("pl").normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "").replace(/ł/g, "l").trim();
  const entries = options.map((option) => ({
    option,
    name: normalize(option.textContent),
    input: option.querySelector("input"),
  }));

  const updateCount = () => {
    const selected = entries.filter(({ input }) => input.checked).length;
    count.textContent = `Wybrano: ${selected}`;
    count.hidden = selected === 0;
  };

  if (entries.length) {
    panel.querySelector("[data-tag-search-wrapper]").hidden = false;
  }
  search.addEventListener("input", () => {
    const query = normalize(search.value);
    let visible = 0;
    for (const { option, name } of entries) {
      option.hidden = !name.includes(query);
      if (!option.hidden) visible += 1;
    }
    empty.hidden = visible > 0;
  });
  search.addEventListener("keydown", (event) => {
    if (event.key === "Enter") event.preventDefault();
  });
  panel.addEventListener("change", updateCount);
  window.addEventListener("pageshow", updateCount);
  updateCount();
}
