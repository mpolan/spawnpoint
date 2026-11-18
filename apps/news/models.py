from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

class Article(models.Model):
    #* Treść na Spawnpoint
    class StatusType(models.TextChoices):
        DRAFT = "DR", _("Szkic")
        PUBLISHED = "PU", _("Opublikowany")

    title = models.CharField(max_length=200)
    summary = models.TextField(blank=True)
    body = models.TextField(blank=True)
    status = models.CharField(choices=StatusType.choices, default=StatusType.DRAFT, max_length=2)

    published_at = models.DateTimeField(null=True, blank=True)
    followers_notification_processed_at = models.DateTimeField(null=True, blank=True, editable=False)

    #* Dane Z API:
    class SourceType(models.TextChoices):
        MANUAL = "MA", _("SpawnPoint")
        STEAM = "ST", _("Steam")

    source = models.CharField(choices=SourceType.choices, default=SourceType.MANUAL, max_length=2)
    external_id = models.CharField(max_length=255, null=True, blank=True)
    source_url = models.URLField(blank=True)
    source_name = models.CharField(max_length=255, blank=True)

    source_published_at = models.DateTimeField(null=True, blank=True)

    #* Relacje:
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="articles",
    )
    game = models.ForeignKey(
        "games.Game", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="articles",
    )

    #* metatags
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["status", "-created_at"], name="news_article_status_date")]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "external_id"],
                condition=models.Q(external_id__isnull=False) & ~models.Q(external_id=""),
                name="news_article_source_external_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(title__regex=r"\S"),
                name="news_article_title_required",
            ),
            models.CheckConstraint(
                condition=~models.Q(source="MA", status="PU") | models.Q(body__regex=r"\S"),
                name="news_manual_published_body",
            ),
            models.CheckConstraint(
                condition=~models.Q(source="ST") | (
                    models.Q(external_id__isnull=False, external_id__regex=r"\S")
                    & models.Q(source_url__regex=r"\S")
                ),
                name="news_steam_source_required",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if not self.title or not self.title.strip():
            errors["title"] = _("Artykuł wymaga tytułu.")
        if self.source == self.SourceType.MANUAL:
            if self.status == self.StatusType.PUBLISHED and (not self.body or not self.body.strip()):
                errors["body"] = _("Przed publikacją uzupełnij treść artykułu.")
        if self.source == self.SourceType.STEAM:
            if not self.external_id or not self.external_id.strip():
                errors["external_id"] = _("Artykuł Steam wymaga identyfikatora źródłowego.")
            if not self.source_url or not self.source_url.strip():
                errors["source_url"] = _("Artykuł Steam wymaga odnośnika do źródła.")
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.title} ({self.get_source_display()})"
