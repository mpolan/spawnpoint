from typing import Any
from uuid import uuid4
from django.utils import timezone
from django.urls import reverse_lazy
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import ListView, DetailView, FormView, UpdateView, DeleteView, View, CreateView
from django.db.models import Q, F, Min, Prefetch, Count, Case, When, Value, IntegerField
from django.db.models.functions import Greatest
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib import messages
from django.db import transaction
from django.utils.text import slugify
from django.http import Http404

from apps.accounts.models import User
from apps.games.models import Game
from apps.notifications.models import Notification
from .models import Event, EventOccurrence, EventRegistration, EventCoOrganizer, EventAvailabilityWatch
from .forms import ModeratorEventOccurrenceForm, CreateEventForm, EventDescriptionForm, EventOccurrenceForm
from .permissions import (
    can_view_event, can_edit_event,
    can_edit_event_description, can_delete_event,
    can_manage_coorganizers, can_remove_coorganizer,
    can_assign_coorganizer_role,
    can_create_occurrence, can_edit_occurrence, can_fully_edit_occurrence,
    can_cancel_occurrence, can_restore_occurrence,
    can_publish_event, can_unpublish_event, can_cancel_event
)
from .services import (
    EventCoOrganizerError, send_event_coorganizer_request, 
    accept_event_coorganizer_request, decline_event_coorganizer_request, 
    cancel_event_coorganizer_request, remove_event_coorganizer, 
    set_event_coorganizer_role, notify_occurrence_participants,
    notify_event_cancelled, notify_coorganizer_edit, notify_event_followers,
    notify_available_slots,
)

class EventListView(ListView):
    model = Event
    template_name='events/list.html'
    context_object_name='events'
    paginate_by=15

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

        upcoming_occurrences = EventOccurrence.objects.filter(
            status=EventOccurrence.StatusType.SCHEDULED,
            starts_at__gte=timezone.now(),
        ).annotate(
            ui_available_slots=Case(
                When(capacity__isnull=True, then=Value(None)),
                default=Greatest(
                    F("capacity") - Count(
                        "registrations",
                        filter=Q(registrations__status=EventRegistration.StatusType.REGISTERED),
                    ),
                    Value(0),
                ),
                output_field=IntegerField(),
            ),
        ).order_by("starts_at", "pk")[:1]

        return queryset.prefetch_related(
            "games",
            Prefetch("occurrences", queryset=upcoming_occurrences, to_attr="upcoming_occurrences"),
        ).annotate(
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
        ).distinct()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context['user_is_organizer'] = (
            user.is_staff
            or user.groups.filter(name='Organizers').exists() 
        )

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

        return queryset

    def get_object(self, queryset = None):
        event = super().get_object(queryset)
        if can_view_event(self.request.user, event):
            return event
        else:
            raise Http404()
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['now'] = timezone.now()

        context['can_edit'] = can_edit_event_description(self.request.user, self.object)
        context['can_manage_coorganizers'] = can_manage_coorganizers(self.request.user, self.object)
        context['can_delete'] = can_delete_event(self.request.user, self.object)
        context['can_create_occurrence'] = can_create_occurrence(self.request.user, self.object)
        context['can_edit_occurrence'] = can_edit_occurrence(self.request.user, self.object)
        context['can_cancel_occurrence'] = can_cancel_occurrence(self.request.user, self.object)
        context['can_restore_occurrence'] = can_restore_occurrence(self.request.user, self.object)

        context['can_publish_event'] = can_publish_event(self.request.user, self.object)
        context['can_unpublish_event'] = can_unpublish_event(self.request.user, self.object)
        context['can_cancel_event'] = (
            can_cancel_event(self.request.user, self.object)
            and self.object.occurrences.filter(
                status=EventOccurrence.StatusType.SCHEDULED,
                starts_at__gt=timezone.now(),
            ).exists()
        )

        context['registered_occurrences_ids'] = set()
        context['watched_occurrences_ids'] = set()
        if self.request.user.is_authenticated:
            context['registered_occurrences_ids'] = set(
                EventRegistration.objects.filter(
                    occurrence__event=self.object,
                    user=self.request.user,
                    status=EventRegistration.StatusType.REGISTERED
                ).values_list('occurrence_id', flat=True)
            )
            context['watched_occurrences_ids'] = set(
                EventAvailabilityWatch.objects.filter(
                    occurrence__event=self.object,
                    user=self.request.user,
                ).values_list("occurrence_id", flat=True)
            )

        return context

