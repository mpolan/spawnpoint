
document.addEventListener("DOMContentLoaded", function () {
    const calendarEl = document.getElementById("calendar");
    const categorySelect = document.getElementById("calendar-category");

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

            extraParams: function() {
                return {
                    category: categorySelect.value
                };
            }
        },

        eventMouseEnter: function(info) {
            // TODO: Display more info about event
            console.log('Event: ' + info.event.title);
            console.log('Coordinates: ' + info.jsEvent.pageX + ',' + info.jsEvent.pageY);
            console.log('View: ' + info.view.type);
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
