
from django.http import JsonResponse
from django.urls import reverse
from django.utils.dateparse import parse_datetime
from django.views import View, generic

from .models import Event, EventOccurrence


class EventCalendarView(generic.TemplateView):
    template_name = "events/calendar.html"


class EventCalendarFeedView(View):
    def get(self, request, *args, **kwargs):
        start = parse_datetime(request.GET.get("start", ""))
        end = parse_datetime(request.GET.get("end", ""))
        category = request.GET.get("category", "")

        if (
            start is None
            or end is None
            or start.tzinfo is None
            or end.tzinfo is None
            or start >= end
        ):
            return JsonResponse(
                {"error": "Nieprawidłowy zakres dat."},
                status=400,
            )
        
        if category not in ("", *Event.CategoryType.values):
            return JsonResponse(
                {"error": "Nieprawidłowa kategoria."},
                status=400,
            )
        
        occurrences = EventOccurrence.objects.filter(
            event__status=Event.StatusType.PUBLISHED,
            status=EventOccurrence.StatusType.SCHEDULED,
            starts_at__lt=end,
            ends_at__gt=start,
        ).select_related("event")

        if category:
            occurrences = occurrences.filter(
                event__category=category
            )
        
        events = [
        {
            "id": str(occurrence.pk),
            "title": occurrence.event.title,
            "start": occurrence.starts_at.isoformat(),
            "end": occurrence.ends_at.isoformat(),
            "url": reverse(
                "events:detail",
                kwargs={"slug": occurrence.event.slug},
            ) + f"#occurrence-{occurrence.pk}",
            "extendedProps": {
                "category": occurrence.event.category,
                "description": occurrence.event.description,
                "mode": occurrence.get_mode_display(),
                "location": occurrence.location,
            },
        }
        for occurrence in occurrences
    ]

        return JsonResponse(events, safe=False)