class EventAvailabilityWatchView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            event_id = get_object_or_404(
                EventOccurrence.objects.only("event_id"), pk=kwargs["pk"],
            ).event_id
            event = get_object_or_404(
                Event.objects.select_for_update(of=("self",)), pk=event_id,
            )
            if event.status != Event.StatusType.PUBLISHED:
                raise Http404()

            occurrence = get_object_or_404(
                EventOccurrence.objects.select_for_update(of=("self",)),
                pk=kwargs["pk"], event_id=event.pk,
            )
            if (
                occurrence.status != EventOccurrence.StatusType.SCHEDULED
                or occurrence.starts_at <= timezone.now()
            ):
                raise Http404()

            is_registered = EventRegistration.objects.filter(
                occurrence=occurrence,
                user=request.user,
                status=EventRegistration.StatusType.REGISTERED,
            ).exists()
            if is_registered:
                messages.info(request, "Jesteś już zapisany na ten termin.")
            elif not occurrence.is_full:
                messages.info(request, "Są wolne miejsca. Możesz zapisać się na ten termin.")
            else:
                watch, created = EventAvailabilityWatch.objects.get_or_create(
                    user=request.user, occurrence=occurrence,
                )
                if created:
                    messages.success(request, "Włączono obserwowanie wolnych miejsc.")
                else:
                    messages.info(request, "Już obserwujesz wolne miejsca na ten termin.")

        return redirect(reverse_lazy("events:detail", kwargs={"slug": event.slug}) + f"#occurrence-{occurrence.pk}")


class EventAvailabilityUnwatchView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            event_id = get_object_or_404(
                EventOccurrence.objects.only("event_id"), pk=kwargs["pk"],
            ).event_id
            event = get_object_or_404(
                Event.objects.select_for_update(of=("self",)), pk=event_id,
            )
            occurrence = get_object_or_404(
                EventOccurrence.objects.select_for_update(of=("self",)),
                pk=kwargs["pk"], event_id=event.pk,
            )
            watches = EventAvailabilityWatch.objects.filter(
                user=request.user, occurrence=occurrence,
            )
            can_view = can_view_event(request.user, event)
            if not can_view and not watches.exists():
                raise Http404()
            deleted, _ = watches.delete()
            if deleted:
                messages.success(request, "Wyłączono obserwowanie wolnych miejsc.")
            else:
                messages.info(request, "Nie obserwujesz wolnych miejsc na ten termin.")

        if not can_view:
            return redirect("events:list")
        return redirect(reverse_lazy("events:detail", kwargs={"slug": event.slug}) + f"#occurrence-{occurrence.pk}")


class EventRegistrationView(LoginRequiredMixin, View):

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            event_id = get_object_or_404(
                EventOccurrence.objects.only("event_id"),
                pk=kwargs['pk']
            ).event_id
            event = get_object_or_404(
                Event.objects.select_for_update(of=("self",)),
                pk=event_id
            )
            if event.status != Event.StatusType.PUBLISHED:
                raise Http404()

            occurrence = get_object_or_404(
                EventOccurrence.objects
                .select_for_update(of=("self", )),
                pk=kwargs['pk'],
                event_id=event.pk
            )
            if (
                occurrence.status != EventOccurrence.StatusType.SCHEDULED
                or occurrence.starts_at <= timezone.now()
            ):
                raise Http404()
            event_slug = event.slug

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

            if EventRegistration.objects.filter(
                occurrence=occurrence,
                user=request.user,
                status=EventRegistration.StatusType.REGISTERED,
            ).exists():
                EventAvailabilityWatch.objects.filter(
                    user=request.user, occurrence=occurrence,
                ).delete()

        return redirect(reverse_lazy("events:detail", kwargs={"slug": event_slug}) + f"#occurrence-{occurrence.pk}")

