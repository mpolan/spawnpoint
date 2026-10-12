from typing import Any
from django.urls import reverse_lazy
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import ListView, DetailView, FormView
from django.db.models import Q, F
from django.contrib.auth.mixins import LoginRequiredMixin

from .models import Game, Genre, Platform, Review
from .forms import CreateReviewForm

SORT_OPTIONS ={
    "title_a_z": "title",
    "title_z_a": "-title",
    "premiere_newest":F("release_date").desc(nulls_last=True),
    "premiere_oldest":F("release_date").asc(nulls_last=True),
    #...
}

class GameListView(ListView):
    model = Game
    template_name='games/list.html'
    context_object_name='games'

    def get_queryset(self):
        queryset = super().get_queryset().prefetch_related("platforms", "genres")
        
        query = self.request.GET.get("q", "").strip()
        genre = self.request.GET.get("genre", "").strip()
        platform = self.request.GET.get("platform", "").strip()
        #? Sort:
        sort = self.request.GET.get("sort", "").strip()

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

        queryset = queryset.order_by(SORT_OPTIONS.get(sort, "title"))
        
        queryset = queryset.distinct()
        return queryset
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()
        genre = self.request.GET.get("genre", "").strip()
        platform = self.request.GET.get("platform", "").strip()
        sort = self.request.GET.get("sort", "").strip()

        context['q_value'] = query
        context['genre_value'] = genre
        context['platform_value'] = platform
        context['sort_value'] = sort
        context['genres'] = Genre.objects.order_by('name')
        context['platforms'] = Platform.objects.order_by('name')
        

        return context 

class GameDetailView(DetailView):
    model = Game
    template_name='games/detail.html'

    slug_field='slug'
    slug_url_kwarg='slug'
    context_object_name='game'

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        
        context['form'] = CreateReviewForm()

        context["reviews"] = self.object.reviews.select_related("user").all()
        return context
    

class CreateRatingView(LoginRequiredMixin, FormView):
    template_name='games/detail.html'
    form_class = CreateReviewForm

    def get(self, request, *args, **kwargs):
        return redirect("games:detail", slug=self.kwargs["slug"])

    def form_valid(self, form):
        slug = self.kwargs['slug']        
        game = get_object_or_404(Game, slug=slug)
        
        if Review.objects.filter(game=game, user=self.request.user).exists():
            form.add_error(None, "Już oceniłeś tę grę.")
            return self.form_invalid(form)
        
        form.instance.user = self.request.user      
        form.instance.game = game
        
        form.save()
        return super().form_valid(form) 

    def form_invalid(self, form):
        form.instance.user = self.request.user
       
        slug = self.kwargs['slug']        
        game = get_object_or_404(Game, slug=slug)
        reviews = game.reviews.select_related("user").all()
        context = {
            "game": game,
            "reviews": reviews,
            "form": form
        }

        return render(self.request, "games/detail.html", context)
    

    def get_success_url(self):
        slug = self.kwargs['slug']
        return reverse_lazy("games:detail", kwargs={"slug": slug})