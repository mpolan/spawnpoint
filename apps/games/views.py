from typing import Any
from django.urls import reverse_lazy
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import ListView, DetailView, FormView, UpdateView, DeleteView, View
from django.db.models import Q, F
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models.functions import Coalesce

from .models import Game, Genre, Platform, Review, GameFollow
from apps.news.models import Article
from apps.recommendations.services import get_similar_games
from .forms import CreateReviewForm
from .services.ranking import annotate_bayesian_ranking

SORT_OPTIONS = {
    "bayesian": F("bayesian_score").desc(nulls_last=True),
    "popular": F("igdb_rating_count").desc(nulls_last=True),
    "title_a_z": "title",
    "title_z_a": "-title",
    "premiere_newest": F("release_date").desc(nulls_last=True),
    "premiere_oldest": F("release_date").asc(nulls_last=True),
}

class GameListView(ListView):
    model = Game
    template_name='games/list.html'
    context_object_name='games'
    paginate_by = 20

    def get_sort(self):
        sort = self.request.GET.get("sort", "bayesian").strip()

        if sort not in SORT_OPTIONS:
            return "bayesian"

        return sort

    def get_queryset(self):
        queryset = super().get_queryset().prefetch_related("platforms", "genres")
        
        query = self.request.GET.get("q", "").strip()
        genre = self.request.GET.get("genre", "").strip()
        platform = self.request.GET.get("platform", "").strip()
        #? Sort:
        sort = self.get_sort()

        if query:
            queryset = queryset.filter(
                Q(title__icontains=query) |
                Q(slug__icontains=query) 
            )
        if genre:
            queryset = queryset.filter(
                Q(genres__slug=genre)
            )
        if platform:
            queryset = queryset.filter(
                Q(platforms__slug=platform)
            )
        if sort == "bayesian":
            queryset = annotate_bayesian_ranking(queryset)

        game_type = self.request.GET.get("type", "games").strip()

        if game_type not in {"games", "all", "dlc", "expansion"}:
            game_type = "games"

        if game_type == "games":
            queryset = queryset.exclude(
                igdb_game_type__in=["DLC", "Expansion"]
            )

        elif game_type == "dlc":
            queryset = queryset.filter(igdb_game_type="DLC")

        elif game_type == "expansion":
            queryset = queryset.filter(igdb_game_type="Expansion")
        
        queryset = queryset.order_by(
            SORT_OPTIONS.get(sort, SORT_OPTIONS['popular']),
            "title",
            "pk"
        )
        
        queryset = queryset.distinct()
        return queryset
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()
        genre = self.request.GET.get("genre", "").strip()
        platform = self.request.GET.get("platform", "").strip()
        sort = self.get_sort()

        context['q_value'] = query
        context['genre_value'] = genre
        context['platform_value'] = platform
        context['sort_value'] = sort
        context["type_value"] = self.request.GET.get("type", "games")
        context['genres'] = Genre.objects.order_by('name')
        context['platforms'] = Platform.objects.order_by('name')
        

        return context 

class GameDetailView(DetailView):
    model = Game
    template_name='games/detail.html'

    slug_field='slug'
    slug_url_kwarg='slug'
    context_object_name='game'

    def get_queryset(self):
        return super().get_queryset().prefetch_related("dlcs", "expansions")

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        
        context['form'] = CreateReviewForm()
        reviews = self.object.reviews.select_related("user").all()
        context["reviews"] = reviews    
        context['user_wrote_review'] = (
            self.request.user.is_authenticated 
            and reviews.filter(
                user=self.request.user
            ).exists()
        )
        if context['user_wrote_review']:
            context['user_review'] = reviews.get(user=self.request.user)


        context["user_follow"] = (
            GameFollow.objects.filter(
                user=self.request.user,
                game=self.object
            ).first()
            if self.request.user.is_authenticated
            else None
        )
        
        context['avg_rating'] = self.object.average_rating()
        context['similar_games'] = get_similar_games(self.object)

        context['latest_news'] = (
            Article.objects.filter(
                game=self.object,
                status=Article.StatusType.PUBLISHED,
            ).order_by(
                Coalesce("source_published_at", "published_at").desc(nulls_last=True),
                "-pk",
            )[:3]
        )

        return context
    
class CreateRatingView(LoginRequiredMixin, FormView):
    template_name='games/detail.html'
    form_class = CreateReviewForm

    def get(self, request, *args, **kwargs):
        return redirect(reverse_lazy("games:detail", kwargs={"slug": self.kwargs["slug"]}) + "#game-reviews")

    def form_valid(self, form):
        slug = self.kwargs['slug']        
        game = get_object_or_404(Game, slug=slug)
        
        self.review, created = Review.objects.get_or_create(
            game=game,
            user=self.request.user,
            defaults={
                "rating": form.cleaned_data["rating"],
                "body": form.cleaned_data["body"],
            }
        )

        if not created:
            form.add_error(None, "Już oceniłeś tę grę.")
            return self.form_invalid(form)
        
        return super().form_valid(form) 

    def form_invalid(self, form):
        form.instance.user = self.request.user
       
        slug = self.kwargs['slug']        
        game = get_object_or_404(Game, slug=slug)
        reviews = game.reviews.select_related("user").all()
        context = {
            "game": game,
            "reviews": reviews,
            "form": form,
            "avg_rating": game.average_rating(),
            "user_follow": GameFollow.objects.filter(user=self.request.user,game=game).first(),
        }

        return render(self.request, "games/detail.html", context)

    def get_success_url(self):
        slug = self.kwargs['slug']
        return reverse_lazy("games:detail", kwargs={"slug": slug}) + f"#review-{self.review.pk}"

class UpdateRatingView(LoginRequiredMixin, UpdateView):
    model = Review
    form_class = CreateReviewForm
    template_name='games/review_update.html'

    def get_queryset(self):
        return Review.objects.filter(user=self.request.user)
    
    def get_success_url(self):
        return reverse_lazy("games:detail", kwargs={"slug": self.object.game.slug}) + f"#review-{self.object.pk}"

class DeleteRatingView(LoginRequiredMixin, DeleteView):
    model = Review
    template_name='confirm_delete.html'

    def get_queryset(self):
        return Review.objects.filter(user=self.request.user)

    def get_success_url(self):
        return reverse_lazy("games:detail", kwargs={"slug": self.object.game.slug}) + "#game-reviews"

# =============== GAME FOLLOWING ===============

class FollowGameView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        game = get_object_or_404(Game, slug=self.kwargs['slug'])
        GameFollow.objects.get_or_create(
            game=game,
            user=request.user
        )
      
        return redirect(reverse_lazy("games:detail", kwargs={"slug": game.slug}) + "#game-follow")
    
class UnFollowGameView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        game_follow = get_object_or_404(GameFollow, user=request.user, pk=kwargs['pk'])
        game_slug = game_follow.game.slug
        game_follow.delete()
      
        return redirect(reverse_lazy("games:detail", kwargs={"slug": game_slug}) + "#game-follow")