class EventRegistrationCancelView(LoginRequiredMixin, View):

    def post(self, request, *args, **kwargs):
        occurrence_id = kwargs['pk']

        with transaction.atomic():
            event_id = get_object_or_404(
                EventOccurrence.objects.only("event_id"),
                pk=occurrence_id
            ).event_id

            event = get_object_or_404(
                Event.objects.select_for_update(of=("self",)),
                pk=event_id
            )

            occurrence = get_object_or_404(
                EventOccurrence.objects.select_for_update(of=('self',)),
                pk=occurrence_id,
                event_id=event.pk
            )

            registration = get_object_or_404(
                EventRegistration.objects.select_for_update(of=('self',)),
                occurrence=occurrence,
                user=request.user
            )

            if registration.status == EventRegistration.StatusType.CANCELLED:
                messages.info(request, "Zapis został już anulowany")
            elif occurrence.status == EventOccurrence.StatusType.CANCELLED:
                messages.error(
                    request,
                    "Nie można wypisać się z anulowanego terminu."
                )

            elif occurrence.starts_at <= timezone.now():
                messages.error(
                    request,
                    "Nie można wypisać się po rozpoczęciu wydarzenia."
                )

            else:
                was_full = occurrence.is_full
                registration.status = EventRegistration.StatusType.CANCELLED
                registration.save(update_fields=['status', 'updated_at'])
                if was_full and not occurrence.is_full:
                    notify_available_slots(occurrence, actor=request.user)
                messages.success(
                    request,
                    "Pomyślnie wypisano się z wydarzenia."
                )

        return redirect(reverse_lazy("events:detail", kwargs={"slug": event.slug}) + f"#occurrence-{occurrence.pk}")

class PublishEventView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            event = get_object_or_404(
                Event.objects.select_for_update(of=("self",)),
                slug=self.kwargs['slug']
            )
            if not can_publish_event(self.request.user, event):
                raise Http404()

            if event.status == Event.StatusType.PUBLISHED:
                messages.info(
                    request,
                    "Wydarzenie jest już opublikowane."
                )
                return redirect(reverse_lazy("events:detail", kwargs={"slug": event.slug}) + "#event-management")

            occurrences = event.occurrences.filter(
                status=EventOccurrence.StatusType.SCHEDULED,
                starts_at__gt=timezone.now()
            ).exists()

            if not occurrences:
                messages.error(
                    request,
                    "Nie można opublikować wydarzenia bez przynajmniej jednego przyszłego, zaplanowanego terminu."
                )
                return redirect(reverse_lazy("events:detail", kwargs={"slug": event.slug}) + "#event-occurrences")

            event.status = Event.StatusType.PUBLISHED
            event.save(update_fields=['status', 'updated_at'])
            notify_event_followers(event, actor=request.user)
            messages.success(
                request,
                "Pomyślnie opublikowano wydarzenie."
            )
            return redirect(reverse_lazy("events:detail", kwargs={"slug": event.slug}) + "#event-management")

