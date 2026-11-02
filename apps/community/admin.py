from django.contrib import admin

from .models import Comment, Post, PostMedia, PostReaction, Tag


admin.site.register([Post, Tag, Comment, PostReaction, PostMedia])
