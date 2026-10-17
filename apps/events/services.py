from django.db.models import Q
from django.utils import timezone
from django.db import transaction

from .models import Event, EventCoOrganizer
from apps.accounts.models import User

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

        # Permission check
        if event.organizer_id != sender.pk and not sender.is_staff:
            raise EventCoOrganizerError(
                "Only the main organizer can invite co-organizers"
            )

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
            return EventCoOrganizer.objects.create(
                event=event,
                sender=sender,
                receiver=receiver
            )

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
            raise EventCoOrganizerError("No pending invitation from this user")
        return EventCoOrganizer.objects.get(pk=inv_id)
    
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
            raise EventCoOrganizerError("No pending invitation from this user")
        return EventCoOrganizer.objects.get(pk=inv_id) 

def cancel_event_coorganizer_request(sender: User, inv_id: int) -> EventCoOrganizer: 
    with transaction.atomic():
        qs = EventCoOrganizer.objects.filter(
            pk=inv_id,
            status=EventCoOrganizer.InvitationStatus.PENDING
        )
        if not sender.is_staff:
            qs = qs.filter(
                event__organizer=sender
            )

        updated = qs.update(
            status=EventCoOrganizer.InvitationStatus.CANCELLED,
            updated_at=timezone.now()
        )

        if updated == 0:
            raise EventCoOrganizerError("Invitation not found or permission denied")
        return EventCoOrganizer.objects.get(pk=inv_id)

def remove_event_coorganizer(user: User, inv_id: int) -> None:
    try:        
        coorganizer_relation = EventCoOrganizer.objects.get(
            pk=inv_id,
            status=EventCoOrganizer.InvitationStatus.ACCEPTED
        )
        if (coorganizer_relation.event.organizer_id == user.pk 
            or coorganizer_relation.receiver_id == user.pk 
            or user.is_staff
        ):
            coorganizer_relation.delete()
        else:
            raise EventCoOrganizerError("You cannot remove this co-organizer")

    except EventCoOrganizer.DoesNotExist:
        raise EventCoOrganizerError("You are not coorganizers")

def set_event_coorganizer_role(user: User, inv_id: int, role: EventCoOrganizer.RoleType) -> EventCoOrganizer: 
    try:
        coorganizer = EventCoOrganizer.objects.select_related('event').get(pk=inv_id)
    except EventCoOrganizer.DoesNotExist:
        raise EventCoOrganizerError("Co-organizer does not exist")

    if coorganizer.event.organizer_id != user.pk and not user.is_staff:
        raise EventCoOrganizerError("Only the main organizer can change co-organizer roles")

    if coorganizer.status != EventCoOrganizer.InvitationStatus.ACCEPTED:
        raise EventCoOrganizerError("Only accepted co-organizers can change roles")

    if role not in EventCoOrganizer.RoleType.values:
        raise EventCoOrganizerError("Invalid co-organizer role")

    if coorganizer.role != role:
        coorganizer.role = role
        coorganizer.save(update_fields=['role', 'updated_at'])
    return coorganizer
