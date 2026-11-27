from django.urls import reverse_lazy, reverse
from django.shortcuts import redirect, get_object_or_404, render
from django.views import View
from django.views.generic import ListView, DetailView, FormView, UpdateView, DeleteView
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q, Count, F
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.utils import timezone

from apps.games.models import Game
from apps.accounts.models import User
from .models import Post, Tag, Comment, PostReaction
from .forms import CreatePostForm, CommentForm, PostMediaFormSet

SORT_OPTIONS = {
    "popular": F("score").desc(nulls_last=True),
    "unpopular": F("score").asc(nulls_last=True),
    "newest": F("created_at").desc(nulls_last=True),
    "oldest": F("created_at").asc(nulls_last=True),
}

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
        sort_value = self.request.GET.get("sort-by", "").strip()
        if sort_value not in SORT_OPTIONS:
            sort_value = "newest"
        post_type = self.get_type()
        context['q_value'] = query
        context['sort_value'] = sort_value
        context['game_value'] = game
        context['tags_value'] = tags
        context['type_value'] = post_type
        context['post_types'] = Post.PostType.choices
        context['games'] = Game.objects.filter(posts__status=Post.StatusType.PUBLISHED).distinct().order_by("title", "pk")
        context['tags'] = Tag.objects.filter(posts__status=Post.StatusType.PUBLISHED).distinct().order_by("name", "pk")
        context['has_filters'] = bool(query or game or tags or post_type or sort_value != "newest")
        context['has_game_or_tag_filter'] = bool(game or tags)

        return context

    def get_queryset(self):
        queryset = super().get_queryset().select_related("author", "game")
        queryset = queryset.filter(status=Post.StatusType.PUBLISHED)

        title_q = self.request.GET.get("title", self.request.GET.get("q", "")).strip()
        game_q = self.request.GET.get("game", "").strip()
        tags_q = self.request.GET.getlist("tags")
        post_type = self.get_type()
        sort_value = self.request.GET.get("sort-by", "").strip()

        queryset = queryset.annotate(
            likes_count=Count(
                "post_reactions",
                filter=Q(post_reactions__reaction_type=PostReaction.ReactionType.LIKE),
                distinct=True,
            ),
            dislikes_count=Count(
                "post_reactions",
                filter=Q(post_reactions__reaction_type=PostReaction.ReactionType.DISLIKE),
                distinct=True,
            ),
        ).annotate(
            score=F("likes_count") - F("dislikes_count")
        )
        if title_q:
            queryset = queryset.filter(Q(title__icontains=title_q) | Q(body__icontains=title_q))
        if post_type:
            queryset = queryset.filter(post_type=post_type)
        if game_q:
            queryset = queryset.filter(game__slug=game_q)
        if tags_q:
            queryset = queryset.filter(tags__slug__in=tags_q)

        return queryset.order_by(
            SORT_OPTIONS.get(sort_value, SORT_OPTIONS['newest']),
            "-created_at",
            "-pk"
        ).distinct()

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
        sort_value = self.request.GET.get("sort-by", "").strip()
        if sort_value not in SORT_OPTIONS:
            sort_value = "newest"
        post_type = self.get_type()
        context['q_value'] = query
        context['sort_value'] = sort_value
        context['game_value'] = game
        context['tags_value'] = tags
        context['type_value'] = post_type
        context['post_types'] = Post.PostType.choices
        context['games'] = Game.objects.filter(posts__author=self.request.user).distinct().order_by("title", "pk")
        context['tags'] = Tag.objects.filter(posts__author=self.request.user).distinct().order_by("name", "pk")
        context['has_filters'] = bool(query or game or tags or post_type or sort_value != "newest")
        context['has_game_or_tag_filter'] = bool(game or tags)
        return context

    def get_queryset(self):
        queryset = super().get_queryset().select_related("author", "game")

        queryset = queryset.filter(author=self.request.user)
        queryset = queryset.annotate(
            likes_count=Count(
                "post_reactions",
                filter=Q(post_reactions__reaction_type=PostReaction.ReactionType.LIKE),
                distinct=True,
            ),
            dislikes_count=Count(
                "post_reactions",
                filter=Q(post_reactions__reaction_type=PostReaction.ReactionType.DISLIKE),
                distinct=True,
            ),
        ).annotate(
            score=F("likes_count") - F("dislikes_count")
        )

        query = self.request.GET.get("title", self.request.GET.get("q", "")).strip()
        game = self.request.GET.get("game", "").strip()
        tags = self.request.GET.getlist("tags")
        post_type = self.get_type()
        sort_value = self.request.GET.get("sort-by", "").strip()
        if query:
            queryset = queryset.filter(Q(title__icontains=query) | Q(body__icontains=query))
        if post_type:
            queryset = queryset.filter(post_type=post_type)
        if game:
            queryset = queryset.filter(game__slug=game)
        if tags:
            queryset = queryset.filter(tags__slug__in=tags)

        return queryset.order_by(
            SORT_OPTIONS.get(sort_value, SORT_OPTIONS['newest']),
            "-created_at",
            "-pk"
        ).distinct()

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
        #? === comments === 
        context['comments'] = Comment.objects.filter(post=self.object).select_related("author")
        context['form'] = CommentForm()
        #? === reactions ===
        reactions = PostReaction.objects.filter(post=self.object).aggregate(
            likes_count = Count("pk", filter=Q(reaction_type=PostReaction.ReactionType.LIKE), distinct=True),
            dislikes_count = Count("pk", filter=Q(reaction_type=PostReaction.ReactionType.DISLIKE), distinct=True)
        )
        reactions["score"] = reactions["likes_count"] - reactions["dislikes_count"]

        context.update(reactions)
        if self.request.user.is_authenticated:
            user_reaction = PostReaction.objects.filter(
                post=self.object, 
                user=self.request.user
            ).values_list("reaction_type", flat=True).first()

            context['user_reaction'] = user_reaction
        return context

