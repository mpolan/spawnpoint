from typing import Any
from django.urls import reverse_lazy
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import ListView, DetailView, FormView, UpdateView, DeleteView, View
from django.db.models import Q, F
from django.contrib.auth.mixins import LoginRequiredMixin

from .models import Event, EventOccurrence, EventRegistration


class EventListView(ListView):
    model = Event
    template_name='events/list.html'
    context_object_name='events'

    def get_queryset(self):
        return super().get_queryset().select_related("organizer")

class EventDetailView(DetailView):
    model = Event
    template_name='events/detail.html'

    slug_field='slug'
    slug_url_kwarg='slug'
    context_object_name='event'

    def get_queryset(self):
        return super().get_queryset().select_related("organizer")