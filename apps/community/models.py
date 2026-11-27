from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

class Post(models.Model):
    class PostType(models.TextChoices):
        DISCUSSION = "DI", _("Dyskusja")
        QUESTION = "QE", _("Pytanie")
        GUIDE = "GU", _("Poradnik")
        ACHIEVEMENT = "AC", _("Osiągnięcie")
        LFG = "LF", _("Szukam ekipy")

    class StatusType(models.TextChoices):
        DRAFT = "DR", _("Szkic")
        PUBLISHED = "PU", _("Opublikowane")
    
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        related_name="posts", null=True,
    )
    game = models.ForeignKey(
        "games.Game", on_delete=models.SET_NULL,
        related_name="posts", null=True, blank=True,
    )
    tags = models.ManyToManyField("Tag", related_name="posts", blank=True)
    title = models.CharField(max_length=200)
    body = models.CharField(max_length=10000)
    post_type = models.CharField(choices=PostType.choices, max_length=2)
    status = models.CharField(choices=StatusType.choices, default=StatusType.DRAFT, max_length=2)

    #? Profile feature
    is_featured = models.BooleanField(default=False)


    edited_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["status", "-created_at"], name="community_post_status_date")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(is_featured=False) | models.Q(status="PU"),
                name="community_featured_post_published",
            ),
        ]

    def __str__(self):
        return self.title

class Tag(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)

    class Meta:
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="community_tag_name_ci_unique"),
        ]

    def __str__(self):
        return self.name

class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        related_name="comments", null=True, blank=True,
    )
    body = models.CharField(max_length=500)

    edited_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        return self.body[:80]

class PostReaction(models.Model):
    class ReactionType(models.TextChoices):
        LIKE = "LI", _("Like")
        DISLIKE = "DI", _("Dislike")
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="post_reactions")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="post_reactions",
    )
    reaction_type = models.CharField(choices=ReactionType.choices, max_length=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["post", "user"], name="community_unique_post_reaction"),
        ]

    def __str__(self):
        return f"{self.user_id}: {self.get_reaction_type_display()} ({self.post_id})"

class PostMedia(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="post_media")
    image = models.ImageField(upload_to="posts/media/")
    caption = models.CharField(max_length=100, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self):
        return self.caption or f"Obraz posta {self.post_id} ({self.position})"

