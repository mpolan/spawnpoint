from .models import Notification
from apps.accounts.models import User

def create_notification(
    recipient: User, 
    notification_type: Notification.NotificationType, 
    message: str,
    url: str,
    actor: User | None = None
) -> Notification:
    
    notification = Notification.objects.create(
        recipient=recipient,
        actor=actor,
        notification_type=notification_type,
        message=message,
        url=url,
    )

    return notification