class UnPublishEventView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            event = get_object_or_404(
                Event.objects.select_for_update(of=('self',)),
                slug=self.kwargs['slug']
            )
            if not can_unpublish_event(self.request.user, event):
                raise Http404()

            if event.status == Event.StatusType.DRAFT:
                messages.info(
                    request,
                    "Wydarzenie już nie jest opublikowane."
                )
                return redirect(reverse_lazy("events:detail", kwargs={"slug": event.slug}) + "#event-management")

            has_started_occurrence = event.occurrences.filter(
                starts_at__lte=timezone.now()
            ).exists()

            has_active_registrations = EventRegistration.objects.filter(
                occurrence__event=event,
                status=EventRegistration.StatusType.REGISTERED
            ).exists()

            if has_started_occurrence or has_active_registrations:
                messages.error(
                    request,
                    "Nie można wycofać publikacji wydarzenia, "
                    "które już się rozpoczęło lub ma aktywnych uczestników."
                )
                return redirect(reverse_lazy("events:detail", kwargs={"slug": event.slug}) + "#event-management")

            event.status = Event.StatusType.DRAFT
            event.save(update_fields=['status', 'updated_at'])
            messages.success(
                request,
                "Pomyślnie cofnięto publikację wydarzenia."
            )
            return redirect(reverse_lazy("events:detail", kwargs={"slug": event.slug}) + "#event-management")

##* ================================ ORGANIZERS: ================================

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
        event = form.save(commit=False)

        event.organizer = self.request.user
        event.status = Event.StatusType.DRAFT

        base_slug = slugify(event.title) or "event"
        suffix = uuid4().hex[:12]

        event.slug = f"{base_slug[:37]}-{suffix}"

        event.save()
        form.save_m2m()
            
        return super().form_valid(form)

class EventUpdateView(LoginRequiredMixin, UpdateView):
    model = Event
    template_name='events/event_update.html'

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            return super().post(request, *args, **kwargs)

    def get_object(self, queryset=None):
        if self.request.method == "POST":
            queryset = self.get_queryset().select_for_update(of=("self",))
        event = super().get_object(queryset)
        if can_edit_event_description(self.request.user, event):
            return event
        else:
            raise Http404()

    def get_form_class(self):
        if can_edit_event(self.request.user, self.object):
            return CreateEventForm
        return EventDescriptionForm

    def form_valid(self, form):
        changed = form.has_changed()
        response = super().form_valid(form)
        if changed:
            notify_coorganizer_edit(self.object, self.request.user)
        return response
    
    def get_success_url(self):
        return reverse_lazy("events:detail", kwargs={"slug": self.object.slug})

class CancelEventView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            event = get_object_or_404(
                Event.objects.select_for_update(of=("self",)),
                slug=kwargs["slug"],
            )
            if not can_cancel_event(request.user, event):
                raise Http404()

            occurrence_ids = list(event.occurrences.filter(
                status=EventOccurrence.StatusType.SCHEDULED,
                starts_at__gt=timezone.now(),
            ).values_list("pk", flat=True))
            if occurrence_ids:
                event.occurrences.filter(pk__in=occurrence_ids).update(
                    status=EventOccurrence.StatusType.CANCELLED,
                )
                EventAvailabilityWatch.objects.filter(occurrence_id__in=occurrence_ids).delete()
                notify_event_cancelled(event, request.user, occurrence_ids)
                notify_coorganizer_edit(event, request.user, "anulował wszystkie przyszłe terminy wydarzenia")
                messages.success(request, "Anulowano wszystkie przyszłe terminy wydarzenia.")
            else:
                messages.info(request, "Wydarzenie nie ma przyszłych zaplanowanych terminów do anulowania.")

        return redirect(reverse_lazy("events:detail", kwargs={"slug": event.slug}) + "#event-occurrences")


class EventDeleteView(LoginRequiredMixin, DeleteView):
    model = Event
    template_name='confirm_delete.html'

    def get_object(self, queryset=None):
        event = super().get_object(queryset)
        if can_delete_event(self.request.user, event):
            return event
        else:
            raise Http404()

    def get_success_url(self):
        return reverse_lazy("events:list")    


##* ================================ EVENT CO-ORGANIZER: ================================

