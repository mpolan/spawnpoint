from django.views.generic import ListView, DetailView
from django.db.models import Q

from .models import Game, Genre, Platform


class GameListView(ListView):
    model = Game
    template_name='games/list.html'
    context_object_name='games'

    def get_queryset(self):
        queryset = super().get_queryset().prefetch_related("platforms", "genres")
        
        query = self.request.GET.get("q", "").strip()
        genre = self.request.GET.get("genre", "").strip()
        platform = self.request.GET.get("platform", "").strip()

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
        queryset = queryset.distinct()
        return queryset
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()
        genre = self.request.GET.get("genre", "").strip()
        platform = self.request.GET.get("platform", "").strip()
        context['q_value'] = query.strip()
        context['genre_value'] = genre.strip()
        context['platform_value'] = platform.strip()

        context['genres'] = Genre.objects.order_by('name')
        context['platforms'] = Platform.objects.order_by('name')

        return context
    

class GameDetailView(DetailView):
    model = Game
    template_name='games/detail.html'

    slug_field='slug'
    slug_url_kwarg='slug'
    context_object_name='game'