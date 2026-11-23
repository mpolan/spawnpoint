from django.contrib import admin
from .models import Event, EventOccurrence, EventRegistration, EventCoOrganizer, EventAvailabilityWatch
from .services import notify_event_followers


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    readonly_fields = ("followers_notification_processed_at",)

    def save_model(self, request, obj, form, change):
        if change:
            previous = Event.objects.select_for_update().get(pk=obj.pk)
            obj.followers_notification_processed_at = previous.followers_notification_processed_at
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Gry M2M muszą już być zapisane przed wyborem obserwujących.
        notify_event_followers(form.instance, actor=request.user)


@admin.register(EventOccurrence)
class EventOccurrenceAdmin(admin.ModelAdmin):
    def save_model(self, request, obj, form, change):
        event = Event.objects.select_for_update().get(pk=obj.event_id)
        super().save_model(request, obj, form, change)
        notify_event_followers(event, actor=request.user)


admin.site.register(EventRegistration)
admin.site.register(EventCoOrganizer)
admin.site.register(EventAvailabilityWatch)
