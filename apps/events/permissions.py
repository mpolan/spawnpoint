from apps.events.models import Event, EventCoOrganizer
from apps.accounts.models import User

def get_event_role(user: User, event: Event) -> str|None:
    if user.is_staff:
        return "STAFF"

    if user.is_anonymous:
        return None
    
    if event.organizer_id == user.pk:
        return "OWNER"

    coorganizer_role = EventCoOrganizer.objects.filter(
        event=event,
        receiver=user,
        status=EventCoOrganizer.InvitationStatus.ACCEPTED
    ).values_list('role', flat=True).first()

    return coorganizer_role #? .first() returns None if not foudn

def can_view_event(user: User, event: Event) -> bool:
    if event.status == Event.StatusType.PUBLISHED:
        return True
    
    user_role = get_event_role(user, event)
    if user_role is not None:
        return True
    
    return False

def can_edit_event(user: User, event: Event) -> bool:
    role = get_event_role(user, event) 
    return role in [
        "STAFF", 
        "OWNER", 
        EventCoOrganizer.RoleType.ADMIN, 
    ]

def can_edit_event_description(user: User, event: Event) -> bool:
    role = get_event_role(user, event) 

    return role in [
        "STAFF", 
        "OWNER", 
        EventCoOrganizer.RoleType.ADMIN, 
        EventCoOrganizer.RoleType.MODERATOR, 
    ]

def can_delete_event(user: User, event: Event) -> bool:
    role = get_event_role(user, event)

    return role in [
        "STAFF",
        "OWNER", 
    ]

def can_manage_coorganizers(user: User, event: Event) -> bool:
    role = get_event_role(user, event)
    return role in [
        "STAFF",
        "OWNER", 
        EventCoOrganizer.RoleType.ADMIN,
    ]

def can_invite_coorganizer(user: User, event: Event) -> bool:
    role = get_event_role(user, event)
    return role in [
        "STAFF",
        "OWNER", 
        EventCoOrganizer.RoleType.ADMIN,
    ]

def can_cancel_coorganizer_invitation(user: User, invitation: EventCoOrganizer) -> bool:
    if invitation.status != EventCoOrganizer.InvitationStatus.PENDING:
        return False

    return can_invite_coorganizer(user, invitation.event)


def can_remove_coorganizer(user: User, invitation: EventCoOrganizer) -> bool:

    if invitation.status != invitation.InvitationStatus.ACCEPTED:
        return False

    if user.pk == invitation.receiver_id:
        return True

    role = get_event_role(user, invitation.event)
    
    if role in ['STAFF', "OWNER"]:
        return True

    if role == EventCoOrganizer.RoleType.ADMIN:
        return invitation.role in [EventCoOrganizer.RoleType.MODERATOR, EventCoOrganizer.RoleType.DEFAULT]

    return False  

def can_assign_coorganizer_role(user: User, invitation: EventCoOrganizer, new_role: EventCoOrganizer.RoleType) -> bool:
    if invitation.status != invitation.InvitationStatus.ACCEPTED:
        return False

    if new_role not in EventCoOrganizer.RoleType.values:
        return False
    
    role = get_event_role(user, invitation.event)

    if user.pk == invitation.receiver_id:
        return False

    if role in ['STAFF', "OWNER"]:
        return True
    if role == EventCoOrganizer.RoleType.ADMIN:
        if invitation.role in [EventCoOrganizer.RoleType.MODERATOR, EventCoOrganizer.RoleType.DEFAULT]:
            return new_role in [EventCoOrganizer.RoleType.MODERATOR, EventCoOrganizer.RoleType.DEFAULT]
    return False
