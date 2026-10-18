from datetime import timedelta
from django import forms
from django.utils import timezone

from .models import Event, EventOccurrence, EventRegistration

class CreateEventForm(forms.ModelForm):
    description = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), max_length=300, required=False)
    recurrence_description = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), max_length=200, required=False)
    class Meta:
        model = Event
        fields = ["title", "description", "games", "category", "recurrence", "recurrence_description"] 

class EventDescriptionForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ["description", "recurrence_description"]

#* ==================== Event Occurrence ====================

class EventOccurrenceForm(forms.ModelForm):
    starts_at = forms.DateTimeField(
        label="Data i godzina rozpoczęcia",
        initial=lambda: timezone.now(),
        widget=forms.DateTimeInput(
            attrs={'type': 'datetime-local'},
            format='%Y-%m-%dT%H:%M'
        )
    )
    ends_at = forms.DateTimeField(
        label="Data i godzina zakończenia",
        initial=lambda: timezone.now() + timedelta(hours=2),
        widget=forms.DateTimeInput(
            attrs={'type': 'datetime-local'},
            format='%Y-%m-%dT%H:%M'
        )
    )

    def clean(self):
        cleaned_data = super().clean()
        if self.instance.pk is None:
            return cleaned_data

        registrations = EventRegistration.objects.filter(
            occurrence=self.instance
        )

        if registrations.exists():
            old_price = EventOccurrence.objects.get(pk=self.instance.pk).price
            new_price = cleaned_data.get("price")
            if new_price is not None and new_price != old_price:
                self.add_error("price", f"Nie można zmienić ceny po pierwszym zapisie. ({old_price})")

            registered_count = registrations.filter(
                status=EventRegistration.StatusType.REGISTERED
            ).count()
            new_capacity = cleaned_data.get("capacity")

            if new_capacity is not None:
                if new_capacity < registered_count:
                    self.add_error("capacity", f"Limit miejsc nie może być mniejszy niż liczba zapisanych uczestników. ({registered_count})")
        return cleaned_data
        
    class Meta:
        model = EventOccurrence
        fields = ["starts_at", "ends_at", "capacity", "mode", "location", "meeting_url", "price"]


class ModeratorEventOccurrenceForm(EventOccurrenceForm):
    class Meta(EventOccurrenceForm.Meta):
        fields = ["starts_at", "ends_at", "location", "meeting_url", "capacity"]

    def clean(self):
        cleaned_data = super().clean()
        old_capacity = self.instance.capacity
        new_capacity = cleaned_data.get("capacity")
        if new_capacity is not None and (old_capacity is None or new_capacity < old_capacity):
            self.add_error("capacity", "Moderator może wyłącznie zwiększyć limit miejsc lub go znieść.")
        return cleaned_data
