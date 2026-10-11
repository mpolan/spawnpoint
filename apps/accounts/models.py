from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _
from django.db.models import CheckConstraint, UniqueConstraint, Q, F
from django.db.models.functions import Greatest, Least

class User(AbstractUser):
    display_name = models.CharField(max_length=60, default="", blank=True, null=False)
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    bio = models.TextField(max_length=500, blank=True)

    class ProfileVisibility(models.TextChoices):
        PUBLIC = "PB", _("Publiczny")
        PRIVATE = "PR", _("Prywatny")
        FRIENDS = "FR", _("Tylko znajomi")

    profile_visibility = models.CharField(
        choices=ProfileVisibility.choices, 
        max_length=2, 
        default=ProfileVisibility.PUBLIC
    )

    def get_display_name(self):
        if self.display_name == "":
            return self.username
        return self.display_name


    def can_view_profile(self, viewer) -> bool:
        if viewer.pk == self.pk: #? viewer is owner
            return True
        
        if self.profile_visibility == self.ProfileVisibility.PUBLIC:
            return True
        
        if viewer.is_authenticated:
            if self.profile_visibility == self.ProfileVisibility.FRIENDS:
                if FriendRequest.are_friends(viewer, self):
                    return True
        return False

    
    def __str__(self):
        return self.username

class FriendRequest(models.Model):
    class InvitationStatus(models.TextChoices):
        PENDING = "PN", _("Wysłano")
        ACCEPTED = "AC", _("Zaakceptowano")
        DECLINED = "DC", _("Odrzucono")
        CANCELLED = "CA", _("Anulowano")

    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_friend_requests")
    receiver = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_friend_requests")
    status = models.CharField(choices=InvitationStatus.choices, max_length=2, default=InvitationStatus.PENDING)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def are_friends(cls, user_a: User, user_b: User) -> bool:
        return cls.objects.filter(
            (Q(sender=user_a, receiver=user_b) |
            Q(sender=user_b, receiver=user_a)),
            status=cls.InvitationStatus.ACCEPTED
        ).exists()

    def __str__(self):
        return f"{self.sender} -> {self.receiver}"

    class Meta:
        constraints = [
            CheckConstraint(
                condition=~Q(sender=F("receiver")),
                name='sender_is_not_receiver'
            ),
            UniqueConstraint(
                Greatest("sender", "receiver"),
                Least("sender", "receiver"),
                name="unique_friend_request_pair"
            )
        ]