class EventCoOrganizerManageView(LoginRequiredMixin, DetailView):
    model = Event
    template_name='events/coorganizer_manage.html'
    context_object_name = "event"

    def get_queryset(self):
        return super().get_queryset().select_related("organizer")
    
    def get_object(self, queryset=None):
        event = super().get_object(queryset)
        if can_manage_coorganizers(self.request.user, event):
            return event
        else:
            raise Http404()

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)

        event = self.object
        user = self.request.user
        query = self.request.GET.get("q", "").strip()

        invitations = EventCoOrganizer.objects.filter(
            event=event
        ).select_related("event", "sender", "receiver")

        # Active co-organizers
        accepted_invitations = invitations.filter(
            status=EventCoOrganizer.InvitationStatus.ACCEPTED
        )

        coorganizers = []

        for invitation in accepted_invitations:
            available_roles = []

            for role_value, role_label in EventCoOrganizer.RoleType.choices:
                if can_assign_coorganizer_role(user, invitation, role_value):
                    available_roles.append((role_value, role_label))

            coorganizers.append({
                "invitation": invitation,
                "can_remove": can_remove_coorganizer(user, invitation),
                "available_roles": available_roles,
            })

        context["coorganizers"] = coorganizers

        # Pending invitations
        context["sent_requests"] = invitations.filter(
            status=EventCoOrganizer.InvitationStatus.PENDING
        )

        # User search
        users = User.objects.none()

        if query:
            excluded_users = invitations.filter(
                status__in=[
                    EventCoOrganizer.InvitationStatus.PENDING,
                    EventCoOrganizer.InvitationStatus.ACCEPTED,
                ]
            ).values_list("receiver_id", flat=True)

            users = (
                User.objects.filter(
                    Q(username__icontains=query) |
                    Q(display_name__icontains=query)
                )
                .exclude(pk=event.organizer_id)
                .exclude(pk=user.pk)
                .exclude(pk__in=excluded_users)
                .order_by("username")[:20]
            )

        context["profile_users"] = users
        context["q_value"] = query

        return context
    
class SendEventCoOrganizerRequestView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        slug = kwargs['slug']
        event = get_object_or_404(Event, slug=slug)
        username = (request.POST.get("username") or "").strip()
        try:
            if not username:
                raise EventCoOrganizerError("Podaj nazwę użytkownika.")
            
            send_event_coorganizer_request(event, request.user, username)
            messages.success(request, "Invitation has been sent")
        
        except EventCoOrganizerError as e:
            messages.error(request, str(e)) 

        if not can_manage_coorganizers(request.user, event):
            return redirect(reverse_lazy("events:coorganizer-dashboard") + "#coorganizer-sent")
        return redirect(reverse_lazy("events:coorganizer-manage", kwargs={"slug": slug}) + "#coorganizer-pending")

class EventCoOrganizerDashboardView(LoginRequiredMixin, ListView):
    model = EventCoOrganizer
    template_name='events/coorganizer_dashboard.html'
    context_object_name = "received_requests"

    def get_queryset(self):
        qs = super().get_queryset().select_related("event", "sender")
        qs = qs.filter(
            receiver=self.request.user,
            status=EventCoOrganizer.InvitationStatus.PENDING
        )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        coorganizers = EventCoOrganizer.objects.filter(
            receiver=user,
            status=EventCoOrganizer.InvitationStatus.ACCEPTED
        ).select_related("event", "event__organizer")

        for invitation in coorganizers:
            invitation.can_manage_coorganizers = can_manage_coorganizers(user, invitation.event)

        context['coorganizers'] = coorganizers
        
        sent_requests = EventCoOrganizer.objects.filter(
            status=EventCoOrganizer.InvitationStatus.PENDING
        ).select_related("event", "receiver")

        if not user.is_staff:
            admin_events = EventCoOrganizer.objects.filter(
                receiver=user,
                status=EventCoOrganizer.InvitationStatus.ACCEPTED,
                role=EventCoOrganizer.RoleType.ADMIN
            ).values_list("event_id", flat=True)
            sent_requests = sent_requests.filter(
                Q(event__organizer=user) | Q(event_id__in=admin_events)
            )

        context['sent_requests'] = sent_requests

        context['my_events'] = Event.objects.filter(
            organizer=user,
        )

        return context
    
