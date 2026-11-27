from django.contrib import admin
from django.db import transaction
from .models import Event, EventOccurrence, EventRegistration, EventCoOrganizer, EventAvailabilityWatch
from .services import notify_event_followers, notify_available_slots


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
    @transaction.atomic
    def save_model(self, request, obj, form, change):
        event_ids = {obj.event_id}
        if change:
            event_ids.add(EventOccurrence.objects.values_list("event_id", flat=True).get(pk=obj.pk))
        # Przy przeniesieniu terminu blokujemy oba wydarzenia przed terminem.
        list(Event.objects.select_for_update().filter(pk__in=event_ids).order_by("pk"))
        previous = None
        was_full = False
        if change:
            previous = EventOccurrence.objects.select_for_update().get(pk=obj.pk)
            was_full = previous.is_full
        super().save_model(request, obj, form, change)
        if obj.status == EventOccurrence.StatusType.CANCELLED:
            obj.availability_watches.all().delete()
        elif previous is not None and previous.capacity != obj.capacity and was_full and not obj.is_full:
            notify_available_slots(obj, actor=request.user)
        notify_event_followers(obj.event, actor=request.user)


@admin.register(EventRegistration)
class EventRegistrationAdmin(admin.ModelAdmin):
    @transaction.atomic
    def save_model(self, request, obj, form, change):
        occurrence_ids = {obj.occurrence_id}
        if change:
            occurrence_ids.add(
                EventRegistration.objects.values_list("occurrence_id", flat=True).get(pk=obj.pk)
            )
        event_ids = EventOccurrence.objects.filter(pk__in=occurrence_ids).values_list("event_id", flat=True)
        list(Event.objects.select_for_update().filter(pk__in=event_ids).order_by("pk"))
        occurrences = list(
            EventOccurrence.objects.select_for_update().filter(pk__in=occurrence_ids).order_by("pk")
        )
        was_full = {occurrence.pk: occurrence.is_full for occurrence in occurrences}
        super().save_model(request, obj, form, change)
        if obj.status == EventRegistration.StatusType.REGISTERED:
            EventAvailabilityWatch.objects.filter(user_id=obj.user_id, occurrence_id=obj.occurrence_id).delete()
        for occurrence in occurrences:
            if was_full[occurrence.pk] and not occurrence.is_full:
                notify_available_slots(occurrence, actor=request.user)

    @transaction.atomic
    def delete_model(self, request, obj):
        event_id = EventOccurrence.objects.values_list("event_id", flat=True).get(pk=obj.occurrence_id)
        Event.objects.select_for_update().get(pk=event_id)
        occurrence = EventOccurrence.objects.select_for_update().get(pk=obj.occurrence_id)
        was_full = occurrence.is_full
        super().delete_model(request, obj)
        if was_full and not occurrence.is_full:
            notify_available_slots(occurrence, actor=request.user)

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        # Zbiorowe usuwanie musi oceniać zmianę dostępności raz na termin.
        registration_ids = list(queryset.values_list("pk", flat=True))
        queryset = EventRegistration.objects.filter(pk__in=registration_ids)
        occurrence_ids = list(queryset.values_list("occurrence_id", flat=True))
        event_ids = EventOccurrence.objects.filter(pk__in=occurrence_ids).values_list("event_id", flat=True)
        list(Event.objects.select_for_update().filter(pk__in=event_ids).order_by("pk"))
        occurrences = list(
            EventOccurrence.objects.select_for_update().filter(pk__in=occurrence_ids).order_by("pk")
        )
        was_full = {occurrence.pk: occurrence.is_full for occurrence in occurrences}
        super().delete_queryset(request, queryset)
        for occurrence in occurrences:
            if was_full[occurrence.pk] and not occurrence.is_full:
                notify_available_slots(occurrence, actor=request.user)


admin.site.register(EventCoOrganizer)
admin.site.register(EventAvailabilityWatch)
