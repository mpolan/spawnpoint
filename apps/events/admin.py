from django.contrib import admin
from .models import Event, EventOccurrence, EventRegistration, EventCoOrganizer

admin.site.register(Event)
admin.site.register(EventOccurrence)
admin.site.register(EventRegistration)
admin.site.register(EventCoOrganizer)