class AcceptEventCoOrganizerView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            accept_event_coorganizer_request(request.user, kwargs["inv_id"])
            messages.success(request, "Invitation accepted")
        except EventCoOrganizerError as e:
            messages.error(request, str(e)) 

        return redirect(reverse_lazy("events:coorganizer-dashboard") + "#coorganizer-received")
    
class DeclineEventCoOrganizerView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            decline_event_coorganizer_request(request.user, kwargs["inv_id"])
            messages.success(request, "Invitation declined")
        except EventCoOrganizerError as e:
            messages.error(request, str(e)) 

        return redirect(reverse_lazy("events:coorganizer-dashboard") + "#coorganizer-received")

class CancelEventCoOrganizerView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        invitation = get_object_or_404(
            EventCoOrganizer.objects.select_related("event"),
            pk=kwargs["inv_id"]
        )
        slug = invitation.event.slug

        try:
            cancel_event_coorganizer_request(request.user, kwargs["inv_id"])
            messages.success(request, "Invitation cancelled")
        except EventCoOrganizerError as e:
            messages.error(request, str(e)) 

        if can_manage_coorganizers(request.user, invitation.event):
            return redirect(reverse_lazy("events:coorganizer-manage", kwargs={"slug": slug}) + "#coorganizer-pending")
        return redirect(reverse_lazy("events:coorganizer-dashboard") + "#coorganizer-sent")

class RemoveEventCoOrganizerView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        invitation = get_object_or_404(
            EventCoOrganizer.objects.select_related("event"),
            pk=kwargs["inv_id"]
        )
        is_resigning = request.user.pk == invitation.receiver_id
        slug = invitation.event.slug

        try:
            remove_event_coorganizer(request.user, kwargs["inv_id"])
        except EventCoOrganizerError as e:
            messages.error(request, str(e))
            if can_manage_coorganizers(request.user, invitation.event):
                return redirect(reverse_lazy("events:coorganizer-manage", kwargs={"slug": slug}) + "#coorganizers")
            return redirect(reverse_lazy("events:coorganizer-dashboard") + "#coorganizer-events")

        if is_resigning:
            messages.success(request, "Pomyślnie zrezygnowałeś")
            return redirect(reverse_lazy("events:coorganizer-dashboard") + "#coorganizer-events")

        messages.success(request, "Usunięto współorganizatora")
        return redirect(reverse_lazy("events:coorganizer-manage", kwargs={"slug": slug}) + "#coorganizers")

class SetEventCoOrganizerRoleView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            role = request.POST.get("role", "").strip()
            coorganizer = set_event_coorganizer_role(request.user, kwargs["inv_id"], role)
            messages.success(request, "Zmieniono rolę współorganizatora")
        except EventCoOrganizerError as e:
            messages.error(request, str(e)) 

            return redirect(reverse_lazy("events:coorganizer-dashboard") + "#coorganizer-events")

        return redirect(reverse_lazy("events:coorganizer-manage", kwargs={"slug": coorganizer.event.slug}) + f"#coorganizer-{coorganizer.pk}")
    
##* ================================ EVENT OCCURENCE: ================================

