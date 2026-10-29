from typing import Any
from django.urls import reverse_lazy
from django.shortcuts import redirect, get_object_or_404
from django.views import View
from django.views.generic import ListView, DetailView, FormView, UpdateView, DeleteView
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.db import transaction
from uuid import uuid4
from django.utils.text import slugify
from django.http import Http404

from apps.games.models import Game
from .models import Post, Tag
from .forms import CreatePostForm

class PostListView(ListView):
    model = Post
    template_name='community/list.html'
    context_object_name='posts'
    paginate_by=15

    def get_type(self):
        post_type = self.request.GET.get("type", "").strip()
        if post_type not in Post.PostType.values:
            return ""
        return post_type

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("title", self.request.GET.get("q", "")).strip()
        game = self.request.GET.get("game", "").strip()
        tags = self.request.GET.getlist("tags")
        post_type = self.get_type()
        context['q_value'] = query
        context['game_value'] = game
        context['tags_value'] = tags
        context['type_value'] = post_type
        context['post_types'] = Post.PostType.choices
        context['games'] = Game.objects.filter(posts__status=Post.StatusType.PUBLISHED).distinct().order_by("title", "pk")
        context['tags'] = Tag.objects.filter(posts__status=Post.StatusType.PUBLISHED).distinct().order_by("name", "pk")
        context['has_filters'] = bool(query or game or tags or post_type)
        context['has_game_or_tag_filter'] = bool(game or tags)
        return context

    def get_queryset(self):
        queryset = super().get_queryset().select_related("author", "game")
        queryset = queryset.filter(status=Post.StatusType.PUBLISHED)

        title_q = self.request.GET.get("title", self.request.GET.get("q", "")).strip()
        game_q = self.request.GET.get("game", "").strip()
        tags_q = self.request.GET.getlist("tags")
        post_type = self.get_type()

        if title_q:
            queryset = queryset.filter(Q(title__icontains=title_q) | Q(body__icontains=title_q))
        if post_type:
            queryset = queryset.filter(post_type=post_type)
        if game_q:
            queryset = queryset.filter(game__slug=game_q)
        if tags_q:
            queryset = queryset.filter(tags__slug__in=tags_q)

        return queryset.order_by("-created_at", "-pk").distinct()

class MyPostListView(LoginRequiredMixin, ListView):
    model = Post
    template_name='community/list.html'
    context_object_name='posts'
    paginate_by=15
    extra_context = {"is_my_posts": True}

    def get_type(self):
        post_type = self.request.GET.get("type", "").strip()
        if post_type not in Post.PostType.values:
            return ""
        return post_type

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("title", self.request.GET.get("q", "")).strip()
        game = self.request.GET.get("game", "").strip()
        tags = self.request.GET.getlist("tags")
        post_type = self.get_type()
        context['q_value'] = query
        context['game_value'] = game
        context['tags_value'] = tags
        context['type_value'] = post_type
        context['post_types'] = Post.PostType.choices
        context['games'] = Game.objects.filter(posts__author=self.request.user).distinct().order_by("title", "pk")
        context['tags'] = Tag.objects.filter(posts__author=self.request.user).distinct().order_by("name", "pk")
        context['has_filters'] = bool(query or game or tags or post_type)
        context['has_game_or_tag_filter'] = bool(game or tags)
        return context

    def get_queryset(self):
        queryset = super().get_queryset().select_related("author", "game")

        queryset = queryset.filter(author=self.request.user)

        query = self.request.GET.get("title", self.request.GET.get("q", "")).strip()
        game = self.request.GET.get("game", "").strip()
        tags = self.request.GET.getlist("tags")
        post_type = self.get_type()
        if query:
            queryset = queryset.filter(Q(title__icontains=query) | Q(body__icontains=query))
        if post_type:
            queryset = queryset.filter(post_type=post_type)
        if game:
            queryset = queryset.filter(game__slug=game)
        if tags:
            queryset = queryset.filter(tags__slug__in=tags)

        return queryset.order_by("status", "-created_at", "-pk").distinct()

class PostDetailView(DetailView):
    model = Post
    template_name='community/detail.html'
    context_object_name='post'

    def get_queryset(self):
        queryset = super().get_queryset().select_related("author", "game").prefetch_related("tags")

        if self.request.user.is_staff:
            return queryset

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

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context['is_draft'] = self.object.status == Post.StatusType.DRAFT
        context['is_published'] = self.object.status == Post.StatusType.PUBLISHED
        context['can_manage_post'] = (
            self.request.user.is_authenticated
            and (self.request.user.is_staff or self.object.author_id == self.request.user.pk)
        )

        return context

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

class PostUpdateView(LoginRequiredMixin, UpdateView):
    model = Post
    template_name='community/create_post.html'
    form_class = CreatePostForm

    def get_queryset(self):
        queryset = super().get_queryset()
        if not self.request.user.is_staff:
            queryset = queryset.filter(author=self.request.user)
        return queryset

    def get_success_url(self):
        return reverse_lazy("community:detail", kwargs={"pk": self.object.pk})

class PostDeleteView(LoginRequiredMixin, DeleteView):
    model = Post
    template_name='confirm_delete.html'

    def get_queryset(self):
        queryset = super().get_queryset()
        if not self.request.user.is_staff:
            queryset = queryset.filter(author=self.request.user)
        return queryset

    def get_success_url(self):
        return reverse_lazy("community:my-posts")

class PostPublishView(LoginRequiredMixin, View):

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        queryset = Post.objects.select_for_update()
        if not request.user.is_staff:
            queryset = queryset.filter(author=request.user)
        post = get_object_or_404(
            queryset, pk=self.kwargs['pk'],
        )
        if post.status == Post.StatusType.PUBLISHED:
            messages.info(
                request,
                "Post jest już opublikowany."
            )
            return redirect("community:detail", pk=self.kwargs['pk'])

        post.status = Post.StatusType.PUBLISHED
        post.save(update_fields=['status', 'updated_at'])
        messages.success(
            request,
            "Post został opublikowany."
        )
        return redirect("community:detail", pk=self.kwargs['pk'])

class PostUnPublishView(LoginRequiredMixin, View):

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        queryset = Post.objects.select_for_update()
        if not request.user.is_staff:
            queryset = queryset.filter(author=request.user)
        post = get_object_or_404(
            queryset, pk=self.kwargs['pk'],
        )
        if post.status == Post.StatusType.DRAFT:
            messages.info(
                request,
                "Post jest już szkicem."
            )
            return redirect("community:detail", pk=self.kwargs['pk'])

        post.status = Post.StatusType.DRAFT
        post.save(update_fields=['status', 'updated_at'])
        messages.success(
            request,
            "Publikacja została cofnięta. Post zapisano jako szkic."
        )
        return redirect("community:detail", pk=self.kwargs['pk'])
