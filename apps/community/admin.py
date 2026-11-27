from django.contrib import admin
from django.db import transaction

from .models import Comment, Post, PostMedia, PostReaction, Tag


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    readonly_fields = ("is_featured",)

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        if change:
            previous = Post.objects.select_for_update().get(pk=obj.pk)
            if obj.status != Post.StatusType.PUBLISHED or obj.author_id != previous.author_id:
                obj.is_featured = False
            else:
                # Formularz mógł zostać otwarty przed zmianą wyróżnienia.
                obj.is_featured = previous.is_featured
        else:
            obj.is_featured = False
        super().save_model(request, obj, form, change)


admin.site.register([Tag, Comment, PostReaction, PostMedia])
