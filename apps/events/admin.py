from django.contrib import admin
from .models import Event, EventOccurrence, EventRegistration

admin.site.register(Event)
admin.site.register(EventOccurrence)
admin.site.register(EventRegistration)
