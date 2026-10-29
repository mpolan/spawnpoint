from typing import Any
from django.urls import reverse_lazy
from django.shortcuts import redirect
from django.views import View
from django.views.generic import ListView, DetailView, CreateView, UpdateView, TemplateView
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q

from .models import Post

class PostListView(ListView):
    model = Post
    template_name='community/list.html'
    context_object_name='posts'
    paginate_by=15

    def get_queryset(self):
        queryset = super().get_queryset().select_related("author", "game")
        queryset = queryset.filter(status=Post.StatusType.PUBLISHED)
        return queryset.order_by("-created_at", "-pk")

class PostDetailView(DetailView):
    model = Post
    template_name='community/detail.html'
    context_object_name='post'

    def get_queryset(self):
        queryset = super().get_queryset()
        queryset = queryset.filter(
            status=Post.StatusType.PUBLISHED
        ).select_related(
            "author", "game"
        ).prefetch_related("tags")

        return queryset
