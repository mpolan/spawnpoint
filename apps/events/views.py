from typing import Any
from django.utils import timezone

from django.urls import reverse_lazy
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import ListView, DetailView, FormView, UpdateView, DeleteView, View
from django.db.models import Q, F, Min, Prefetch
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib import messages
from django.db import transaction
from django.utils.text import slugify

from .models import Event, EventOccurrence, EventRegistration
from .forms import CreateEventForm
from apps.games.models import Game

class EventListView(ListView):
    model = Event
    template_name='events/list.html'
    context_object_name='events'

    def get_queryset(self):
        queryset = super().get_queryset().select_related("organizer")
        user = self.request.user

        public_events = (
            Q(status=Event.StatusType.PUBLISHED) &
            Q(occurrences__status=EventOccurrence.StatusType.SCHEDULED) &
            Q(occurrences__starts_at__gte=timezone.now())
        )

        if user.is_staff:
            pass  # Administrator widzi wszystkie wydarzenia

        elif user.is_authenticated:
            queryset = queryset.filter(
                Q(organizer=user) | public_events
            )

        else:
            queryset = queryset.filter(public_events)

        return queryset.annotate(
            nearest_start=Min(
                "occurrences__starts_at",
                filter=Q(
                    occurrences__status=EventOccurrence.StatusType.SCHEDULED,
                    occurrences__starts_at__gte=timezone.now()
                )
            )
        ).order_by(
            F("nearest_start").asc(nulls_last=True),
            "pk"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['user_is_organizer'] = self.request.user.groups.filter(name='Organizers').exists() or self.request.user.is_staff
        return context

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
        user_is_organizer = ((
                self.request.user.groups.filter(name='Organizers').exists() 
                and Event.objects.filter(slug=self.kwargs['slug'], organizer=self.request.user).exists()
            ) or self.request.user.is_staff
        )
        context['user_is_organizer'] = user_is_organizer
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
        with transaction.atomic():
            occurrence = get_object_or_404(
                EventOccurrence.objects
                .select_related('event')
                .select_for_update(of=("self", )),
                pk=kwargs['pk'],
                status=EventOccurrence.StatusType.SCHEDULED,
                starts_at__gte=timezone.now(),
                event__status=Event.StatusType.PUBLISHED
            
            )
            event_slug = occurrence.event.slug

            registration = EventRegistration.objects.filter(
                occurrence=occurrence,
                user=request.user
            ).first()

            if registration and registration.status == EventRegistration.StatusType.REGISTERED:
                messages.info(request, "Jesteś już zapisany.")

            elif occurrence.is_full:
                messages.error(request, "Brak wolnych miejsc.")

            elif registration:
                registration.status = EventRegistration.StatusType.REGISTERED
                registration.save(update_fields=["status", "updated_at"])
                messages.success(request, "Ponownie zapisano na wydarzenie.")

            else:
                EventRegistration.objects.create(
                    occurrence=occurrence,
                    user=request.user
                )
                messages.success(request, "Zapisano na wydarzenie.")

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
        messages.success(request, "Wypisano się z wydarzenia.")

        return redirect("events:detail", slug=event_slug)

## ================ ORGANIZERS: ================

class OrganizerRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):

    def test_func(self):
        user = self.request.user

        return (
            user.is_staff
            or user.groups.filter(name="Organizers").exists()
        )

    
class EventCreateView(OrganizerRequiredMixin, FormView):
    template_name='events/create_event.html'
    form_class = CreateEventForm
    success_url = reverse_lazy("events:list")
    def form_valid(self, form):
        selected_games = form.cleaned_data.pop('games')
        event, created = Event.objects.get_or_create(
            organizer=self.request.user,
            slug=slugify(form.cleaned_data["title"]),
            status=Event.StatusType.DRAFT,
            defaults={
                "title": form.cleaned_data['title'],
                "description": form.cleaned_data['description'],
                "category": form.cleaned_data['category'],
                "recurrence": form.cleaned_data['recurrence'],
                "recurrence_description": form.cleaned_data['recurrence_description'],
            }
        )
        if not created:
            form.add_error(None, "Już swtorzyłeś ten Event")
            return self.form_invalid(form)

        event.games.set(selected_games)
            
        return super().form_valid(form)

class EventUpdateView(OrganizerRequiredMixin, UpdateView):
    model = Event
    form_class = CreateEventForm
    template_name='events/event_update.html'

    def get_queryset(self):
        return Event.objects.filter(organizer=self.request.user)
    
    def get_success_url(self):
        return reverse_lazy("events:detail", kwargs={"slug": self.object.slug})

class EventDeleteView(OrganizerRequiredMixin, DeleteView):
    model = Event
    template_name='confirm_delete.html'

    def get_queryset(self):
        return Event.objects.filter(organizer=self.request.user)

    def get_success_url(self):
        return reverse_lazy("events:list")    
        