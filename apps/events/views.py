from typing import Any
from django.utils import timezone

from django.urls import reverse_lazy
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import ListView, DetailView, FormView, UpdateView, DeleteView, View
from django.db.models import Q, F, Min, Prefetch
from django.contrib.auth.mixins import LoginRequiredMixin

from .models import Event, EventOccurrence, EventRegistration
from apps.games.models import Game

class EventListView(ListView):
    model = Event
    template_name='events/list.html'
    context_object_name='events'

    def get_queryset(self):
        queryset = super().get_queryset().select_related("organizer")
        user = self.request.user

        if user.is_staff:
            pass  # Administrator widzi wszystkie wydarzenia

        elif user.is_authenticated:
            queryset = queryset.filter(
                Q(status=Event.StatusType.PUBLISHED) |
                Q(organizer=user),
                occurrences__status=EventOccurrence.StatusType.SCHEDULED,
                occurrences__starts_at__gte=timezone.now()
            )

        else:
            queryset = queryset.filter(
                status=Event.StatusType.PUBLISHED,
                occurrences__status=EventOccurrence.StatusType.SCHEDULED,
                occurrences__starts_at__gte=timezone.now()
            )

        return queryset.annotate(
            nearest_start=Min("occurrences__starts_at")
        ).order_by("nearest_start")

class EventDetailView(DetailView):
    model = Event
    template_name = "events/detail.html"
    context_object_name = "event"

    slug_field = "slug"
    slug_url_kwarg = "slug"

    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            "organizer"
        ).prefetch_related(
            Prefetch(
                "games",
                queryset=Game.objects.order_by("title")
            ),
            Prefetch(
                "occurrences",
                queryset=EventOccurrence.objects.order_by("starts_at")
            )
        )

        user = self.request.user

        if user.is_staff:
            return queryset

        elif user.is_authenticated:
            return queryset.filter(
                Q(status=Event.StatusType.PUBLISHED) |
                Q(organizer=user)
            )

        else:
            return queryset.filter(
                status=Event.StatusType.PUBLISHED
            )
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['now'] = timezone.now()

        context['registered_occurrences_ids'] = set()
        if self.request.user.is_authenticated:
            context['registered_occurrences_ids'] = set(
                EventRegistration.objects.filter(
                    occurrence__event=self.object,
                    user=self.request.user,
                    status=EventRegistration.StatusType.REGISTERED
                ).values_list('occurrence_id', flat=True)
            )

        return context


class EventRegistrationView(LoginRequiredMixin, View):

    def post(self, request, *args, **kwargs):
        user = request.user
        pk = kwargs['pk']

        event_occurence = get_object_or_404(
            EventOccurrence, 
            pk=pk,
            status=EventOccurrence.StatusType.SCHEDULED,
            starts_at__gte=timezone.now(),
            event__status=Event.StatusType.PUBLISHED
        )
        event_slug = event_occurence.event.slug

        if event_occurence.is_full:
            raise ValueError("Event is full")

        registration, created = EventRegistration.objects.get_or_create(
            occurrence=event_occurence,
            user=user
        )
        if not created and registration.status==EventRegistration.StatusType.CANCELLED:
            registration.status=EventRegistration.StatusType.REGISTERED
            registration.save()

        return redirect("events:detail", slug=event_slug)

class EventRegistrationCancelView(LoginRequiredMixin, View):

    def post(self, request, *args, **kwargs):
        user = request.user
        pk = kwargs['pk']

        event_registration = get_object_or_404(
            EventRegistration, 
            occurrence_id=pk,
            user=user
        )
        event_slug = event_registration.occurrence.event.slug
        
        event_registration.status = EventRegistration.StatusType.CANCELLED
        event_registration.save()

        return redirect("events:detail", slug=event_slug)