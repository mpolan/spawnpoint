
document.addEventListener("DOMContentLoaded", function () {
    const calendarEl = document.getElementById("calendar");

    const calendar = new FullCalendar.Calendar(calendarEl, {
        timezone: 'Europe/Warsaw',
        locale: 'pl',
        initialView: "dayGridMonth",

        headerToolbar: {
            left: "prev,next today",
            center: "title",
            right: "dayGridMonth,timeGridWeek,listWeek"
        },
        events: calendarEl.dataset.feedUrl,

        // dateClick: function(info) {
        //     console.log("Kliknięta data:", info.dateStr);
        //     console.log("Aktualny widok:", info.view.type);
        //     console.log("Wszystkie dane:", info);
        // },
    });

    calendar.render();
});
