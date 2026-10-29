from .models import Notification
from apps.accounts.models import User

def notification_context(request):
    if request.user.is_anonymous:
        return {
            "unread_notifications_count": 0,
            "recent_notifications": [],
        }
    unread_notifications_count = Notification.objects.filter(
        recipient=request.user,
        is_read=False
    ).count()
    recent_notifications = Notification.objects.filter(
        recipient=request.user,
    ).select_related("actor")[:5]

    return {
        "unread_notifications_count": unread_notifications_count,
        "recent_notifications": recent_notifications,
    }