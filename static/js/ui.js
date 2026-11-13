"use strict";

document.documentElement.classList.add("ui-ready");

const notificationsPanel = document.getElementById("notificationsPanel");
if (notificationsPanel) {
  const bell = document.getElementById("notificationsDropdown");
  for (const form of notificationsPanel.querySelectorAll(".notification-entry")) {
    const button = form.querySelector(".notification-item");
    let pending = false;
    button.addEventListener("mouseenter", async () => {
      if (pending || form.dataset.isRead === "true") return;
      pending = true;
      try {
        const response = await fetch(form.action, {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Accept": "application/json",
            "X-CSRFToken": form.querySelector('[name="csrfmiddlewaretoken"]').value
          }
        });
        if (!response.ok || response.redirected) return;
        const result = await response.json();
        if (result.is_read !== true) return;
        form.dataset.isRead = "true";
        button.classList.remove("notification-unread");
        button.querySelector(".notification-unread-dot")?.remove();
        button.querySelector(".notification-unread-label")?.remove();

        const count = Math.max(0, Number(notificationsPanel.dataset.unreadCount) - 1);
        notificationsPanel.dataset.unreadCount = String(count);
        const badge = notificationsPanel.querySelector(".notification-count");
        if (count > 0) {
          if (badge) badge.textContent = `Nieodczytane: ${count}`;
          bell.setAttribute("aria-label", `Powiadomienia, nieodczytane: ${count}`);
        } else {
          badge?.remove();
          bell.querySelector(".notification-dot")?.remove();
          bell.setAttribute("aria-label", "Powiadomienia");
        }
      } catch {
        // Keep the unread state on failure; another hover retries the request.
      } finally {
        pending = false;
      }
    });
  }
}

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

for (const list of document.querySelectorAll(".game-detail [data-list-limit]")) {
  const button = document.querySelector(`[data-list-toggle="${list.id}"]`);
  const limit = Number(list.dataset.listLimit);
  const items = Array.from(list.children);
  if (!button || items.length <= limit) continue;

  const count = button.dataset.listCount === "remaining" ? items.length - limit : items.length;
  const collapsedLabel = `${button.dataset.listLabel} (${count})`;

  const setExpanded = (expanded) => {
    for (const [index, item] of items.entries()) {
      item.hidden = !expanded && index >= limit;
    }
    button.setAttribute("aria-expanded", String(expanded));
    button.textContent = expanded ? "Zwiń listę" : collapsedLabel;
  };

  // Keep direct links to reviews reachable when their list starts collapsed.
  const revealTarget = () => {
    const target = items.find((item) => item.id && `#${item.id}` === window.location.hash);
    if (target?.hidden) {
      setExpanded(true);
      target.scrollIntoView({ block: "start" });
    }
  };

  setExpanded(false);
  button.hidden = false;
  button.addEventListener("click", () => {
    setExpanded(button.getAttribute("aria-expanded") !== "true");
  });
  window.addEventListener("hashchange", revealTarget);
  revealTarget();
}