class CreateEventOccurrenceView(LoginRequiredMixin, CreateView):
    template_name='events/manage_event_occurrence.html'
    form_class = EventOccurrenceForm

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            self.event = get_object_or_404(
                Event.objects.select_for_update(of=("self",)),
                slug=kwargs['slug']
            )
            if not can_create_occurrence(request.user, self.event):
                raise Http404()
            return super().post(request, *args, **kwargs)

    def dispatch(self, request, *args, **kwargs):
        if self.request.user.is_anonymous:
            return super().dispatch(request, *args, **kwargs)
        
        self.event = get_object_or_404(Event, slug=self.kwargs['slug'])
        if not can_create_occurrence(self.request.user, self.event):
            raise Http404()

        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.event = self.event
        form.instance.status = EventOccurrence.StatusType.SCHEDULED

        response = super().form_valid(form)
        notify_event_followers(self.event, actor=self.request.user)
        return response
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['event_slug'] = self.event.slug
        return context

    def get_success_url(self):
        return reverse_lazy("events:detail", kwargs={"slug": self.event.slug}) + f"#occurrence-{self.object.pk}"

class UpdateEventOccurrenceView(LoginRequiredMixin, UpdateView):
    model = EventOccurrence
    template_name='events/manage_event_occurrence.html'
    form_class = EventOccurrenceForm  

    def get_queryset(self):
        return super().get_queryset().select_related("event")

    def get_form_class(self):
        if can_fully_edit_occurrence(self.request.user, self.object.event):
            return EventOccurrenceForm
        return ModeratorEventOccurrenceForm

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            return super().post(request, *args, **kwargs)

    def get_object(self, queryset=None):
        if queryset is None:
            queryset = self.get_queryset()

        if self.request.method == "POST":
            event_id = get_object_or_404(
                EventOccurrence.objects.only("event_id"), pk=self.kwargs['pk']
            ).event_id
            event = get_object_or_404(
                Event.objects.select_for_update(of=("self",)), pk=event_id
            )
            queryset = queryset.filter(event_id=event.pk).select_for_update(of=("self",))

        occurrence = super().get_object(queryset)

        if not can_edit_occurrence(self.request.user, occurrence.event):
            raise Http404()

        # ModelForm zmienia instancję już podczas walidacji, przed form_valid().
        self.original_occurrence = {
            field: getattr(occurrence, field)
            for field in ("starts_at", "ends_at", "mode", "location", "meeting_url", "capacity")
        }
        if self.request.method == "POST":
            self.occurrence_was_full = occurrence.is_full
        return occurrence

    def form_valid(self, form):
        response = super().form_valid(form)
        occurrence = self.object
        original = self.original_occurrence
        if original["capacity"] != occurrence.capacity and self.occurrence_was_full:
            available_slots = occurrence.available_slots
            if available_slots is None or available_slots > 0:
                notify_available_slots(occurrence, actor=self.request.user)
        date = timezone.localtime(original["starts_at"]).strftime("%d.%m.%Y %H:%M")
        time_changed = any(
            original[field] != getattr(occurrence, field)
            for field in ("starts_at", "ends_at")
        )
        location_changed = any(
            original[field] != getattr(occurrence, field)
            for field in ("mode", "location", "meeting_url")
        )
        if time_changed:
            start = timezone.localtime(occurrence.starts_at).strftime("%d.%m.%Y %H:%M")
            end = timezone.localtime(occurrence.ends_at).strftime("%d.%m.%Y %H:%M")
            message = f"Zmieniono termin wydarzenia {occurrence.event.title} ({date}). Nowy termin: {start} – {end}."
            if location_changed:
                message = f"Zmieniono datę i miejsce lub sposób udziału w wydarzeniu {occurrence.event.title}. Nowy termin: {start} – {end}. Sprawdź szczegóły."
            notify_occurrence_participants(
                occurrence, self.request.user,
                Notification.NotificationType.OCCURRENCE_TIME_CHANGED,
                message,
            )
        elif location_changed:
            notify_occurrence_participants(
                occurrence, self.request.user,
                Notification.NotificationType.OCCURRENCE_LOCATION_CHANGED,
                f"Zmieniono lokalizację, tryb lub link spotkania dla terminu {date} wydarzenia: {occurrence.event.title}. Sprawdź szczegóły terminu.",
            )
        if form.has_changed():
            notify_coorganizer_edit(occurrence.event, self.request.user, "edytował termin wydarzenia")
        notify_event_followers(occurrence.event, actor=self.request.user)
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['event_slug'] = self.object.event.slug

        return context

    def get_success_url(self):
        return reverse_lazy("events:detail", kwargs={"slug": self.object.event.slug}) + f"#occurrence-{self.object.pk}"

