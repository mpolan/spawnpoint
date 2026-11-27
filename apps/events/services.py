from django.utils import timezone
from django.db import transaction

from .models import Event, EventCoOrganizer, EventRegistration, EventOccurrence
from .permissions import (
    can_invite_coorganizer, can_remove_coorganizer, can_assign_coorganizer_role,
    can_cancel_coorganizer_invitation,
)
from django.urls import reverse

from apps.accounts.models import User
from apps.games.models import GameFollow
from apps.notifications.services import create_notification
from apps.notifications.models import Notification


def notify_available_slots(occurrence, actor=None):
    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=occurrence.event_id)
        occurrence = EventOccurrence.objects.select_for_update().get(
            pk=occurrence.pk, event=event,
        )
        if (
            event.status != Event.StatusType.PUBLISHED
            or occurrence.status != EventOccurrence.StatusType.SCHEDULED
            or occurrence.starts_at <= timezone.now()
        ):
            return

        available_slots = occurrence.available_slots
        if available_slots is not None and available_slots <= 0:
            return

        watches = list(occurrence.availability_watches.select_related("user"))
        registered_user_ids = set(occurrence.registrations.filter(
            status=EventRegistration.StatusType.REGISTERED,
        ).values_list("user_id", flat=True))
        date = timezone.localtime(occurrence.starts_at).strftime("%d.%m.%Y %H:%M")
        url = reverse("events:detail", kwargs={"slug": event.slug})
        for watch in watches:
            if watch.user_id in registered_user_ids:
                continue
            if actor is not None and watch.user_id == actor.pk:
                continue
            create_notification(
                recipient=watch.user,
                actor=actor,
                notification_type=Notification.NotificationType.OCCURRENCE_SLOT_AVAILABLE,
                message=(
                    f"Są wolne miejsca na termin {date} wydarzenia: {event.title}. "
                    "Możesz spróbować się zapisać. Miejsce nie jest zarezerwowane."
                )[:250],
                url=f"{url}#occurrence-{occurrence.pk}",
            )

        # Usuwamy również nieaktualne obserwacje osób już zapisanych i sprawcy.
        occurrence.availability_watches.filter(pk__in=[watch.pk for watch in watches]).delete()


def notify_occurrence_participants(occurrence, actor, notification_type, message):
    recipient_ids = occurrence.registrations.filter(
        status=EventRegistration.StatusType.REGISTERED,
    ).values_list("user_id", flat=True)
    url = reverse("events:detail", kwargs={"slug": occurrence.event.slug})
    recipients = User.objects.filter(pk__in=recipient_ids).exclude(pk=actor.pk)
    for recipient in recipients:
        create_notification(
            recipient=recipient,
            actor=actor,
            notification_type=notification_type,
            message=message[:250],
            url=f"{url}#occurrence-{occurrence.pk}",
        )


def notify_event_cancelled(event, actor, occurrence_ids):
    recipient_ids = EventRegistration.objects.filter(
        occurrence__event=event,
        occurrence_id__in=occurrence_ids,
        status=EventRegistration.StatusType.REGISTERED,
    ).values_list("user_id", flat=True)
    recipients = User.objects.filter(pk__in=recipient_ids).exclude(pk=actor.pk)
    for recipient in recipients:
        create_notification(
            recipient=recipient,
            actor=actor,
            notification_type=Notification.NotificationType.EVENT_CANCELLED,
            message=f"Anulowano wszystkie przyszłe terminy wydarzenia: {event.title}."[:250],
            url=reverse("events:detail", kwargs={"slug": event.slug}),
        )


def notify_coorganizer_edit(event, actor, action="edytował wydarzenie"):
    if actor.pk == event.organizer_id:
        return
    coorganizer_ids = set(event.coorganizer_invitations.filter(
        status=EventCoOrganizer.InvitationStatus.ACCEPTED,
    ).values_list("receiver_id", flat=True))
    if actor.pk not in coorganizer_ids:
        return
    recipients = User.objects.filter(
        pk__in=coorganizer_ids | {event.organizer_id},
    ).exclude(pk=actor.pk)
    for recipient in recipients:
        create_notification(
            recipient=recipient,
            actor=actor,
            notification_type=Notification.NotificationType.EVENT_UPDATED,
            message=f"{actor.get_display_name()[:80]} {action}: {event.title}."[:250],
            url=reverse("events:detail", kwargs={"slug": event.slug}),
        )


def notify_event_followers(event, actor=None):
    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=event.pk)
        if (
            event.status != Event.StatusType.PUBLISHED
            or event.followers_notification_processed_at is not None
        ):
            return

        now = timezone.now()
        if not event.occurrences.filter(
            status=EventOccurrence.StatusType.SCHEDULED, starts_at__gt=now,
        ).exists():
            return

        event.followers_notification_processed_at = now
        event.save(update_fields=["followers_notification_processed_at"])
        recipient_ids = GameFollow.objects.filter(
            game__in=event.games.all(), created_at__lte=now,
        ).values_list("user_id", flat=True)
        recipients = User.objects.filter(pk__in=recipient_ids).exclude(pk=event.organizer_id)
        if actor is not None:
            recipients = recipients.exclude(pk=actor.pk)
        for recipient in recipients:
            create_notification(
                recipient=recipient,
                actor=actor,
                notification_type=Notification.NotificationType.GAME_EVENT,
                message=f"Opublikowano wydarzenie związane z obserwowaną grą: {event.title}.",
                url=reverse("events:detail", kwargs={"slug": event.slug}),
            )


class EventCoOrganizerError(Exception):
    pass


