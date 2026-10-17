from django import forms
from .models import Event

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