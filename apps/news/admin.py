from django.contrib import admin
from django.utils import timezone

from .models import Article
from .services.followers import notify_article_followers


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "source", "game", "author", "published_at")
    list_filter = ("status", "source")
    search_fields = (
        "title", "summary", "body", "external_id", "source_name",
        "game__title", "author__username",
    )
    readonly_fields = ("created_at", "updated_at", "last_synced_at", "followers_notification_processed_at")
    list_select_related = ("game", "author")

    def save_model(self, request, obj, form, change):
        if change:
            previous = Article.objects.select_for_update().get(pk=obj.pk)
            obj.followers_notification_processed_at = previous.followers_notification_processed_at
        if obj.status == Article.StatusType.PUBLISHED and obj.published_at is None:
            obj.published_at = timezone.now()
        super().save_model(request, obj, form, change)
        notify_article_followers(obj, actor=request.user)
