
document.addEventListener("DOMContentLoaded", function () {
    const calendarEl = document.getElementById("calendar");
    const categorySelect = document.getElementById("calendar-category");
    if (!calendarEl || !categorySelect) return;

    const tooltip = document.createElement("div");
    tooltip.id = "calendar-event-tooltip";
    tooltip.className = "calendar-event-tooltip";
    tooltip.setAttribute("role", "tooltip");
    tooltip.hidden = true;
    document.body.appendChild(tooltip);

    let activeElement = null;
    let closeTimer;
    const eventListeners = new WeakMap();

    function hideTooltip() {
        clearTimeout(closeTimer);
        if (activeElement) {
            const ids = (activeElement.getAttribute("aria-describedby") || "")
                .split(/\s+/).filter(id => id && id !== tooltip.id);
            if (ids.length) activeElement.setAttribute("aria-describedby", ids.join(" "));
            else activeElement.removeAttribute("aria-describedby");
        }
        activeElement = null;
        tooltip.hidden = true;
    }

    function scheduleHide() {
        clearTimeout(closeTimer);
        closeTimer = setTimeout(hideTooltip, 180);
    }

    function addText(parent, tag, className, value) {
        const element = document.createElement(tag);
        element.className = className;
        element.textContent = value;
        parent.appendChild(element);
        return element;
    }

    function showTooltip(info) {
        hideTooltip();
        const event = info.event;
        const props = event.extendedProps;
        tooltip.replaceChildren();
        addText(tooltip, "div", "calendar-event-tooltip__category",
            { RE: "Wydarzenie regularne", SP: "Wydarzenie specjalne" }[props.category] || "Wydarzenie");
        addText(tooltip, "div", "calendar-event-tooltip__title", event.title);
        const details = addText(tooltip, "dl", "calendar-event-tooltip__details", "");
        function addDetail(label, value) {
            if (!value) return;
            addText(details, "dt", "", label);
            addText(details, "dd", "", value);
        }
        addDetail("Termin", event.formatRange({
            year: "numeric", month: "short", day: "numeric",
            ...(event.allDay ? {} : { hour: "2-digit", minute: "2-digit", hour12: false })
        }));
        addDetail("Tryb", props.mode);
        addDetail("Miejsce", props.location);
        if (props.description) {
            addText(tooltip, "p", "calendar-event-tooltip__description", props.description);
        }

        activeElement = info.el;
        const ids = new Set((activeElement.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean));
        ids.add(tooltip.id);
        activeElement.setAttribute("aria-describedby", [...ids].join(" "));
        tooltip.hidden = false;

        const anchor = info.el.getBoundingClientRect();
        const box = tooltip.getBoundingClientRect();
        const gap = 12;
        let left = anchor.right + gap;
        if (left + box.width > window.innerWidth - gap) left = anchor.left - box.width - gap;
        tooltip.style.left = `${Math.max(gap, Math.min(left, window.innerWidth - box.width - gap))}px`;
        tooltip.style.top = `${Math.max(gap, Math.min(anchor.top, window.innerHeight - box.height - gap))}px`;
    }

    tooltip.addEventListener("mouseenter", () => clearTimeout(closeTimer));
    tooltip.addEventListener("mouseleave", scheduleHide);
    document.addEventListener("keydown", event => {
        if (event.key === "Escape") hideTooltip();
    });
    document.addEventListener("scroll", event => {
        if (!tooltip.contains(event.target)) hideTooltip();
    }, true);
    window.addEventListener("resize", hideTooltip);

    const categoryColors = {
        RE: "#78d16b",
        SP: "#b8c981"
    };

    const calendar = new FullCalendar.Calendar(calendarEl, {
        timeZone: 'Europe/Warsaw',
        locale: 'pl',
        initialView: "dayGridMonth",
        toolbarClass: "calendar-toolbar",
        toolbarSectionClass: "calendar-toolbar__section",
        toolbarTitleClass: "calendar-toolbar__title",
        buttonGroupClass: "calendar-toolbar__group",
        buttonClass: "calendar-toolbar__button",

        headerToolbar: {
            left: "prev,next today",
            center: "title",
            right: "dayGridMonth,timeGridWeek,listWeek"
        },
        events: {
            url: calendarEl.dataset.feedUrl,
            display: "block",
            extraParams: function() {
                return {
                    category: categorySelect.value
                };
            }
        },

        eventDataTransform: function(eventData) {
            const category = eventData.extendedProps.category;

            return {
                ...eventData,
                color: categoryColors[category] || "#adb7aa",
                contrastColor: "#142012"
            };
        },


        eventMouseEnter: function(info) {
            showTooltip(info);
        },
        eventMouseLeave: scheduleHide,
        eventDidMount: function(info) {
            const onFocus = () => showTooltip(info);
            info.el.addEventListener("focusin", onFocus);
            info.el.addEventListener("focusout", scheduleHide);
            eventListeners.set(info.el, onFocus);
        },
        eventWillUnmount: function(info) {
            if (activeElement === info.el) hideTooltip();
            info.el.removeEventListener("focusin", eventListeners.get(info.el));
            info.el.removeEventListener("focusout", scheduleHide);
            eventListeners.delete(info.el);
        },
        datesSet: hideTooltip,
        eventClick: hideTooltip
    });

    calendar.render();

    categorySelect.addEventListener("change", function () {
        hideTooltip();
        calendar.refetchEvents();
    });

});
