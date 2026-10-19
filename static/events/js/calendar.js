
document.addEventListener("DOMContentLoaded", function () {
    const calendarEl = document.getElementById("calendar");
    const categorySelect = document.getElementById("calendar-category");

    const categoryColors = {
        RE: "#2563eb",
        SP: "#9333ea"
    };

    const calendar = new FullCalendar.Calendar(calendarEl, {
        timeZone: 'Europe/Warsaw',
        locale: 'pl',
        initialView: "dayGridMonth",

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
                color: categoryColors[category] || "#6b7280",
                contrastColor: "#ffffff"
            };
        },


        eventMouseEnter: function(info) {
            // TODO: Display more info about event
            // console.log("Kategoria:", info.event.extendedProps.category);
            // console.log("Kolor:", info.event.color);
        },
        eventMouseLeave: function(info){
           // TODO: Display more info about event
        }
    });

    calendar.render();

    categorySelect.addEventListener("change", function () {
        calendar.refetchEvents();
    });

});