def send_event_coorganizer_request(
    event: Event,
    sender: User,
    receiver_username: str
) -> EventCoOrganizer:

    try:
        receiver = User.objects.get(username=receiver_username)
    except User.DoesNotExist:
        raise EventCoOrganizerError("User does not exist")

    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=event.pk)

        if not can_invite_coorganizer(sender, event):
            raise EventCoOrganizerError("You cannot invite co-organizers to this event")

        if receiver.pk == sender.pk:
            raise EventCoOrganizerError("You cannot invite yourself")

        if receiver.pk == event.organizer_id:
            raise EventCoOrganizerError(
                "Main organizer cannot become a co-organizer"
            )

        existing_request = (
            EventCoOrganizer.objects
            .select_for_update()
            .filter(event=event, receiver=receiver)
            .first()
        )

        # New invitation
        if existing_request is None:
            invitation = EventCoOrganizer.objects.create(
                event=event,
                sender=sender,
                receiver=receiver
            )

            create_notification(
                recipient=receiver,
                actor=sender,
                notification_type=Notification.NotificationType.COORGANIZER_REQUEST,
                message=f"Otrzymałeś zaproszenie do współogranizowania wydarzenia: {event.title}",
                url=reverse("events:coorganizer-dashboard"),
            )

            return invitation

        # Existing invitation
        status = existing_request.status

        if status == EventCoOrganizer.InvitationStatus.PENDING:
            raise EventCoOrganizerError("Invitation is already sent")

        if status == EventCoOrganizer.InvitationStatus.ACCEPTED:
            raise EventCoOrganizerError(
                "User is already a co-organizer"
            )

        if status in (
            EventCoOrganizer.InvitationStatus.DECLINED,
            EventCoOrganizer.InvitationStatus.CANCELLED
        ):
            existing_request.status = EventCoOrganizer.InvitationStatus.PENDING
            existing_request.sender = sender
            existing_request.role = EventCoOrganizer.RoleType.DEFAULT

            existing_request.save(
                update_fields=["status", "sender", "role", "updated_at"]
            )
            create_notification(
                recipient=receiver,
                actor=sender,
                notification_type=Notification.NotificationType.COORGANIZER_REQUEST,
                message=f"Otrzymałeś zaproszenie do współogranizowania wydarzenia: {event.title}",
                url=reverse("events:coorganizer-dashboard"),
            )
            return existing_request
        
        raise EventCoOrganizerError("Unknown invitation status")

def accept_event_coorganizer_request(receiver: User, inv_id: int) -> EventCoOrganizer: 
    with transaction.atomic():
        updated = EventCoOrganizer.objects.filter(
            pk=inv_id, receiver=receiver,
            status=EventCoOrganizer.InvitationStatus.PENDING
        ).update(
            status=EventCoOrganizer.InvitationStatus.ACCEPTED,
            updated_at=timezone.now()
        )

        if updated == 0:
            raise EventCoOrganizerError("Pending invitation not found or permission denied")
        
        invitation = EventCoOrganizer.objects.select_related(
            "sender", "event"
        ).get(pk=inv_id)
        
        create_notification(
            recipient=invitation.sender,
            actor=receiver,
            notification_type=Notification.NotificationType.COORGANIZER_ACCEPTED,
            message=(
                f"Użytkownik {receiver.get_display_name()} zaakceptował "
                f"zaproszenie do współorganizowania wydarzenia: {invitation.event.title}."
            ),
            url=reverse("events:detail", kwargs={"slug": invitation.event.slug}),
        )
        
        return invitation
    
def decline_event_coorganizer_request(receiver: User, inv_id: int) -> EventCoOrganizer:
    with transaction.atomic():
        updated = EventCoOrganizer.objects.filter(
            pk=inv_id, receiver=receiver,
            status=EventCoOrganizer.InvitationStatus.PENDING
        ).update(
            status=EventCoOrganizer.InvitationStatus.DECLINED,
            updated_at=timezone.now()
        )

        if updated == 0:
            raise EventCoOrganizerError("Pending invitation not found or permission denied")
        return EventCoOrganizer.objects.get(pk=inv_id) 

def cancel_event_coorganizer_request(sender: User, inv_id: int) -> EventCoOrganizer: 
    with transaction.atomic():
        try:
            invitation = (
                EventCoOrganizer.objects
                .select_related("event")
                .select_for_update(of=("self",))
                .get(pk=inv_id)
            )
        except EventCoOrganizer.DoesNotExist:
            raise EventCoOrganizerError("Invitation not found or permission denied")

        if not can_cancel_coorganizer_invitation(sender, invitation):
            raise EventCoOrganizerError("Invitation not found or permission denied")

        invitation.status = EventCoOrganizer.InvitationStatus.CANCELLED
        invitation.save(update_fields=["status", "updated_at"])
        return invitation

def remove_event_coorganizer(user: User, inv_id: int) -> None:
    try:        
        invitation = EventCoOrganizer.objects.select_related("event").get(
            pk=inv_id,
            status=EventCoOrganizer.InvitationStatus.ACCEPTED
        )
        if can_remove_coorganizer(user, invitation):
            invitation.delete()
        else:
            raise EventCoOrganizerError("You cannot remove this co-organizer")

    except EventCoOrganizer.DoesNotExist:
        raise EventCoOrganizerError("Accepted co-organizer not found")

def set_event_coorganizer_role(user: User, inv_id: int, role: EventCoOrganizer.RoleType) -> EventCoOrganizer: 
    try:
        invitation = EventCoOrganizer.objects.select_related('event').get(pk=inv_id)
    except EventCoOrganizer.DoesNotExist:
        raise EventCoOrganizerError("Co-organizer does not exist")

    if not can_assign_coorganizer_role(user, invitation, new_role=role):
        raise EventCoOrganizerError("You cannot assign that role to that user")

    if invitation.role != role:
        invitation.role = role
        invitation.save(update_fields=['role', 'updated_at'])
    return invitation
