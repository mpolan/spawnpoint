from datetime import timedelta
from django import forms
from django.utils import timezone

from .models import Event, EventOccurrence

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

class CreateEventOccurrenceForm(forms.ModelForm):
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
    # capacity = forms.IntegerField()
    class Meta:
        model = EventOccurrence
        fields = ["starts_at", "ends_at", "capacity", "mode", "location", "meeting_url", "price"]
