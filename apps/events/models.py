from django.db import models
from django.utils.translation import gettext_lazy as _
from django.db.models import CheckConstraint, UniqueConstraint, Q, F
from django.core.validators import MinValueValidator
from django.core.exceptions import ValidationError

from apps.accounts.models import User
from apps.games.models import Game

class Event(models.Model):

    class CategoryType(models.TextChoices):
        REGULAR = "RE", _("Regularne")
        SPECIAL = "SP", _("Specjalne")

    class RecurrenceType(models.TextChoices):
        NONE = "NO", _("Brak")
        WEEKLY = "WE", _("Co tydzień")
        MONTHLY = "MO", _("Co miesiąc")
        CUSTOM = "CU", _("Niestandardowe")

    class StatusType(models.TextChoices):
        DRAFT = "DR", _("Szkic")
        PUBLISHED = "PU", _("Opublikowane")

    title = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    organizer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="events")
    games = models.ManyToManyField(Game, blank=True, related_name="events")
    category = models.CharField(choices=CategoryType.choices, default=CategoryType.REGULAR, max_length=2)
    recurrence = models.CharField(choices=RecurrenceType.choices, default=RecurrenceType.NONE, max_length=2)
    recurrence_description = models.CharField(max_length=200, blank=True)
    status = models.CharField(choices=StatusType.choices, default=StatusType.DRAFT, max_length=2)
    followers_notification_processed_at = models.DateTimeField(null=True, blank=True, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} ({self.slug}) by {self.organizer.get_display_name()}"

class EventOccurrence(models.Model):

    class ModeType(models.TextChoices):
        ONLINE = "ON", _("Online")
        IN_PERSON = "IP", _("Stacjonarnie")

    class StatusType(models.TextChoices):
        SCHEDULED = "SC", _("Zaplanowane")
        CANCELLED = "CA", _("Anulowane")
    

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="occurrences")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    capacity = models.PositiveIntegerField(null=True, blank=True) #? Null = Unlimited
    mode = models.CharField(choices=ModeType.choices, max_length=2)
    location = models.CharField(max_length=100, blank=True)
    meeting_url = models.URLField(blank=True)

    price = models.DecimalField(max_digits=8, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    status = models.CharField(choices=StatusType.choices, default=StatusType.SCHEDULED, max_length=2)

    @property
    def available_slots(self) -> int|None:
        if not self.capacity:
            return None
        
        registered_count = self.registrations.filter(
            status=EventRegistration.StatusType.REGISTERED
        ).count()

        return max(0, self.capacity - registered_count)

    @property
    def is_full(self) -> bool:
        return self.available_slots == 0

    def clean(self):
        if self.mode == self.ModeType.ONLINE:
            if not self.meeting_url:
                raise ValidationError(_("No meeting url given for ONLINE event"))
        if self.mode == self.ModeType.IN_PERSON:
            if not self.location:
                raise ValidationError(_("No location given for IN_PERSON event"))
        
        return super().clean()

    def __str__(self):
        return f"{self.event.title} | ({self.starts_at} > {self.ends_at})"
    
    class Meta:
        constraints = [
            CheckConstraint(
                condition=Q(ends_at__gt=F("starts_at")),
                name="starts_at_before_ends_at"
            ),
            CheckConstraint(
                condition=Q(capacity__gt=0) | Q(capacity__isnull=True),
                name='capacity_gt_0_or_null'
            ),
            CheckConstraint(
                condition=Q(price__gte=0),
                name="price_gte_0"
            )
        ]

class EventRegistration(models.Model):
    
    class StatusType(models.TextChoices):
        REGISTERED = "RE", _("Zapisany")
        CANCELLED = "CA", _("Anulowany zapis")
    
    occurrence = models.ForeignKey(EventOccurrence, on_delete=models.CASCADE, related_name="registrations")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="registrations")
    status = models.CharField(choices=StatusType.choices, default=StatusType.REGISTERED, max_length=2)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.get_display_name()} ({self.status}) > {self.occurrence}"

    class Meta:
        constraints = [
            UniqueConstraint(
                fields=['user', 'occurrence'],
                name="one_user_per_occurrence"
            )
        ]

class EventAvailabilityWatch(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="event_availability_watches",
    )
    occurrence = models.ForeignKey(
        EventOccurrence, on_delete=models.CASCADE, related_name="availability_watches",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.get_display_name()} obserwuje miejsca: {self.occurrence}"

    class Meta:
        constraints = [
            UniqueConstraint(
                fields=["user", "occurrence"],
                name="unique_event_availability_watch",
            ),
        ]


class EventCoOrganizer(models.Model):
    
    class InvitationStatus(models.TextChoices):
        PENDING = "PN", _("Wysłano")
        ACCEPTED = "AC", _("Zaakceptowano")
        DECLINED = "DC", _("Odrzucono")
        CANCELLED = "CA", _("Anulowano")

    class RoleType(models.TextChoices):
        ADMIN = "AD", _("Administrator")
        MODERATOR = "MO", _("Moderator")
        DEFAULT = "DE", _("Współorganizator")

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='coorganizer_invitations')

    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_coorganizer_requests")
    receiver = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_coorganizer_requests")
    status = models.CharField(choices=InvitationStatus.choices, default=InvitationStatus.PENDING, max_length=2)
    
    role = models.CharField(choices=RoleType.choices, default=RoleType.DEFAULT, max_length=2)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.event.title}: {self.sender} -> {self.receiver}"
    
    class Meta:
        constraints = [
            CheckConstraint(
                condition=~Q(sender=F("receiver")),
                name='coorganizer__sender_is_not_receiver'
            ),
            UniqueConstraint(
                fields=['event', 'receiver'],
                name="unique_event_coorganizer"
            )
        ]
    
