from django.db import models
from django.contrib.auth.models import AbstractUser, AnonymousUser
from django.utils.translation import gettext_lazy as _

class User(AbstractUser):
    display_name = models.CharField(max_length=60, default="", blank=True, null=False)
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    bio = models.TextField(max_length=500, blank=True)

    class ProfileVisibility(models.TextChoices):
        PUBLIC = "PB", _("Public")
        PRIVATE = "PR", _("Private")
        FRIENDS = "FR", _("Friends")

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
        if viewer.is_authenticated and viewer.pk == self.pk:
            return True
        return self.profile_visibility == self.ProfileVisibility.PUBLIC

    
    def __str__(self):
        return self.username

