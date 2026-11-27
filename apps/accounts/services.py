
from django.db.models import Q
from django.urls import reverse
from django.db import transaction

from .models import User, FriendRequest
from apps.notifications.services import create_notification
from apps.notifications.models import Notification

class FriendRequestError(Exception):
    pass

@transaction.atomic
def send_friend_request(sender: User, receiver_username: str) -> FriendRequest:
    try:
        receiver = User.objects.get(username=receiver_username)
    except User.DoesNotExist:
        raise FriendRequestError("User does not exists")

    if receiver == sender:
        raise FriendRequestError("You can't invite youself")

    try:
        existing_request = FriendRequest.objects.get(
            Q(sender=sender, receiver=receiver) | 
            Q(sender=receiver, receiver=sender)
        )
        request_status = existing_request.status

        match request_status:
            case FriendRequest.InvitationStatus.PENDING:
                raise FriendRequestError("Invitation is already sent")
            case FriendRequest.InvitationStatus.ACCEPTED:
                raise FriendRequestError("You are friends already")
            case FriendRequest.InvitationStatus.DECLINED:
                existing_request.status = FriendRequest.InvitationStatus.PENDING
                existing_request.sender = sender
                existing_request.receiver = receiver

                existing_request.save(update_fields=[
                    "status", "sender", "receiver", "updated_at"
                ])
                create_notification(
                    recipient=receiver, 
                    actor=sender,
                    notification_type=Notification.NotificationType.FRIEND_REQUEST,
                    message=f"Masz nowe zaproszenie do znajomych od użytkownika {sender.get_display_name()}.",
                    url=reverse("accounts:friends_dashboard"),
                )
                return existing_request
            case FriendRequest.InvitationStatus.CANCELLED:
                existing_request.status = FriendRequest.InvitationStatus.PENDING
                existing_request.sender = sender
                existing_request.receiver = receiver
                
                existing_request.save(update_fields=[
                    "status", "sender", "receiver", "updated_at"
                ])
                create_notification(
                    recipient=receiver, 
                    actor=sender,
                    notification_type=Notification.NotificationType.FRIEND_REQUEST,
                    message=f"Masz nowe zaproszenie do znajomych od użytkownika {sender.get_display_name()}.",
                    url=reverse("accounts:friends_dashboard"),
                )
                return existing_request
        
    except FriendRequest.DoesNotExist:
        friend_request = FriendRequest(
            sender=sender,
            receiver=receiver,
        )
        friend_request.save()
        create_notification(
            recipient=receiver, 
            actor=sender,
            notification_type=Notification.NotificationType.FRIEND_REQUEST,
            message=f"Masz nowe zaproszenie do znajomych od użytkownika {sender.get_display_name()}.",
            url=reverse("accounts:friends_dashboard"),
        )
        return friend_request

def accept_friend_request(receiver: User, inv_id: int) -> FriendRequest:
    with transaction.atomic():
        try:
            record = FriendRequest.objects.select_for_update().order_byget(
                pk=inv_id, receiver=receiver,
                status=FriendRequest.InvitationStatus.PENDING
            )
            record.status = FriendRequest.InvitationStatus.ACCEPTED
            record.save(update_fields=[
                "status", 'updated_at'
            ])

            create_notification(
                recipient=record.sender, 
                actor=receiver,
                notification_type=Notification.NotificationType.FRIEND_ACCEPTED, 
                message=f"Użytkownik {receiver.get_display_name()} zaakceptował Twoje zaproszenie do znajomych",
                url=reverse("accounts:friends_dashboard")
            )

            return record

        except FriendRequest.DoesNotExist:
            raise FriendRequestError("No pending invitation from this user")

def decline_friend_request(receiver: User, inv_id: int) -> FriendRequest:
    try:
        record = FriendRequest.objects.get(
            pk=inv_id, receiver=receiver,
            status=FriendRequest.InvitationStatus.PENDING
        )
        record.status = FriendRequest.InvitationStatus.DECLINED
        record.save(update_fields=[
            "status", 'updated_at'
        ])

        return record

    except FriendRequest.DoesNotExist:
        raise FriendRequestError("No pending invitation from this user")

def cancel_friend_request(sender: User, inv_id: int) -> FriendRequest:
    try:
        record = FriendRequest.objects.get(
            pk=inv_id, sender=sender,
            status=FriendRequest.InvitationStatus.PENDING
        )
        record.status = FriendRequest.InvitationStatus.CANCELLED
        record.save(update_fields=[
            "status", 'updated_at'
        ])

        return record

    except FriendRequest.DoesNotExist:
        raise FriendRequestError("No pending invitation sent to that user")

def remove_friend(user: User, inv_id: int) -> None:
    try:        
        friendship = FriendRequest.objects.get(
            (Q(sender=user) | Q(receiver=user)),
            pk=inv_id,
            status=FriendRequest.InvitationStatus.ACCEPTED
        )

        friendship.delete()

    except FriendRequest.DoesNotExist:
        raise FriendRequestError("You are not friends")