#* =============== POST CRUD ====================

class PostCreateView(LoginRequiredMixin, FormView):
    template_name='community/create_post.html'
    form_class = CreatePostForm

    def get_media_formset(self):
        if not hasattr(self, "media_formset"):
            if self.request.method == "POST":
                self.media_formset = PostMediaFormSet(data=self.request.POST, files=self.request.FILES)
            else:
                self.media_formset = PostMediaFormSet()
        return self.media_formset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['media_formset'] = self.get_media_formset()
        return context

    def form_valid(self, form):
        media_formset = self.get_media_formset()

        if not media_formset.is_valid():
            return self.form_invalid(form)
        
        with transaction.atomic():
            self.post = form.save(commit=False)

            self.post.author = self.request.user
            self.post.status = Post.StatusType.DRAFT

            self.post.save()
            form.save_m2m()

            media_formset.instance = self.post
            media_formset.save()

        return super().form_valid(form)
    def get_success_url(self):
        return reverse_lazy("community:detail", kwargs={"pk": self.post.pk})

class PostUpdateView(LoginRequiredMixin, UpdateView):
    model = Post
    template_name='community/create_post.html'
    form_class = CreatePostForm

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def get_media_formset(self):
        if not hasattr(self, "media_formset"):
            if self.request.method == "POST":
                self.media_formset = PostMediaFormSet(data=self.request.POST, files=self.request.FILES, instance=self.object)
            else:
                self.media_formset = PostMediaFormSet(instance=self.object)
        return self.media_formset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['media_formset'] = self.get_media_formset()
        return context

    def form_valid(self, form):
        media_formset = self.get_media_formset()
        
        if not media_formset.is_valid():
            return self.form_invalid(form)

        if form.instance.status == Post.StatusType.PUBLISHED and (
            form.has_changed() or media_formset.has_changed()
        ):
            form.instance.edited_at = timezone.now()
        response = super().form_valid(form)

        media_formset.instance = self.object
        media_formset.save()

        return response  
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method == "POST":
            queryset = queryset.select_for_update(of=("self",))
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
            return redirect(reverse("community:detail", kwargs={"pk": self.kwargs["pk"]}) + "#post-management")

        post.status = Post.StatusType.PUBLISHED
        post.save(update_fields=['status', 'updated_at'])
        messages.success(
            request,
            "Post został opublikowany."
        )
        return redirect(reverse("community:detail", kwargs={"pk": self.kwargs["pk"]}) + "#post-management")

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
            return redirect(reverse("community:detail", kwargs={"pk": self.kwargs["pk"]}) + "#post-management")

        post.status = Post.StatusType.DRAFT
        post.is_featured = False
        post.save(update_fields=['status', 'is_featured', 'updated_at'])
        messages.success(
            request,
            "Publikacja została cofnięta. Post zapisano jako szkic."
        )
        return redirect(reverse("community:detail", kwargs={"pk": self.kwargs["pk"]}) + "#post-management")

#* =============== POST COMMENTS ====================

