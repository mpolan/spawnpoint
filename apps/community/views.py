from typing import Any
from django.urls import reverse_lazy
from django.shortcuts import redirect
from django.views import View
from django.views.generic import ListView, DetailView, FormView
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from uuid import uuid4
from django.utils.text import slugify

from .models import Post
from .forms import CreatePostForm

class PostListView(ListView):
    model = Post
    template_name='community/list.html'
    context_object_name='posts'
    paginate_by=15

    def get_queryset(self):
        queryset = super().get_queryset().select_related("author", "game")

        queryset = queryset.filter(status=Post.StatusType.PUBLISHED)

        return queryset.order_by("-created_at", "-pk")
    
class MyPostListView(ListView):
    model = Post
    template_name='community/list.html'
    context_object_name='posts'
    paginate_by=15

    def get_queryset(self):
        queryset = super().get_queryset().select_related("author", "game")

        queryset = queryset.filter(author=self.request.user)
        
        return queryset.order_by("status", "-created_at", "-pk")
    
class PostDetailView(DetailView):
    model = Post
    template_name='community/detail.html'
    context_object_name='post'

    def get_queryset(self):
        queryset = super().get_queryset().select_related("author", "game").prefetch_related("tags")

        if self.request.user.is_authenticated:
            queryset = queryset.filter(
                Q(status=Post.StatusType.PUBLISHED)
                | Q(author=self.request.user)
            )
        else:
            queryset = queryset.filter(
                status=Post.StatusType.PUBLISHED
            )

        return queryset

#* =============== POST CRUD ====================

class PostCreateView(LoginRequiredMixin, FormView):
    template_name='community/create_post.html'
    form_class = CreatePostForm

    def form_valid(self, form):
        self.post = form.save(commit=False)

        self.post.author = self.request.user
        self.post.status = Post.StatusType.DRAFT

        self.post.save()
        form.save_m2m()
            
        return super().form_valid(form)
    def get_success_url(self):
        return reverse_lazy("community:detail", kwargs={"pk": self.post.pk})