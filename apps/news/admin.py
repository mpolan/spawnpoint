from django.contrib import admin

from .models import Article


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "source", "game", "author", "published_at")
    list_filter = ("status", "source")
    search_fields = (
        "title", "summary", "body", "external_id", "source_name",
        "game__title", "author__username",
    )
    readonly_fields = ("created_at", "updated_at", "last_synced_at")
    list_select_related = ("game", "author")