class CommentCreateView(LoginRequiredMixin, FormView):
    form_class = CommentForm
    http_method_names = ["post", "options"]

    def post(self, request, *args, **kwargs):

        self.post = get_object_or_404(
            Post.objects.select_related("author", "game").prefetch_related("tags"),
            pk=self.kwargs['pk'],
            status=Post.StatusType.PUBLISHED
        )

        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        self.comment = form.save(commit=False)
        self.comment.post = self.post
        self.comment.author = self.request.user

        self.comment.save()

        return super().form_valid(form)

    def form_invalid(self, form):
        is_draft = self.post.status == Post.StatusType.DRAFT
        is_published = self.post.status == Post.StatusType.PUBLISHED
        can_manage_post = (
            self.request.user.is_authenticated
            and (self.request.user.is_staff or self.post.author_id == self.request.user.pk)
        )

        #? === reactions ===
        reactions = PostReaction.objects.filter(post=self.post).aggregate(
            likes_count = Count("pk", filter=Q(reaction_type=PostReaction.ReactionType.LIKE), distinct=True),
            dislikes_count = Count("pk", filter=Q(reaction_type=PostReaction.ReactionType.DISLIKE), distinct=True)
        )
        reactions["score"] = reactions["likes_count"] - reactions["dislikes_count"]
        
        if self.request.user.is_authenticated:
            user_reaction = PostReaction.objects.filter(
                post=self.post, 
                user=self.request.user
            ).values_list("reaction_type", flat=True).first()

        context = {
            "post": self.post,
            "comments": self.post.comments.select_related('author'),
            "form": form,
            "is_draft": is_draft,
            "is_published": is_published,
            "can_manage_post": can_manage_post,
            "user_reaction": user_reaction
        }
        context.update(reactions)

        return render(self.request, "community/detail.html", context)


    def get_success_url(self):
        return reverse_lazy("community:detail", kwargs={"pk": self.comment.post.pk}) + f"#comment-{self.comment.pk}"

class CommentUpdateView(LoginRequiredMixin, UpdateView):
    template_name = "community/update_comment.html"
    model = Comment
    form_class = CommentForm

    def get_queryset(self):
        queryset = super().get_queryset()
        if not self.request.user.is_staff:
            queryset = queryset.filter(author=self.request.user)
        return queryset

    def form_valid(self, form):
        if form.has_changed():
            form.instance.edited_at = timezone.now()
        return super().form_valid(form)

    def get_success_url(self):
        return (
            reverse("community:detail", kwargs={"pk": self.object.post_id})
            + f"#comment-{self.object.pk}"
        )

class CommentDeleteView(LoginRequiredMixin, DeleteView):
    model = Comment
    template_name='confirm_delete.html'

    def get_queryset(self):
        queryset = super().get_queryset()
        if not self.request.user.is_staff:
            queryset = queryset.filter(author=self.request.user)
        return queryset

    def get_success_url(self):
        return reverse("community:detail", kwargs={"pk": self.object.post_id}) + "#comments"

#* =============== POST REACTIONS ====================

class PostReactionView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            reaction = request.POST.get("reaction_type", "")
            if reaction not in PostReaction.ReactionType.values:
                return HttpResponseBadRequest("Niepoprawny typ reakcji")
            
            post = get_object_or_404(
                Post.objects.select_for_update(of=("self",)), 
                pk=self.kwargs['pk'], 
                status=Post.StatusType.PUBLISHED
            )
            post_reaction = PostReaction.objects.filter(user=self.request.user, post=post).first()

            if post_reaction is None:
                PostReaction.objects.create(
                    post=post,
                    user=self.request.user,
                    reaction_type=reaction,
                )
            elif post_reaction.reaction_type == reaction:
                post_reaction.delete()
            else:
                post_reaction.reaction_type = reaction
                post_reaction.save(update_fields=["reaction_type"])

        return redirect(
            reverse("community:detail", kwargs={"pk": post.pk}) + "#reactions"
        )

#* =============== POST FEATURING ====================

class ToggleFeaturedPostView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            user = get_object_or_404(User.objects.select_for_update(), pk=request.user.pk)
            post = get_object_or_404(
                Post.objects.select_for_update(),
                pk=self.kwargs['pk'], author=user,
            )

            if post.is_featured:
                post.is_featured = False
                post.save(update_fields=["is_featured"])
                messages.success(request, "Usunięto wyróżnienie posta.")
            elif post.status != Post.StatusType.PUBLISHED:
                messages.error(request, "Możesz wyróżniać tylko opublikowane posty.")
            else:
                featured_count = Post.objects.filter(author=user, is_featured=True).count()
                if featured_count >= 3:
                    messages.error(request, "Możesz wyróżnić maksymalnie 3 posty.")
                else:
                    post.is_featured = True
                    post.save(update_fields=["is_featured"])
                    messages.success(request, "Wyróżniono post na profilu.")

        return redirect(reverse("community:detail", kwargs={"pk": post.pk}) + "#post-management")
