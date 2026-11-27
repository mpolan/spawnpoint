from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import User

class Notification(models.Model):
    class NotificationType(models.TextChoices):
        FRIEND_REQUEST = "FR", _("Zaproszenie do znajomych")
        FRIEND_ACCEPTED = "FA", _("Zaakceptowanie zaproszenia do znajomych")

        COORGANIZER_REQUEST = "CR", _("Zaproszenie do współorganizowania wydarzenia")
        COORGANIZER_ACCEPTED = "CA", _("Zaakceptowanie zaproszenia do współorganizowania wydarzenia")

        EVENT_CANCELLED = "EC", _("Anulowanie wydarzenia")
        OCCURRENCE_TIME_CHANGED = "OT", _("Zmiana daty lub godziny terminu")
        OCCURRENCE_LOCATION_CHANGED = "OL", _("Zmiana lokalizacji terminu")
        OCCURRENCE_CANCELLED = "OC", _("Anulowanie terminu")
        OCCURRENCE_SLOT_AVAILABLE = "SA", _("Zwolnione miejsce na wydarzeniu")
        EVENT_UPDATED = "EU", _("Edycja wydarzenia przez współorganizatora")
        EVENT_REMINDER = "ER", _("Przypomnienie o wydarzeniu")

        PRICE_DROP = "PD", _("Spadek ceny gry")
        GAME_NEWS = "GN", _("Nowa aktualność o grze")
        GAME_EVENT = "GE", _("Nowe wydarzenie obserwowanej gry")

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_notifications')
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='triggered_notifications')
    notification_type = models.CharField(choices=NotificationType.choices, max_length=2)
    message = models.CharField(max_length=250)
    url = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.actor} > {self.recipient} ({self.notification_type}): {self.message}"

    class Meta:
        ordering = ["-created_at"]
    