class CancelEventOccurrenceView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            event_id = get_object_or_404(
                EventOccurrence.objects.only("event_id"), pk=kwargs['pk']
            ).event_id
            event = get_object_or_404(
                Event.objects.select_for_update(of=("self",)), pk=event_id
            )
            occurrence = get_object_or_404(
                EventOccurrence.objects.select_related("event").select_for_update(of=("self",)),
                pk=kwargs['pk'], event_id=event.pk
            )
            if not can_cancel_occurrence(self.request.user, occurrence.event):
                raise Http404()

            if (
                occurrence.status != EventOccurrence.StatusType.CANCELLED
                and occurrence.starts_at > timezone.now()
            ):
                occurrence.status = EventOccurrence.StatusType.CANCELLED
                occurrence.save(update_fields=["status"])
                occurrence.availability_watches.all().delete()
                date = timezone.localtime(occurrence.starts_at).strftime("%d.%m.%Y %H:%M")
                notify_occurrence_participants(
                    occurrence, request.user,
                    Notification.NotificationType.OCCURRENCE_CANCELLED,
                    f"Anulowano termin {date} wydarzenia: {event.title}.",
                )
                notify_coorganizer_edit(event, request.user, "anulował termin wydarzenia")

            return redirect(reverse_lazy("events:detail", kwargs={"slug": occurrence.event.slug}) + f"#occurrence-{occurrence.pk}")

class RestoreEventOccurrenceView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            event_id = get_object_or_404(
                EventOccurrence.objects.only("event_id"), pk=kwargs['pk']
            ).event_id
            event = get_object_or_404(
                Event.objects.select_for_update(of=("self",)), pk=event_id
            )
            occurrence = get_object_or_404(
                EventOccurrence.objects.select_related("event").select_for_update(of=("self",)),
                pk=kwargs['pk'], event_id=event.pk
            )
            if not can_restore_occurrence(self.request.user, occurrence.event):
                raise Http404()

            if occurrence.starts_at <= timezone.now():
                raise Http404()

            if occurrence.status != EventOccurrence.StatusType.SCHEDULED:
                occurrence.status = EventOccurrence.StatusType.SCHEDULED
                occurrence.save(update_fields=["status"])
                notify_event_followers(event, actor=request.user)

            return redirect(reverse_lazy("events:detail", kwargs={"slug": occurrence.event.slug}) + f"#occurrence-{occurrence.pk}")

##* ================================ MY EVENTS: ================================

class MyEvenRegistrationView(LoginRequiredMixin, ListView):
    model = EventRegistration
    template_name="events/my_registrations.html"

    def get_queryset(self):
        qs = super().get_queryset().select_related("occurrence__event__organizer")
        qs = qs.filter(user=self.request.user)
        return qs.order_by("occurrence__starts_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()

        upcoming = []
        history = []
        cancelled = []

        registrations = list(context['object_list'])

        for registration in registrations:
            occurrence = registration.occurrence
            if (
                registration.status == EventRegistration.StatusType.CANCELLED
                or occurrence.status == EventOccurrence.StatusType.CANCELLED
            ):
                cancelled.append(registration)
            elif occurrence.ends_at > now:
                upcoming.append(registration)
            else:
                history.append(registration)
        
        context['upcoming_registrations'] = upcoming
        context['history_registrations'] = history[::-1]
        context['cancelled_registrations'] = cancelled[::-1]
        context["now"] = now
        
        return context
